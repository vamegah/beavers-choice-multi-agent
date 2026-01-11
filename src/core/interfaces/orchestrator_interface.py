# src/core/interfaces/orchestrator_interface.py
"""
Interfaces for orchestration
"""
from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Any, Callable, Dict, List, Optional

from src.utils.llm.prompt_templates import AgentRole

from ..constants import WorkflowStatus
from ..domain.workflow import Workflow, WorkflowStep
from ..exceptions import WorkflowError


@dataclass
class WorkflowConfig:
    """Configuration for workflow execution"""

    max_steps: int = 20
    allow_parallel: bool = True
    enable_rollback: bool = True
    timeout_seconds: int = 300
    max_retries_per_step: int = 3
    notification_callbacks: List[Callable] = None


@dataclass
class OrchestrationContext:
    """Context for orchestration"""

    workflow_id: str
    conversation_id: str
    user_id: Optional[str] = None
    session_id: Optional[str] = None
    agent_roles: List[AgentRole] = None
    metadata: Dict[str, Any] = None

    def __post_init__(self):
        if self.agent_roles is None:
            self.agent_roles = []
        if self.metadata is None:
            self.metadata = {}


class WorkflowExecutorInterface(ABC):
    """Interface for workflow execution"""

    @abstractmethod
    async def execute_workflow(self, workflow: Workflow) -> Dict[str, Any]:
        """Execute a workflow"""
        pass

    @abstractmethod
    async def cancel_workflow(self, workflow_id: str) -> bool:
        """Cancel a workflow"""
        pass

    @abstractmethod
    async def pause_workflow(self, workflow_id: str) -> bool:
        """Pause a workflow"""
        pass

    @abstractmethod
    async def resume_workflow(self, workflow_id: str) -> bool:
        """Resume a paused workflow"""
        pass

    @abstractmethod
    async def get_workflow_status(self, workflow_id: str) -> Optional[Workflow]:
        """Get workflow status"""
        pass

    @abstractmethod
    async def rollback_workflow(self, workflow_id: str) -> bool:
        """Rollback a workflow"""
        pass


class OrchestratorInterface(ABC):
    """High-level orchestration interface"""

    @abstractmethod
    async def create_workflow(
        self,
        name: str,
        steps: List[WorkflowStep],
        context: OrchestrationContext,
        config: Optional[WorkflowConfig] = None,
    ) -> Workflow:
        """Create a new workflow"""
        pass

    @abstractmethod
    async def start_workflow(self, workflow_id: str) -> bool:
        """Start a workflow"""
        pass

    @abstractmethod
    async def execute_workflow_with_context(
        self,
        name: str,
        steps: List[WorkflowStep],
        context: OrchestrationContext,
        config: Optional[WorkflowConfig] = None,
    ) -> Dict[str, Any]:
        """Create and execute a workflow"""
        pass

    @abstractmethod
    async def get_active_workflows(self) -> List[Workflow]:
        """Get all active workflows"""
        pass

    @abstractmethod
    async def get_workflow_history(self, workflow_id: str) -> List[Dict[str, Any]]:
        """Get workflow execution history"""
        pass

    @abstractmethod
    async def register_callback(
        self, workflow_id: str, event_type: str, callback: Callable
    ) -> bool:
        """Register a callback for workflow events"""
        pass

    @abstractmethod
    async def get_orchestration_metrics(self) -> Dict[str, Any]:
        """Get orchestration metrics"""
        pass

    @abstractmethod
    async def cleanup_completed_workflows(self, older_than_hours: int = 24) -> int:
        """Cleanup completed workflows"""
        pass
