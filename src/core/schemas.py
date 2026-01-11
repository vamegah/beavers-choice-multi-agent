# src/core/schemas.py
"""
Pydantic schemas for data validation and serialization
"""

from datetime import datetime
from enum import Enum
from typing import Any, Dict, List, Optional, Union
from uuid import UUID, uuid4

from pydantic import BaseModel, ConfigDict, Field, field_validator
from pydantic.json_schema import SkipJsonSchema

from src.utils.llm.prompt_templates import AgentRole

from .constants import (
    AgentStatus,
    MessageType,
    Priority,
    RoutingStrategy,
    TaskStatus,
    WorkflowStatus,
)


class TimestampMixin(BaseModel):
    """Mixin for timestamp fields"""

    created_at: datetime = Field(default_factory=datetime.now)
    updated_at: datetime = Field(default_factory=datetime.now)

    @field_validator("updated_at", mode="before")
    @classmethod
    def update_timestamp(cls, v):
        return datetime.now()


class BaseSchema(BaseModel):
    """Base schema with common configurations"""

    model_config = ConfigDict(
        extra="forbid",  # Forbid extra fields
        validate_assignment=True,
        str_strip_whitespace=True,
        from_attributes=True,
        json_encoders={
            datetime: lambda v: v.isoformat(),
            UUID: lambda v: str(v),
            Enum: lambda v: v.value,
        },
    )


class Message(BaseSchema, TimestampMixin):
    """Message schema for agent communication"""

    id: UUID = Field(default_factory=uuid4)
    content: str = Field(..., min_length=1, max_length=10000)
    message_type: MessageType = Field(default=MessageType.USER_INPUT)
    sender_id: Optional[str] = None
    sender_role: Optional[AgentRole] = None
    receiver_id: Optional[str] = None
    receiver_role: Optional[AgentRole] = None
    conversation_id: Optional[str] = None
    metadata: Dict[str, Any] = Field(default_factory=dict)
    priority: Priority = Field(default=Priority.MEDIUM)
    requires_response: bool = Field(default=True)

    @property
    def role(self) -> Optional[AgentRole]:
        """Backward compatibility property for accessing sender_role as 'role'"""
        return self.sender_role

    @field_validator("content")
    @classmethod
    def validate_content(cls, v):
        if not v.strip():
            raise ValueError("Message content cannot be empty")
        return v.strip()

    @field_validator("metadata")
    @classmethod
    def validate_metadata_size(cls, v):
        # Ensure metadata doesn't exceed reasonable size
        import json

        size = len(json.dumps(v))
        if size > 1024 * 10:  # 10 KB max
            raise ValueError("Metadata too large")
        return v


class AgentState(BaseSchema, TimestampMixin):
    """Agent state schema"""

    agent_id: str
    role: AgentRole
    status: AgentStatus = Field(default=AgentStatus.IDLE)
    current_task_id: Optional[str] = None
    task_queue_size: int = Field(default=0, ge=0)
    metrics: Dict[str, Any] = Field(default_factory=dict)
    context: Dict[str, Any] = Field(default_factory=dict)
    last_activity: datetime = Field(default_factory=datetime.now)

    @field_validator("context")
    @classmethod
    def validate_context_size(cls, v):
        import json

        size = len(json.dumps(v))
        if size > 1024 * 100:  # 100 KB max
            raise ValueError("Context too large")
        return v


class Task(BaseSchema, TimestampMixin):
    """Task schema"""

    id: UUID = Field(default_factory=uuid4, alias="task_id")
    task_id: Optional[str] = None  # Computed from id
    description: str
    input_data: Dict[str, Any] = Field(default_factory=dict)
    output_data: Optional[Dict[str, Any]] = None
    status: TaskStatus = Field(default=TaskStatus.PENDING)
    assigned_to: Optional[AgentRole] = None
    assigned_agent_id: Optional[str] = None
    priority: Priority = Field(default=Priority.MEDIUM)
    dependencies: List[str] = Field(default_factory=list)
    retry_count: int = Field(default=0, ge=0)
    max_retries: int = Field(default=3, ge=0)
    timeout_seconds: int = Field(default=30, ge=1)
    error: Optional[str] = None
    result: Optional[Dict[str, Any]] = None
    metadata: Dict[str, Any] = Field(default_factory=dict)

    def model_post_init(self, __context: Any) -> None:
        """Set task_id from id after initialization"""
        if not self.task_id:
            self.task_id = str(self.id)

    @field_validator("description")
    @classmethod
    def validate_description(cls, v):
        if not v.strip():
            raise ValueError("Task description cannot be empty")
        return v.strip()


class Workflow(BaseSchema, TimestampMixin):
    """Workflow schema"""

    id: UUID = Field(default_factory=uuid4)
    name: str
    description: Optional[str] = None
    tasks: List[Task] = Field(default_factory=list)
    current_task_index: int = Field(default=0, ge=0)
    status: WorkflowStatus = Field(default=WorkflowStatus.CREATED)
    input_data: Dict[str, Any] = Field(default_factory=dict)
    output_data: Optional[Dict[str, Any]] = None
    created_by: Optional[str] = None
    assigned_agents: List[AgentRole] = Field(default_factory=list)
    execution_order: List[str] = Field(default_factory=list)
    error: Optional[str] = None
    metadata: Dict[str, Any] = Field(default_factory=dict)

    @field_validator("name")
    @classmethod
    def validate_name(cls, v):
        if not v.strip():
            raise ValueError("Workflow name cannot be empty")
        return v.strip()


class Conversation(BaseSchema, TimestampMixin):
    """Conversation schema"""

    id: str = Field(default_factory=lambda: str(uuid4()))
    user_id: Optional[str] = None
    session_id: str
    messages: List[Message] = Field(default_factory=list)
    active_agents: List[AgentRole] = Field(default_factory=list)
    context: Dict[str, Any] = Field(default_factory=dict)
    is_active: bool = Field(default=True)
    metadata: Dict[str, Any] = Field(default_factory=dict)


class RoutingRequest(BaseSchema):
    """Routing request schema"""

    message: Message
    context: Dict[str, Any] = Field(default_factory=dict)
    available_agents: List[AgentRole] = Field(default_factory=list)
    strategy: RoutingStrategy = Field(default=RoutingStrategy.CONTENT_BASED)
    constraints: Dict[str, Any] = Field(default_factory=dict)


class RoutingResponse(BaseSchema):
    """Routing response schema"""

    selected_agent: AgentRole
    confidence_score: float = Field(..., ge=0.0, le=1.0)
    alternative_agents: List[AgentRole] = Field(default_factory=list)
    reasoning: Optional[str] = None
    metadata: Dict[str, Any] = Field(default_factory=dict)


class AgentRegistration(BaseSchema):
    """Agent registration schema"""

    agent_id: str
    role: AgentRole
    capabilities: List[str] = Field(default_factory=list)
    status: AgentStatus = Field(default=AgentStatus.IDLE)
    metadata: Dict[str, Any] = Field(default_factory=dict)


class SystemMetrics(BaseSchema):
    """System metrics schema"""

    timestamp: datetime = Field(default_factory=datetime.now)
    agent_count: int = Field(default=0, ge=0)
    active_workflows: int = Field(default=0, ge=0)
    completed_tasks: int = Field(default=0, ge=0)
    failed_tasks: int = Field(default=0, ge=0)
    average_response_time: float = Field(default=0.0, ge=0.0)
    error_rate: float = Field(default=0.0, ge=0.0, le=1.0)
    resource_usage: Dict[str, float] = Field(default_factory=dict)


# Request/Response schemas for API
class ProcessMessageRequest(BaseSchema):
    """Request to process a message"""

    content: str = Field(..., min_length=1)
    conversation_id: Optional[str] = None
    user_id: Optional[str] = None
    metadata: Dict[str, Any] = Field(default_factory=dict)


class ProcessMessageResponse(BaseSchema):
    """Response from processing a message"""

    message_id: UUID
    content: str
    agent_role: AgentRole
    conversation_id: str
    timestamp: datetime
    metadata: Dict[str, Any] = Field(default_factory=dict)


class CreateWorkflowRequest(BaseSchema):
    """Request to create a workflow"""

    name: str
    description: Optional[str] = None
    tasks: List[Dict[str, Any]] = Field(default_factory=list)
    input_data: Dict[str, Any] = Field(default_factory=dict)
    metadata: Dict[str, Any] = Field(default_factory=dict)


class WorkflowStatusResponse(BaseSchema):
    """Workflow status response"""

    workflow_id: UUID
    name: str
    status: WorkflowStatus
    current_task: Optional[Task] = None
    progress: float = Field(..., ge=0.0, le=1.0)
    created_at: datetime
    updated_at: datetime


# Update the model to handle nested models properly
AgentState.model_config["arbitrary_types_allowed"] = True
Task.model_config["arbitrary_types_allowed"] = True
Workflow.model_config["arbitrary_types_allowed"] = True
Conversation.model_config["arbitrary_types_allowed"] = True
