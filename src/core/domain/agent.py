# src/core/domain/agent.py
"""
Core domain model for agents
"""
import uuid
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from typing import Any, Callable, Dict, List, Optional, Set

from src.core.constants import AgentStatus
from src.core.exceptions import AgentBusyError, AgentError, AgentTimeoutError
from src.utils.llm.prompt_templates import AgentRole


class AgentCapability(str, Enum):
    """Agent capability enumeration"""

    # Sales capabilities
    PRODUCT_RECOMMENDATION = "product_recommendation"
    QUOTE_GENERATION = "quote_generation"
    ORDER_PROCESSING = "order_processing"
    NEGOTIATION = "negotiation"
    UPSEL_CROSS_SELL = "upsell_cross_sell"

    # Support capabilities
    CUSTOMER_SUPPORT = "customer_support"
    TECHNICAL_SUPPORT = "technical_support"
    ESCALATION_HANDLING = "escalation_handling"
    COMPLAINT_RESOLUTION = "complaint_resolution"

    # Operations capabilities
    INVENTORY_MANAGEMENT = "inventory_management"
    LOGISTICS_COORDINATION = "logistics_coordination"
    ORDER_FULFILLMENT = "order_fulfillment"
    SUPPLY_CHAIN = "supply_chain"

    # Finance capabilities
    BILLING_INVOICING = "billing_invoicing"
    CREDIT_CHECK = "credit_check"
    PAYMENT_PROCESSING = "payment_processing"

    # RAG capabilities
    DOCUMENT_RETRIEVAL = "document_retrieval"
    KNOWLEDGE_SYNTHESIS = "knowledge_synthesis"
    INFORMATION_EXTRACTION = "information_extraction"
    QUESTION_ANSWERING = "question_answering"

    # Management capabilities
    TASK_ROUTING = "task_routing"
    WORKFLOW_ORCHESTRATION = "workflow_orchestration"
    RESOURCE_ALLOCATION = "resource_allocation"
    PERFORMANCE_MONITORING = "performance_monitoring"


@dataclass
class AgentMetrics:
    """Agent performance metrics"""

    tasks_completed: int = 0
    tasks_failed: int = 0
    average_response_time: float = 0.0
    total_processing_time: float = 0.0
    error_rate: float = 0.0
    last_active: Optional[datetime] = None

    def update_response_time(self, response_time: float):
        """Update response time metrics"""
        self.tasks_completed += 1
        self.total_processing_time += response_time
        self.average_response_time = self.total_processing_time / self.tasks_completed
        self.last_active = datetime.now()

    def record_error(self):
        """Record an error"""
        self.tasks_failed += 1
        total_attempts = self.tasks_completed + self.tasks_failed
        self.error_rate = (
            self.tasks_failed / total_attempts if total_attempts > 0 else 0.0
        )

    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary"""
        return {
            "tasks_completed": self.tasks_completed,
            "tasks_failed": self.tasks_failed,
            "average_response_time": self.average_response_time,
            "total_processing_time": self.total_processing_time,
            "error_rate": self.error_rate,
            "last_active": self.last_active.isoformat() if self.last_active else None,
        }


class Agent(ABC):
    """Abstract base class for all agents"""

    def __init__(
        self,
        agent_id: str,
        role: AgentRole,
        name: str,
        description: str,
        capabilities: List[AgentCapability],
        config: Optional[Dict[str, Any]] = None,
    ):
        self.agent_id = agent_id
        self.role = role
        self.name = name
        self.description = description
        self.capabilities = capabilities
        self.config = config or {}

        # State
        self.status = AgentStatus.IDLE
        self.current_task_id: Optional[str] = None
        self.task_queue: List[str] = []

        # Metrics
        self.metrics = AgentMetrics()

        # Tools and resources
        self.tools: Dict[str, Callable] = {}
        self.resources: Dict[str, Any] = {}

        # Context
        self.context: Dict[str, Any] = {}

        # Concurrency control
        self._lock = None  # Will be set by concrete implementation

    @abstractmethod
    async def initialize(self) -> None:
        """Initialize the agent"""
        pass

    @abstractmethod
    async def process(self, input_data: Dict[str, Any]) -> Dict[str, Any]:
        """Process input and return output"""
        pass

    @abstractmethod
    async def cleanup(self) -> None:
        """Cleanup agent resources"""
        pass

    def add_tool(self, name: str, tool_func: Callable):
        """Add a tool to the agent"""
        self.tools[name] = tool_func

    def add_resource(self, name: str, resource: Any):
        """Add a resource to the agent"""
        self.resources[name] = resource

    async def update_status(self, status: AgentStatus):
        """Update agent status"""
        self.status = status

        if status == AgentStatus.IDLE:
            self.current_task_id = None
            self.task_queue.clear()

    async def enqueue_task(self, task_id: str) -> bool:
        """Enqueue a task for processing"""
        if self.status == AgentStatus.BUSY and len(self.task_queue) >= self.config.get(
            "max_queue_size", 10
        ):
            return False

        self.task_queue.append(task_id)
        return True

    async def get_next_task(self) -> Optional[str]:
        """Get the next task from queue"""
        if self.task_queue:
            return self.task_queue.pop(0)
        return None

    def has_capability(self, capability: AgentCapability) -> bool:
        """Check if agent has a specific capability"""
        return capability in self.capabilities

    def get_metrics(self) -> Dict[str, Any]:
        """Get agent metrics"""
        return self.metrics.to_dict()

    def to_dict(self) -> Dict[str, Any]:
        """Convert agent to dictionary"""
        return {
            "agent_id": self.agent_id,
            "role": self.role.value,
            "name": self.name,
            "description": self.description,
            "status": self.status.value,
            "capabilities": [cap.value for cap in self.capabilities],
            "metrics": self.get_metrics(),
            "current_task_id": self.current_task_id,
            "task_queue_size": len(self.task_queue),
        }


@dataclass
class SpecializedAgent(Agent):
    """Base class for specialized agents with common functionality"""

    async def initialize(self) -> None:
        """Default initialization"""
        self.status = AgentStatus.IDLE
        self.context = {}

        # Initialize tools
        for tool_name, tool_func in self.tools.items():
            if hasattr(tool_func, "__call__"):
                # Tool is already callable
                continue

    async def process(self, input_data: Dict[str, Any]) -> Dict[str, Any]:
        """Default processing - to be overridden by specialized agents"""
        # Update status
        await self.update_status(AgentStatus.PROCESSING)

        try:
            # Process input (to be implemented by subclasses)
            result = await self._process_impl(input_data)

            # Update metrics
            self.metrics.update_response_time(0.0)  # TODO: Calculate actual time

            # Return to idle
            await self.update_status(AgentStatus.IDLE)

            return result

        except Exception as e:
            # Record error
            self.metrics.record_error()
            await self.update_status(AgentStatus.ERROR)
            raise AgentError(
                f"Agent {self.name} processing error: {str(e)}", self.agent_id
            )

    @abstractmethod
    async def _process_impl(self, input_data: Dict[str, Any]) -> Dict[str, Any]:
        """Implementation-specific processing"""
        pass

    async def cleanup(self) -> None:
        """Default cleanup"""
        self.tools.clear()
        self.resources.clear()
        self.context.clear()
        await self.update_status(AgentStatus.OFFLINE)
