# src/orchestration/core/schemas.py
from datetime import datetime
from enum import Enum
from typing import Any, Dict, List, Optional, Union
from uuid import uuid4

from pydantic import BaseModel, Field, validator


class WorkflowStatus(str, Enum):
    PENDING = "pending"
    RUNNING = "running"
    PAUSED = "paused"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"


class TaskStatus(str, Enum):
    PENDING = "pending"
    READY = "ready"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    SKIPPED = "skipped"
    WAITING = "waiting"


class TaskType(str, Enum):
    AGENT_TASK = "agent_task"
    DATA_TASK = "data_task"
    CONDITIONAL_TASK = "conditional_task"
    PARALLEL_TASK = "parallel_task"
    WAIT_TASK = "wait_task"


class ConditionOperator(str, Enum):
    EQUALS = "equals"
    NOT_EQUALS = "not_equals"
    GREATER_THAN = "greater_than"
    LESS_THAN = "less_than"
    CONTAINS = "contains"
    NOT_CONTAINS = "not_contains"
    EXISTS = "exists"
    NOT_EXISTS = "not_exists"


class Condition(BaseModel):
    """Condition for conditional execution"""

    field: str
    operator: ConditionOperator
    value: Any
    comparison_type: str = "direct"  # direct, context, result


class TaskDefinition(BaseModel):
    """Definition of a single task in a workflow"""

    task_id: str = Field(default_factory=lambda: str(uuid4()))
    name: str
    description: Optional[str] = None
    task_type: TaskType = TaskType.AGENT_TASK
    agent_role: Optional[str] = None  # For agent tasks
    tool_name: Optional[str] = None  # For tool-based tasks
    parameters: Dict[str, Any] = Field(default_factory=dict)
    dependencies: List[str] = Field(default_factory=list)
    timeout: int = 300  # seconds
    retry_count: int = 3
    retry_delay: int = 5  # seconds
    conditions: List[Condition] = Field(default_factory=list)
    on_success: List[str] = Field(default_factory=list)
    on_failure: List[str] = Field(default_factory=list)
    metadata: Dict[str, Any] = Field(default_factory=dict)

    @validator("parameters")
    def validate_parameters(cls, v):
        """Ensure parameters are JSON serializable"""
        if not isinstance(v, dict):
            raise ValueError("Parameters must be a dictionary")
        return v


class WorkflowDefinition(BaseModel):
    """Complete workflow definition"""

    workflow_id: str = Field(default_factory=lambda: str(uuid4()))
    name: str
    version: str = "1.0.0"
    description: Optional[str] = None
    tasks: List[TaskDefinition] = Field(default_factory=list)
    entry_points: List[str] = Field(default_factory=list)
    max_execution_time: int = 3600  # seconds
    tags: List[str] = Field(default_factory=list)
    created_at: datetime = Field(default_factory=datetime.now)
    updated_at: datetime = Field(default_factory=datetime.now)
    metadata: Dict[str, Any] = Field(default_factory=dict)

    def get_task(self, task_id: str) -> Optional[TaskDefinition]:
        """Get task by ID"""
        for task in self.tasks:
            if task.task_id == task_id:
                return task
        return None

    def validate_dependencies(self) -> List[str]:
        """Validate task dependencies"""
        task_ids = {task.task_id for task in self.tasks}
        errors = []

        for task in self.tasks:
            for dep in task.dependencies:
                if dep not in task_ids:
                    errors.append(
                        f"Task {task.task_id} depends on non-existent task {dep}"
                    )

        return errors


class TaskExecution(BaseModel):
    """Execution record for a single task"""

    execution_id: str = Field(default_factory=lambda: str(uuid4()))
    task_id: str
    workflow_execution_id: str
    status: TaskStatus = TaskStatus.PENDING
    started_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None
    duration: Optional[float] = None  # seconds
    result: Optional[Dict[str, Any]] = None
    error: Optional[str] = None
    retry_count: int = 0
    input_data: Dict[str, Any] = Field(default_factory=dict)
    output_data: Dict[str, Any] = Field(default_factory=dict)
    agent_id: Optional[str] = None
    context_snapshot: Dict[str, Any] = Field(default_factory=dict)

    def is_completed(self) -> bool:
        return self.status in [
            TaskStatus.COMPLETED,
            TaskStatus.FAILED,
            TaskStatus.SKIPPED,
        ]

    def is_successful(self) -> bool:
        return self.status == TaskStatus.COMPLETED

    def calculate_duration(self):
        """Calculate task duration"""
        if self.started_at and self.completed_at:
            self.duration = (self.completed_at - self.started_at).total_seconds()


class WorkflowExecution(BaseModel):
    """Complete workflow execution record"""

    execution_id: str = Field(default_factory=lambda: str(uuid4()))
    workflow_id: str
    workflow_name: str
    status: WorkflowStatus = WorkflowStatus.PENDING
    started_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None
    duration: Optional[float] = None
    input_data: Dict[str, Any] = Field(default_factory=dict)
    output_data: Dict[str, Any] = Field(default_factory=dict)
    context: Dict[str, Any] = Field(default_factory=dict)
    task_executions: List[TaskExecution] = Field(default_factory=list)
    created_by: Optional[str] = None
    priority: int = 1  # 1-10, higher is more urgent
    tags: List[str] = Field(default_factory=list)
    error: Optional[str] = None
    metadata: Dict[str, Any] = Field(default_factory=dict)

    def get_task_execution(self, task_id: str) -> Optional[TaskExecution]:
        """Get task execution by task ID"""
        for exec in self.task_executions:
            if exec.task_id == task_id:
                return exec
        return None

    def calculate_duration(self):
        """Calculate workflow duration"""
        if self.started_at and self.completed_at:
            self.duration = (self.completed_at - self.started_at).total_seconds()

    def update_status(self):
        """Update workflow status based on task executions"""
        if not self.task_executions:
            return

        # Check if all tasks are completed
        all_completed = all(task.is_completed() for task in self.task_executions)

        if all_completed:
            # Check if any tasks failed
            any_failed = any(
                task.status == TaskStatus.FAILED for task in self.task_executions
            )
            self.status = (
                WorkflowStatus.FAILED if any_failed else WorkflowStatus.COMPLETED
            )
            self.completed_at = datetime.now()
            self.calculate_duration()


class ExecutionContext(BaseModel):
    """Shared context for workflow execution"""

    workflow_execution_id: str
    current_task_id: Optional[str] = None
    data: Dict[str, Any] = Field(default_factory=dict)
    variables: Dict[str, Any] = Field(default_factory=dict)
    agent_registry: Dict[str, Any] = Field(default_factory=dict)
    state_store: Optional[Any] = None
    logger: Optional[Any] = None

    def get_variable(self, name: str, default: Any = None) -> Any:
        """Get variable from context"""
        return self.variables.get(name, default)

    def set_variable(self, name: str, value: Any):
        """Set variable in context"""
        self.variables[name] = value

    def update_data(self, new_data: Dict[str, Any]):
        """Update context data"""
        self.data.update(new_data)
