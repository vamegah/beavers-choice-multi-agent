"""
Response schemas for API endpoints
"""

from datetime import datetime
from enum import Enum
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field


class ResponseStatus(str, Enum):
    SUCCESS = "success"
    ERROR = "error"
    PENDING = "pending"
    PARTIAL = "partial"


class BaseResponse(BaseModel):
    """Base response schema"""

    success: bool = Field(..., description="Whether the request was successful")
    timestamp: datetime = Field(..., description="Response timestamp")
    request_id: Optional[str] = Field(None, description="Request identifier")


class AgentResponse(BaseResponse):
    """Base agent response"""

    agent_id: str = Field(..., description="Agent identifier")
    message: str = Field(..., description="Response message")
    metadata: Optional[Dict[str, Any]] = Field(None, description="Additional metadata")


class AgentChatResponse(AgentResponse):
    """Response for agent chat"""

    message: str = Field(..., description="Agent's response message")
    agent_name: str = Field(..., description="Agent name")
    conversation_id: Optional[str] = Field(None, description="Conversation identifier")
    suggested_actions: Optional[List[Dict[str, Any]]] = Field(
        None, description="Suggested next actions"
    )


class AgentStatusResponse(BaseResponse):
    """Response for agent status"""

    agent_id: str = Field(..., description="Agent identifier")
    name: str = Field(..., description="Agent name")
    role: str = Field(..., description="Agent role")
    status: str = Field(..., description="Current status")
    last_activity: datetime = Field(..., description="Last activity timestamp")
    capabilities: List[str] = Field(..., description="Agent capabilities")
    conversation_count: Optional[int] = Field(
        None, description="Number of conversations"
    )
    context_size: Optional[int] = Field(None, description="Context size")
    error_count: Optional[int] = Field(None, description="Recent error count")


class TaskResultResponse(BaseResponse):
    """Response for task execution"""

    task_id: str = Field(..., description="Task identifier")
    agent_id: str = Field(..., description="Agent identifier")
    result: Dict[str, Any] = Field(..., description="Task result")
    execution_time: Optional[float] = Field(
        None, description="Execution time in seconds"
    )
    status: ResponseStatus = Field(..., description="Task status")


class AgentListResponse(BaseResponse):
    """Response for listing agents"""

    agents: List[Dict[str, Any]] = Field(..., description="List of agents")
    total_count: int = Field(..., description="Total number of agents")
    page: Optional[int] = Field(None, description="Current page")
    page_size: Optional[int] = Field(None, description="Page size")


class QuoteResponse(BaseResponse):
    """Response for quote operations"""

    quote_id: str = Field(..., description="Quote identifier")
    customer_id: str = Field(..., description="Customer identifier")
    total_amount: float = Field(..., ge=0, description="Total quote amount")
    valid_until: datetime = Field(..., description="Quote validity")
    items: List[Dict[str, Any]] = Field(..., description="Quote items")
    discounts: List[Dict[str, Any]] = Field(
        default_factory=list, description="Applied discounts"
    )
    status: str = Field("draft", description="Quote status")


class OrderResponse(BaseResponse):
    """Response for order operations"""

    order_id: str = Field(..., description="Order identifier")
    quote_id: Optional[str] = Field(None, description="Original quote identifier")
    customer_id: str = Field(..., description="Customer identifier")
    total_amount: float = Field(..., ge=0, description="Total order amount")
    status: str = Field(..., description="Order status")
    estimated_delivery: Optional[datetime] = Field(
        None, description="Estimated delivery"
    )
    tracking_number: Optional[str] = Field(None, description="Tracking number")


class ProductInfoResponse(BaseResponse):
    """Response for product information"""

    product_id: str = Field(..., description="Product identifier")
    name: str = Field(..., description="Product name")
    description: str = Field(..., description="Product description")
    specifications: Dict[str, Any] = Field(
        default_factory=dict, description="Product specifications"
    )
    pricing: Dict[str, Any] = Field(
        default_factory=dict, description="Pricing information"
    )
    availability: Dict[str, Any] = Field(
        default_factory=dict, description="Availability information"
    )
    similar_products: List[Dict[str, Any]] = Field(
        default_factory=list, description="Similar products"
    )
    response_text: Optional[str] = Field(None, description="Formatted response text")


class SalesMetricsResponse(BaseResponse):
    """Response for sales metrics"""

    period: str = Field(..., description="Metrics period")
    total_sales: float = Field(..., ge=0, description="Total sales amount")
    total_orders: int = Field(..., ge=0, description="Total number of orders")
    average_order_value: float = Field(..., ge=0, description="Average order value")
    conversion_rate: float = Field(
        ..., ge=0, le=100, description="Conversion rate percentage"
    )
    top_products: List[Dict[str, Any]] = Field(
        default_factory=list, description="Top selling products"
    )
    agent_performance: Dict[str, Any] = Field(
        default_factory=dict, description="Agent performance metrics"
    )
    trends: Optional[Dict[str, Any]] = Field(None, description="Sales trends")


class UpsellOpportunityResponse(BaseResponse):
    """Response for upsell analysis"""

    customer_id: str = Field(..., description="Customer identifier")
    opportunities: List[Dict[str, Any]] = Field(
        ..., description="Identified opportunities"
    )
    confidence_score: float = Field(..., ge=0, le=1, description="Confidence score")
    recommended_products: List[Dict[str, Any]] = Field(
        ..., description="Recommended products"
    )
    estimated_value: float = Field(..., ge=0, description="Estimated upsell value")
    action_items: Optional[List[str]] = Field(None, description="Recommended actions")


class SupportTicketResponse(BaseResponse):
    """Response for support ticket operations"""

    ticket_id: str = Field(..., description="Ticket identifier")
    customer_id: str = Field(..., description="Customer identifier")
    issue_type: str = Field(..., description="Issue type")
    status: str = Field(..., description="Ticket status")
    priority: str = Field(..., description="Priority level")
    assigned_agent: Optional[str] = Field(None, description="Assigned agent")
    estimated_resolution_time: Optional[datetime] = Field(
        None, description="Estimated resolution time"
    )
    resolution_summary: Optional[str] = Field(None, description="Resolution summary")


class EscalationResponse(BaseResponse):
    """Response for ticket escalation"""

    ticket_id: str = Field(..., description="Ticket identifier")
    escalation_id: str = Field(..., description="Escalation identifier")
    escalation_level: int = Field(..., ge=1, le=3, description="Escalation level")
    assigned_to: str = Field(..., description="Assigned to (agent or team)")
    estimated_resolution_time: datetime = Field(
        ..., description="New estimated resolution time"
    )
    escalation_reason: str = Field(..., description="Reason for escalation")


class CustomerInquiryResponse(BaseResponse):
    """Response for customer inquiries"""

    inquiry_id: str = Field(..., description="Inquiry identifier")
    customer_id: str = Field(..., description="Customer identifier")
    response: str = Field(..., description="Response text")
    handling_agent: str = Field(..., description="Handling agent")
    resolution_status: str = Field(..., description="Resolution status")
    follow_up_required: bool = Field(False, description="Whether follow-up is required")
    follow_up_time: Optional[datetime] = Field(None, description="Follow-up time")


class SupportMetricsResponse(BaseResponse):
    """Response for support metrics"""

    timeframe: str = Field(..., description="Timeframe for metrics")
    total_tickets: int = Field(..., ge=0, description="Total tickets")
    open_tickets: int = Field(..., ge=0, description="Open tickets")
    resolved_tickets: int = Field(..., ge=0, description="Resolved tickets")
    average_resolution_time: float = Field(
        ..., ge=0, description="Average resolution time in hours"
    )
    customer_satisfaction: float = Field(
        ..., ge=0, le=5, description="Customer satisfaction score"
    )
    escalation_rate: float = Field(
        ..., ge=0, le=100, description="Escalation rate percentage"
    )
    top_issues: List[Dict[str, Any]] = Field(
        default_factory=list, description="Most common issues"
    )
    agent_performance: Dict[str, Any] = Field(
        default_factory=dict, description="Agent performance"
    )


class SystemStatusResponse(BaseResponse):
    """Response for system status"""

    system_status: str = Field(..., description="Overall system status")
    uptime: float = Field(..., ge=0, description="System uptime in seconds")
    agent_count: int = Field(..., ge=0, description="Total number of agents")
    active_agents: int = Field(..., ge=0, description="Number of active agents")
    system_metrics: Dict[str, Any] = Field(
        default_factory=dict, description="System metrics"
    )
    agent_statuses: List[Dict[str, Any]] = Field(
        default_factory=list, description="Agent statuses"
    )
    last_updated: datetime = Field(..., description="Last status update")


class UserResponse(BaseResponse):
    """Response for user operations"""

    user_id: str = Field(..., description="User identifier")
    username: str = Field(..., description="Username")
    email: str = Field(..., description="Email address")
    role: str = Field(..., description="User role")
    full_name: Optional[str] = Field(None, description="Full name")
    department: Optional[str] = Field(None, description="Department")
    is_active: bool = Field(..., description="Whether user is active")
    created_at: datetime = Field(..., description="Creation timestamp")
    last_login: Optional[datetime] = Field(None, description="Last login timestamp")


class AgentDeploymentResponse(BaseResponse):
    """Response for agent deployment"""

    agent_id: str = Field(..., description="Deployed agent identifier")
    agent_role: str = Field(..., description="Agent role")
    agent_name: str = Field(..., description="Agent name")
    instance_name: str = Field(..., description="Instance name")
    status: str = Field(..., description="Deployment status")
    deployment_time: datetime = Field(..., description="Deployment timestamp")
    initialization_time: Optional[float] = Field(
        None, description="Initialization time in seconds"
    )


class SystemMetricsResponse(BaseResponse):
    """Response for system metrics"""

    time_range: str = Field(..., description="Time range for metrics")
    cpu_usage: Dict[str, Any] = Field(
        default_factory=dict, description="CPU usage metrics"
    )
    memory_usage: Dict[str, Any] = Field(
        default_factory=dict, description="Memory usage metrics"
    )
    disk_usage: Dict[str, Any] = Field(
        default_factory=dict, description="Disk usage metrics"
    )
    network_io: Dict[str, Any] = Field(
        default_factory=dict, description="Network I/O metrics"
    )
    api_requests: Dict[str, Any] = Field(
        default_factory=dict, description="API request metrics"
    )
    agent_activity: Dict[str, Any] = Field(
        default_factory=dict, description="Agent activity metrics"
    )
    error_rates: Dict[str, Any] = Field(
        default_factory=dict, description="Error rate metrics"
    )
    recommendations: Optional[List[str]] = Field(
        None, description="System recommendations"
    )


class AuditLogResponse(BaseResponse):
    """Response for audit logs"""

    log_id: str = Field(..., description="Log identifier")
    user_id: str = Field(..., description="User identifier")
    action_type: str = Field(..., description="Action type")
    action_details: Dict[str, Any] = Field(..., description="Action details")
    resource_type: Optional[str] = Field(None, description="Resource type")
    resource_id: Optional[str] = Field(None, description="Resource identifier")
    ip_address: Optional[str] = Field(None, description="IP address")
    user_agent: Optional[str] = Field(None, description="User agent")
    success: bool = Field(..., description="Whether action was successful")
    timestamp: datetime = Field(..., description="Action timestamp")


class HealthCheckResponse(BaseResponse):
    """Response for health check"""

    status: str = Field(..., description="Health status")
    version: str = Field(..., description="API version")
    uptime: float = Field(..., ge=0, description="Uptime in seconds")
    services: Dict[str, Any] = Field(
        default_factory=dict, description="Service statuses"
    )
    system_metrics: Optional[Dict[str, Any]] = Field(None, description="System metrics")
    detailed_status: Optional[Dict[str, Any]] = Field(
        None, description="Detailed status"
    )
    error_message: Optional[str] = Field(None, description="Error message if unhealthy")


class SystemInfoResponse(BaseResponse):
    """Response for system information"""

    system_info: Dict[str, Any] = Field(..., description="System information")
    application_info: Dict[str, Any] = Field(..., description="Application information")
    agent_info: Dict[str, Any] = Field(..., description="Agent information")
    user_access: bool = Field(..., description="Whether user has access")
    configuration_summary: Optional[Dict[str, Any]] = Field(
        None, description="Configuration summary"
    )


class ServiceStatusResponse(BaseResponse):
    """Response for service status"""

    service: str = Field(..., description="Service name")
    status: str = Field(..., description="Service status")
    response_time: Optional[float] = Field(
        None, description="Response time in milliseconds"
    )
    last_check: datetime = Field(..., description="Last check timestamp")
    details: Dict[str, Any] = Field(default_factory=dict, description="Service details")
    error_message: Optional[str] = Field(None, description="Error message if unhealthy")
