# src/agents/base/base_agent.py
import asyncio
import json
import uuid
from abc import ABC, abstractmethod
from datetime import datetime
from enum import Enum
from typing import Any, Callable, Dict, List, Optional, Union

from src.config.logging import get_logger
from src.core.constants import AgentStatus
from src.core.exceptions import AgentError, AgentTimeoutError
from src.core.schemas import AgentState, Message, Task
from src.utils.llm.prompt_templates import AgentRole

logger = get_logger(__name__)


class BaseAgent(ABC):
    """Abstract base class for all agents in the multi-agent system"""

    def __init__(
        self,
        agent_id: str = None,
        role: AgentRole = None,
        name: str = None,
        description: str = None,
        capabilities: List[str] = None,
        max_concurrent_tasks: int = 5,
        timeout_seconds: int = 30,
    ):
        self.agent_id = agent_id or f"agent_{uuid.uuid4().hex[:8]}"
        self.role = role or AgentRole.GENERAL
        self.name = name or f"{self.role.value}_agent"
        self.description = (
            description or f"Agent responsible for {self.role.value} tasks"
        )
        self.capabilities = capabilities or []
        self.max_concurrent_tasks = max_concurrent_tasks
        self.timeout_seconds = timeout_seconds

        # State management
        self.state = AgentState(
            agent_id=self.agent_id,
            role=self.role,
            status=AgentStatus.IDLE,
            context={},
            last_activity=datetime.now(),
        )

        # Tools and resources
        self.tools: Dict[str, Callable] = {}
        self._active_tasks: Dict[str, asyncio.Task] = {}

        # Performance metrics
        self.metrics = {
            "tasks_completed": 0,
            "tasks_failed": 0,
            "average_processing_time": 0.0,
            "last_error": None,
        }

        logger.info(f"Initialized agent: {self.name} ({self.role.value})")

    @abstractmethod
    async def process(
        self, message: Message, context: Dict[str, Any] = None
    ) -> Message:
        """Process an incoming message and return response"""
        pass

    async def execute_task(self, task: Task) -> Dict[str, Any]:
        """Execute a task with proper state management and error handling"""
        if len(self._active_tasks) >= self.max_concurrent_tasks:
            raise AgentError(f"Agent {self.name} has reached maximum concurrent tasks")

        task_id = task.task_id
        try:
            self._update_state(AgentStatus.PROCESSING, {"current_task": task_id})

            # Create async task with timeout
            task_func = self._perform_task(task)
            async_task = asyncio.create_task(
                asyncio.wait_for(task_func, timeout=self.timeout_seconds)
            )
            self._active_tasks[task_id] = async_task

            # Execute task
            result = await async_task
            task.status = "completed"
            task.result = result

            # Update metrics
            self.metrics["tasks_completed"] += 1

            return result

        except asyncio.TimeoutError:
            logger.error(f"Task {task_id} timed out for agent {self.name}")
            self.metrics["tasks_failed"] += 1
            task.status = "failed"
            task.result = {"error": "Task execution timeout"}
            raise AgentTimeoutError(self.agent_id, self.timeout_seconds)

        except Exception as e:
            logger.error(f"Task {task_id} failed: {e}")
            self.metrics["tasks_failed"] += 1
            self.metrics["last_error"] = str(e)
            task.status = "failed"
            task.result = {"error": str(e)}
            raise AgentError(f"Task execution failed: {e}")

        finally:
            self._active_tasks.pop(task_id, None)
            if not self._active_tasks:
                self._update_state(AgentStatus.IDLE)

    def add_tool(self, name: str, tool_func: Callable, description: str = None):
        """Add a tool to the agent's capabilities"""
        self.tools[name] = {
            "function": tool_func,
            "description": description or f"Tool: {name}",
        }
        if name not in self.capabilities:
            self.capabilities.append(name)

        logger.debug(f"Added tool '{name}' to agent {self.name}")

    async def call_tool(self, tool_name: str, **kwargs) -> Any:
        """Execute a registered tool"""
        if tool_name not in self.tools:
            raise AgentError(f"Tool '{tool_name}' not found in agent {self.name}")

        tool = self.tools[tool_name]
        try:
            return await tool["function"](**kwargs)
        except Exception as e:
            logger.error(f"Tool {tool_name} execution failed: {e}")
            raise

    def _update_state(self, status: AgentStatus, context_update: Dict[str, Any] = None):
        """Update agent state"""
        self.state.status = status
        self.state.last_activity = datetime.now()

        if context_update:
            self.state.context.update(context_update)

    async def _perform_task(self, task: Task) -> Dict[str, Any]:
        """Internal method to perform the actual task"""
        # Default implementation for base agent - should be overridden by subclasses
        logger.warning(f"Using default task implementation for agent {self.name}")
        return {
            "status": "completed",
            "result": f"Task {task.task_id} completed by {self.name}",
            "timestamp": datetime.now().isoformat(),
            "agent_id": self.agent_id,
        }

    def get_status(self) -> Dict[str, Any]:
        """Get comprehensive agent status"""
        return {
            "agent_id": self.agent_id,
            "name": self.name,
            "role": self.role.value,
            "status": self.state.status.value,
            "capabilities": self.capabilities,
            "active_tasks": len(self._active_tasks),
            "metrics": self.metrics,
            "last_activity": self.state.last_activity.isoformat(),
            "tools_available": list(self.tools.keys()),
        }

    async def cleanup(self):
        """Cleanup resources before shutdown"""
        # Cancel all active tasks
        for task_id, task in self._active_tasks.items():
            task.cancel()

        await asyncio.gather(*self._active_tasks.values(), return_exceptions=True)
        self._active_tasks.clear()
        logger.info(f"Agent {self.name} cleaned up")
