"""
Request schemas for API endpoints
"""

from datetime import datetime
from enum import Enum
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, EmailStr, Field, validator


class UrgencyLevel(str, Enum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


class AgentChatRequest(BaseModel):
    """Request schema for chatting with agents"""

    message: str = Field(..., min_length=1, max_length=5000)
    session_id: Optional[str] = Field(
        None, description="Session ID for conversation continuity"
    )
    urgency: UrgencyLevel = Field(
        UrgencyLevel.MEDIUM, description="Urgency level of the request"
    )
    conversation_history: Optional[List[Dict[str, Any]]] = Field(
        None, description="Previous conversation history"
    )

    @validator("message")
    def validate_message(cls, v):
        if not v.strip():
            raise ValueError("Message cannot be empty or whitespace only")
        return v.strip()


class AgentTaskRequest(BaseModel):
    """Request schema for executing agent tasks"""

    task_id: str = Field(..., description="Unique task identifier")
    agent_id: Optional[str] = Field(None, description="Specific agent ID")
    agent_role: Optional[str] = Field(None, description="Agent role type")
    task_data: Dict[str, Any] = Field(..., description="Task-specific data")
    priority: int = Field(1, ge=1, le=5, description="Task priority (1-5)")
    timeout_seconds: Optional[int] = Field(
        60, ge=10, le=300, description="Task timeout in seconds"
    )


class AgentStatusRequest(BaseModel):
    """Request schema for checking agent status"""

    agent_ids: Optional[List[str]] = Field(
        None, description="List of specific agent IDs"
    )
    include_details: bool = Field(
        False, description="Include detailed agent information"
    )
    refresh_cache: bool = Field(False, description="Force refresh from source")


class AgentConfigUpdate(BaseModel):
    """Request schema for updating agent configuration"""

    config_key: str = Field(..., description="Configuration key to update")
    config_value: Any = Field(..., description="New configuration value")
    config_type: str = Field("string", pattern="^(string|number|boolean|object|array)$")


class QuoteRequest(BaseModel):
    """Request schema for creating sales quotes"""

    customer_id: str = Field(..., description="Customer identifier")
    products: List[Dict[str, Any]] = Field(..., description="List of products")
    quantities: List[int] = Field(..., description="Quantities for each product")
    special_requirements: Optional[str] = Field(None, max_length=1000)
    valid_days: int = Field(30, ge=1, le=365, description="Quote validity in days")

    @validator("products")
    def validate_products_quantities(cls, v, values):
        if "quantities" in values and len(v) != len(values["quantities"]):
            raise ValueError("Number of products must match number of quantities")
        return v


class OrderRequest(BaseModel):
    """Request schema for creating sales orders"""

    quote_id: Optional[str] = Field(
        None, description="Quote ID if converting from quote"
    )
    customer_id: str = Field(..., description="Customer identifier")
    shipping_address: Dict[str, Any] = Field(
        ..., description="Shipping address details"
    )
    billing_address: Optional[Dict[str, Any]] = Field(
        None, description="Billing address details"
    )
    payment_method: str = Field(..., description="Payment method")
    notes: Optional[str] = Field(None, max_length=2000)


class ProductInquiryRequest(BaseModel):
    """Request schema for product inquiries"""

    inquiry: str = Field(..., min_length=1, max_length=2000)
    customer_id: Optional[str] = Field(None, description="Customer identifier")
    details: Optional[Dict[str, Any]] = Field(
        None, description="Additional inquiry details"
    )


class UpsellRequest(BaseModel):
    """Request schema for upsell analysis"""

    customer_id: str = Field(..., description="Customer identifier")
    current_order: Dict[str, Any] = Field(..., description="Current order details")
    purchase_history: Optional[List[Dict[str, Any]]] = Field(
        None, description="Customer purchase history"
    )
    budget_constraints: Optional[Dict[str, Any]] = Field(
        None, description="Budget constraints"
    )


class SupportTicketRequest(BaseModel):
    """Request schema for creating support tickets"""

    customer_id: str = Field(..., description="Customer identifier")
    issue_type: str = Field(..., description="Type of issue")
    description: str = Field(..., min_length=10, max_length=5000)
    priority: UrgencyLevel = Field(UrgencyLevel.MEDIUM, description="Issue priority")
    attachments: Optional[List[Dict[str, Any]]] = Field(
        None, description="Attachment details"
    )

    @validator("description")
    def validate_description(cls, v):
        if len(v.strip()) < 10:
            raise ValueError("Description must be at least 10 characters")
        return v.strip()


class EscalationRequest(BaseModel):
    """Request schema for escalating support tickets"""

    ticket_id: str = Field(..., description="Ticket identifier")
    escalation_reason: str = Field(..., min_length=10, max_length=1000)
    escalation_level: int = Field(1, ge=1, le=3, description="Escalation level (1-3)")
    additional_info: Optional[Dict[str, Any]] = Field(
        None, description="Additional information"
    )


class CustomerInquiryRequest(BaseModel):
    """Request schema for customer inquiries"""

    inquiry: str = Field(..., min_length=1, max_length=5000)
    customer_id: Optional[str] = Field(None, description="Customer identifier")
    inquiry_type: str = Field("general", description="Type of inquiry")
    urgency: UrgencyLevel = Field(UrgencyLevel.MEDIUM)
    channel: str = Field("api", description="Inquiry channel")

    @validator("inquiry_type")
    def validate_inquiry_type(cls, v):
        allowed_types = ["general", "technical", "billing", "product", "order", "other"]
        if v not in allowed_types:
            raise ValueError(f"Inquiry type must be one of: {allowed_types}")
        return v


class SystemConfigUpdate(BaseModel):
    """Request schema for updating system configuration"""

    config_key: str = Field(..., description="Configuration key")
    config_value: Any = Field(..., description="Configuration value")
    config_type: str = Field("string", pattern="^(string|number|boolean|object|array)$")
    restart_required: bool = Field(False, description="Whether restart is required")


class UserCreateRequest(BaseModel):
    """Request schema for creating users"""

    username: str = Field(..., min_length=3, max_length=50, pattern="^[a-zA-Z0-9_]+$")
    email: EmailStr = Field(..., description="User email")
    password: str = Field(..., min_length=8, description="User password")
    role: str = Field("viewer", description="User role")
    full_name: Optional[str] = Field(None, max_length=100)
    department: Optional[str] = Field(None, description="User department")

    @validator("role")
    def validate_role(cls, v):
        allowed_roles = [
            "admin",
            "sales_manager",
            "sales_agent",
            "support_agent",
            "viewer",
        ]
        if v not in allowed_roles:
            raise ValueError(f"Role must be one of: {allowed_roles}")
        return v


class AgentDeploymentRequest(BaseModel):
    """Request schema for deploying agents"""

    agent_role: str = Field(..., description="Agent role to deploy")
    instance_name: Optional[str] = Field(None, description="Instance name")
    agent_config: Dict[str, Any] = Field(
        default_factory=dict, description="Agent configuration"
    )
    deployment_strategy: str = Field(
        "immediate", pattern="^(immediate|scheduled|conditional)$"
    )

    @validator("agent_config")
    def validate_agent_config(cls, v):
        # Ensure config doesn't contain sensitive data
        sensitive_keys = ["api_key", "password", "secret", "token"]
        for key in sensitive_keys:
            if key in v:
                raise ValueError(f"Config cannot contain sensitive key: {key}")
        return v


class SystemMaintenanceRequest(BaseModel):
    """Request schema for system maintenance"""

    maintenance_type: str = Field(
        ..., pattern="^(database_cleanup|cache_clear|log_rotation|full_system|backup)$"
    )
    scheduled_time: Optional[datetime] = Field(
        None, description="When to perform maintenance"
    )
    estimated_duration: int = Field(
        300, ge=60, le=3600, description="Estimated duration in seconds"
    )
    notification_recipients: Optional[List[str]] = Field(
        None, description="Who to notify"
    )
