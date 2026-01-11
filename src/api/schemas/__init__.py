"""
API Schemas Package
"""

from .request_schemas import *
from .response_schemas import *
from .validation_schemas import *

__all__ = [
    # Request schemas
    "AgentChatRequest",
    "AgentTaskRequest",
    "AgentStatusRequest",
    "AgentConfigUpdate",
    "QuoteRequest",
    "OrderRequest",
    "ProductInquiryRequest",
    "UpsellRequest",
    "SupportTicketRequest",
    "EscalationRequest",
    "CustomerInquiryRequest",
    "SystemConfigUpdate",
    "UserCreateRequest",
    "AgentDeploymentRequest",
    "SystemMaintenanceRequest",
    # Response schemas
    "AgentResponse",
    "AgentChatResponse",
    "AgentStatusResponse",
    "TaskResultResponse",
    "AgentListResponse",
    "QuoteResponse",
    "OrderResponse",
    "ProductInfoResponse",
    "SalesMetricsResponse",
    "UpsellOpportunityResponse",
    "SupportTicketResponse",
    "EscalationResponse",
    "CustomerInquiryResponse",
    "SupportMetricsResponse",
    "SystemStatusResponse",
    "UserResponse",
    "AgentDeploymentResponse",
    "SystemMetricsResponse",
    "AuditLogResponse",
    "HealthCheckResponse",
    "SystemInfoResponse",
    "ServiceStatusResponse",
    # Validation schemas
    "validate_email",
    "validate_phone",
    "validate_currency",
    "validate_date_range",
]
