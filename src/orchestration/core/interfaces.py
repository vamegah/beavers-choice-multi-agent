# src/orchestration/core/interfaces.py
from abc import ABC, abstractmethod
from typing import Any, Dict, List, Optional

from .schemas import ExecutionContext, TaskExecution, WorkflowExecution


class IOrchestrationPattern(ABC):
    """Interface for orchestration patterns"""

    @abstractmethod
    async def execute(
        self, workflow_execution: WorkflowExecution, context: ExecutionContext
    ) -> WorkflowExecution:
        """Execute workflow using this pattern"""
        pass

    @abstractmethod
    async def validate(self, workflow_execution: WorkflowExecution) -> List[str]:
        """Validate if workflow can be executed with this pattern"""
        pass


class IWorkflowExecutor(ABC):
    """Interface for workflow execution"""

    @abstractmethod
    async def execute_workflow(
        self,
        workflow_id: str,
        input_data: Dict[str, Any],
        context: Dict[str, Any] = None,
    ) -> WorkflowExecution:
        """Execute a workflow"""
        pass

    @abstractmethod
    async def execute_task(
        self, task_execution: TaskExecution, context: ExecutionContext
    ) -> TaskExecution:
        """Execute a single task"""
        pass

    @abstractmethod
    async def get_workflow_status(self, execution_id: str) -> WorkflowExecution:
        """Get workflow execution status"""
        pass


class IStateHandler(ABC):
    """Interface for state management in orchestration"""

    @abstractmethod
    async def save_workflow_execution(self, execution: WorkflowExecution) -> bool:
        """Save workflow execution state"""
        pass

    @abstractmethod
    async def get_workflow_execution(
        self, execution_id: str
    ) -> Optional[WorkflowExecution]:
        """Get workflow execution state"""
        pass

    @abstractmethod
    async def update_task_execution(self, task_execution: TaskExecution) -> bool:
        """Update task execution state"""
        pass

    @abstractmethod
    async def acquire_lock(self, resource: str, timeout: int = 30) -> bool:
        """Acquire lock for a resource"""
        pass

    @abstractmethod
    async def release_lock(self, resource: str) -> bool:
        """Release lock for a resource"""
        pass
