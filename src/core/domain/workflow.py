# src/core/domain/workflow.py
"""
Core domain model for workflows
"""
import asyncio
import uuid
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from typing import Any, Callable, Dict, List, Optional, Set

from src.utils.llm.prompt_templates import AgentRole

from ...config.logging import get_logger
from ..constants import Priority, TaskStatus, WorkflowStatus
from ..exceptions import WorkflowError, WorkflowNotFoundError, WorkflowTimeoutError

logger = get_logger(__name__)


class WorkflowStepType(str, Enum):
    """Workflow step types"""

    AGENT_TASK = "agent_task"
    CONDITIONAL = "conditional"
    PARALLEL = "parallel"
    SEQUENTIAL = "sequential"
    WAIT = "wait"
    NOTIFICATION = "notification"
    WEBHOOK = "webhook"


@dataclass
class WorkflowStep:
    """Individual step in a workflow"""

    step_id: str = field(default_factory=lambda: str(uuid.uuid4()))
    name: str = ""
    step_type: WorkflowStepType = WorkflowStepType.AGENT_TASK
    description: Optional[str] = None
    agent_role: Optional[AgentRole] = None
    task_data: Dict[str, Any] = field(default_factory=dict)
    dependencies: List[str] = field(default_factory=list)
    timeout_seconds: int = 30
    retry_count: int = 0
    max_retries: int = 3
    status: TaskStatus = TaskStatus.PENDING
    result: Optional[Dict[str, Any]] = None
    error: Optional[str] = None
    started_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None
    metadata: Dict[str, Any] = field(default_factory=dict)

    def is_ready(self, completed_steps: Set[str]) -> bool:
        """Check if step is ready to execute"""
        return all(dep in completed_steps for dep in self.dependencies)

    def is_completed(self) -> bool:
        """Check if step is completed"""
        return self.status == TaskStatus.COMPLETED

    def is_failed(self) -> bool:
        """Check if step failed"""
        return self.status == TaskStatus.FAILED

    def can_retry(self) -> bool:
        """Check if step can be retried"""
        return self.retry_count < self.max_retries

    def mark_started(self):
        """Mark step as started"""
        self.status = TaskStatus.IN_PROGRESS
        self.started_at = datetime.now()

    def mark_completed(self, result: Dict[str, Any] = None):
        """Mark step as completed"""
        self.status = TaskStatus.COMPLETED
        self.result = result or {}
        self.completed_at = datetime.now()

    def mark_failed(self, error: str):
        """Mark step as failed"""
        self.status = TaskStatus.FAILED
        self.error = error
        self.completed_at = datetime.now()

    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary"""
        return {
            "step_id": self.step_id,
            "name": self.name,
            "step_type": self.step_type.value,
            "description": self.description,
            "agent_role": self.agent_role.value if self.agent_role else None,
            "task_data": self.task_data,
            "dependencies": self.dependencies,
            "timeout_seconds": self.timeout_seconds,
            "retry_count": self.retry_count,
            "max_retries": self.max_retries,
            "status": self.status.value,
            "result": self.result,
            "error": self.error,
            "started_at": self.started_at.isoformat() if self.started_at else None,
            "completed_at": (
                self.completed_at.isoformat() if self.completed_at else None
            ),
            "metadata": self.metadata,
        }


class Workflow:
    """Workflow for coordinating multiple agents"""

    def __init__(
        self,
        workflow_id: str,
        name: str,
        description: Optional[str] = None,
        steps: Optional[List[WorkflowStep]] = None,
        input_data: Optional[Dict[str, Any]] = None,
        metadata: Optional[Dict[str, Any]] = None,
    ):
        self.workflow_id = workflow_id
        self.name = name
        self.description = description
        self.steps = steps or []
        self.input_data = input_data or {}
        self.metadata = metadata or {}

        # Execution state
        self.status: WorkflowStatus = WorkflowStatus.CREATED
        self.current_step_index: int = 0
        self.output_data: Optional[Dict[str, Any]] = None
        self.error: Optional[str] = None

        # Timing
        self.created_at: datetime = datetime.now()
        self.started_at: Optional[datetime] = None
        self.completed_at: Optional[datetime] = None

        # Execution context
        self.context: Dict[str, Any] = {}

        # Step mapping for quick lookup
        self._step_map: Dict[str, WorkflowStep] = {}
        self._update_step_map()

    def _update_step_map(self):
        """Update step mapping"""
        self._step_map = {step.step_id: step for step in self.steps}

    def add_step(self, step: WorkflowStep) -> str:
        """Add a step to the workflow"""
        self.steps.append(step)
        self._step_map[step.step_id] = step
        return step.step_id

    def remove_step(self, step_id: str) -> bool:
        """Remove a step from the workflow"""
        step = self._step_map.get(step_id)
        if not step:
            return False

        # Remove from other steps' dependencies
        for other_step in self.steps:
            if step_id in other_step.dependencies:
                other_step.dependencies.remove(step_id)

        # Remove the step
        self.steps = [s for s in self.steps if s.step_id != step_id]
        del self._step_map[step_id]

        return True

    def get_step(self, step_id: str) -> Optional[WorkflowStep]:
        """Get step by ID"""
        return self._step_map.get(step_id)

    def get_next_ready_steps(self) -> List[WorkflowStep]:
        """Get steps that are ready to execute"""
        completed_steps = {step.step_id for step in self.steps if step.is_completed()}

        ready_steps = []
        for step in self.steps:
            if step.status == TaskStatus.PENDING and step.is_ready(completed_steps):
                ready_steps.append(step)

        return ready_steps

    def get_progress(self) -> float:
        """Get workflow progress (0.0 to 1.0)"""
        if not self.steps:
            return 1.0

        completed = sum(1 for step in self.steps if step.is_completed())
        return completed / len(self.steps)

    def is_completed(self) -> bool:
        """Check if workflow is completed"""
        return self.status == WorkflowStatus.COMPLETED

    def is_failed(self) -> bool:
        """Check if workflow failed"""
        return self.status == WorkflowStatus.FAILED

    def mark_started(self):
        """Mark workflow as started"""
        self.status = WorkflowStatus.RUNNING
        self.started_at = datetime.now()

    def mark_completed(self, output_data: Optional[Dict[str, Any]] = None):
        """Mark workflow as completed"""
        self.status = WorkflowStatus.COMPLETED
        self.output_data = output_data or {}
        self.completed_at = datetime.now()

    def mark_failed(self, error: str):
        """Mark workflow as failed"""
        self.status = WorkflowStatus.FAILED
        self.error = error
        self.completed_at = datetime.now()

    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary"""
        return {
            "workflow_id": self.workflow_id,
            "name": self.name,
            "description": self.description,
            "steps": [step.to_dict() for step in self.steps],
            "input_data": self.input_data,
            "output_data": self.output_data,
            "metadata": self.metadata,
            "status": self.status.value,
            "current_step_index": self.current_step_index,
            "error": self.error,
            "progress": self.get_progress(),
            "created_at": self.created_at.isoformat(),
            "started_at": self.started_at.isoformat() if self.started_at else None,
            "completed_at": (
                self.completed_at.isoformat() if self.completed_at else None
            ),
        }

    def validate(self) -> List[str]:
        """Validate workflow structure"""
        errors = []

        # Check for cycles in dependencies
        step_ids = {step.step_id for step in self.steps}

        for step in self.steps:
            for dep_id in step.dependencies:
                if dep_id not in step_ids:
                    errors.append(
                        f"Step {step.step_id} depends on non-existent step {dep_id}"
                    )

        # Check for cycles using DFS
        visited = set()
        recursion_stack = set()

        def has_cycle(step_id: str) -> bool:
            visited.add(step_id)
            recursion_stack.add(step_id)

            step = self._step_map.get(step_id)
            if step:
                for dep_id in step.dependencies:
                    if dep_id not in visited:
                        if has_cycle(dep_id):
                            return True
                    elif dep_id in recursion_stack:
                        return True

            recursion_stack.remove(step_id)
            return False

        for step_id in step_ids:
            if step_id not in visited:
                if has_cycle(step_id):
                    errors.append(f"Cycle detected in workflow dependencies")
                    break

        return errors


class WorkflowExecutor(ABC):
    """Abstract workflow executor"""

    @abstractmethod
    async def execute(self, workflow: Workflow) -> Dict[str, Any]:
        """Execute a workflow"""
        pass

    @abstractmethod
    async def cancel(self, workflow_id: str) -> bool:
        """Cancel a workflow"""
        pass

    @abstractmethod
    async def get_status(self, workflow_id: str) -> Optional[Workflow]:
        """Get workflow status"""
        pass
