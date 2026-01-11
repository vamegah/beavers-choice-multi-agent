"""
Customer Support API Routes
"""

from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status

from src.agents.support.customer_agent import CustomerSupportAgent as CustomerAgent
from src.agents.support.escalation_agent import EscalationAgent
from src.agents.support.technical_support_agent import TechnicalSupportAgent
from src.api.core.authentication import get_current_user, require_permission
from src.api.core.rate_limiter import rate_limit_dependency
from src.api.schemas.request_schemas import (
    CustomerInquiryRequest,
    EscalationRequest,
    SupportTicketRequest,
)
from src.api.schemas.response_schemas import (
    CustomerInquiryResponse,
    EscalationResponse,
    SupportMetricsResponse,
    SupportTicketResponse,
)
from src.config.agent_registry import AgentRegistry
from src.config.logging import get_logger
from src.utils.helpers.datetime_helpers import DateTimeHelper
from src.utils.llm.prompt_templates import AgentRole

router = APIRouter()
logger = get_logger(__name__)

agent_registry = AgentRegistry()


@router.post("/tickets", response_model=SupportTicketResponse)
async def create_support_ticket(
    request: SupportTicketRequest,
    current_user: Dict[str, Any] = Depends(require_permission("support:write")),
    _: None = Depends(rate_limit_dependency),
):
    """
    Create a new customer support ticket
    """
    try:
        # Get customer support agent
        support_agent = agent_registry.get_agent_by_id(AgentRole.CUSTOMER_SUPPORT)
        if not support_agent:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Customer support agent not available",
            )

        # Create ticket
        ticket_data = {
            "customer_id": request.customer_id,
            "issue_type": request.issue_type,
            "description": request.description,
            "priority": request.priority,
            "attachments": request.attachments,
            "user_id": current_user.get("id"),
        }

        result = await support_agent.execute_task(
            {"task_type": "create_ticket", "data": ticket_data}
        )

        return SupportTicketResponse(
            success=True,
            ticket_id=result.get("ticket_id"),
            customer_id=request.customer_id,
            issue_type=request.issue_type,
            status="open",
            priority=request.priority,
            assigned_agent=result.get("assigned_agent"),
            estimated_resolution_time=result.get("estimated_resolution_time"),
            timestamp=DateTimeHelper.get_current_time(),
            metadata=result.get("metadata", {}),
        )

    except Exception as e:
        logger.error(f"Create support ticket error: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to create support ticket: {str(e)}",
        )


@router.post("/inquire", response_model=CustomerInquiryResponse)
async def customer_inquiry(
    request: CustomerInquiryRequest,
    current_user: Dict[str, Any] = Depends(get_current_user),
    _: None = Depends(rate_limit_dependency),
):
    """
    Handle customer inquiry with appropriate agent
    """
    try:
        # Get routing agent to direct to appropriate support agent
        routing_agent = agent_registry.get_agent_by_id(AgentRole.ROUTING)
        if not routing_agent:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Routing agent not available",
            )

        # Create message
        from src.core.domain.message import Message

        message = Message(
            role="customer",
            content=request.inquiry,
            metadata={
                "customer_id": request.customer_id,
                "inquiry_type": request.inquiry_type,
                "urgency": request.urgency,
                "channel": request.channel,
            },
        )

        # Process with routing agent
        response = await routing_agent.process(
            message=message,
            context={"customer_id": request.customer_id, "user": current_user},
        )

        return CustomerInquiryResponse(
            success=True,
            inquiry_id=response.metadata.get("inquiry_id"),
            customer_id=request.customer_id,
            response=response.content,
            handling_agent=response.metadata.get("handling_agent"),
            resolution_status=response.metadata.get("resolution_status", "processing"),
            follow_up_required=response.metadata.get("follow_up_required", False),
            timestamp=DateTimeHelper.get_current_time(),
            metadata=response.metadata,
        )

    except Exception as e:
        logger.error(f"Customer inquiry error: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to process customer inquiry: {str(e)}",
        )


@router.post("/escalate", response_model=EscalationResponse)
async def escalate_ticket(
    request: EscalationRequest,
    current_user: Dict[str, Any] = Depends(require_permission("support:write")),
    _: None = Depends(rate_limit_dependency),
):
    """
    Escalate a support ticket to higher level
    """
    try:
        # Get escalation agent
        escalation_agent = agent_registry.get_agent_by_id(AgentRole.ESCALATION)
        if not escalation_agent:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Escalation agent not available",
            )

        # Process escalation
        result = await escalation_agent.execute_task(
            {
                "task_type": "escalate_ticket",
                "data": {
                    "ticket_id": request.ticket_id,
                    "escalation_reason": request.escalation_reason,
                    "escalation_level": request.escalation_level,
                    "additional_info": request.additional_info,
                    "user_id": current_user.get("id"),
                },
            }
        )

        return EscalationResponse(
            success=True,
            ticket_id=request.ticket_id,
            escalation_id=result.get("escalation_id"),
            escalation_level=request.escalation_level,
            assigned_to=result.get("assigned_to"),
            estimated_resolution_time=result.get("estimated_resolution_time"),
            timestamp=DateTimeHelper.get_current_time(),
            metadata=result.get("metadata", {}),
        )

    except Exception as e:
        logger.error(f"Ticket escalation error: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to escalate ticket: {str(e)}",
        )


@router.get("/tickets/{ticket_id}", response_model=SupportTicketResponse)
async def get_ticket_status(
    ticket_id: str,
    include_history: bool = Query(False, description="Include ticket history"),
    current_user: Dict[str, Any] = Depends(get_current_user),
    _: None = Depends(rate_limit_dependency),
):
    """
    Get support ticket status and details
    """
    try:
        from src.database.repositories.support_repository import SupportRepository

        support_repo = SupportRepository()

        ticket = await support_repo.get_ticket(ticket_id, current_user.get("id"))

        if not ticket:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Ticket with ID {ticket_id} not found",
            )

        response = SupportTicketResponse(
            success=True,
            ticket_id=ticket["ticket_id"],
            customer_id=ticket["customer_id"],
            issue_type=ticket["issue_type"],
            status=ticket["status"],
            priority=ticket["priority"],
            assigned_agent=ticket.get("assigned_agent"),
            estimated_resolution_time=ticket.get("estimated_resolution_time"),
            timestamp=DateTimeHelper.get_current_time(),
            metadata=ticket.get("metadata", {}),
        )

        if include_history:
            history = await support_repo.get_ticket_history(ticket_id)
            response.metadata["history"] = history

        return response

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Get ticket status error: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to get ticket status: {str(e)}",
        )


@router.get("/metrics", response_model=SupportMetricsResponse)
async def get_support_metrics(
    timeframe: str = Query("week", pattern="^(day|week|month|quarter)$"),
    team: Optional[str] = Query(None, description="Filter by support team"),
    current_user: Dict[str, Any] = Depends(require_permission("support:read")),
    _: None = Depends(rate_limit_dependency),
):
    """
    Get support team performance metrics
    """
    try:
        from src.database.repositories.support_repository import SupportRepository

        support_repo = SupportRepository()

        metrics = await support_repo.get_support_metrics(
            timeframe=timeframe, team=team, user_id=current_user.get("id")
        )

        return SupportMetricsResponse(
            success=True,
            timeframe=timeframe,
            total_tickets=metrics.get("total_tickets", 0),
            open_tickets=metrics.get("open_tickets", 0),
            resolved_tickets=metrics.get("resolved_tickets", 0),
            average_resolution_time=metrics.get("average_resolution_time", 0),
            customer_satisfaction=metrics.get("customer_satisfaction", 0),
            escalation_rate=metrics.get("escalation_rate", 0),
            top_issues=metrics.get("top_issues", []),
            agent_performance=metrics.get("agent_performance", {}),
            timestamp=DateTimeHelper.get_current_time(),
        )

    except Exception as e:
        logger.error(f"Get support metrics error: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to get support metrics: {str(e)}",
        )


@router.post("/knowledge/search")
async def search_knowledge_base(
    query: str,
    category: Optional[str] = Query(None, description="Filter by category"),
    limit: int = Query(10, ge=1, le=100),
    current_user: Dict[str, Any] = Depends(get_current_user),
    _: None = Depends(rate_limit_dependency),
):
    """
    Search the knowledge base for support articles
    """
    try:
        # Get RAG agent for knowledge base
        rag_agent = agent_registry.get_agent_by_id(AgentRole.PRODUCT_KNOWLEDGE)
        if not rag_agent:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Knowledge base agent not available",
            )

        # Search knowledge base
        result = await rag_agent.execute_task(
            {
                "task_type": "search_knowledge_base",
                "data": {"query": query, "category": category, "limit": limit},
            }
        )

        return {
            "success": True,
            "query": query,
            "results": result.get("articles", []),
            "total_results": result.get("total_results", 0),
            "suggested_categories": result.get("suggested_categories", []),
            "timestamp": DateTimeHelper.get_current_time(),
        }

    except Exception as e:
        logger.error(f"Knowledge base search error: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to search knowledge base: {str(e)}",
        )


@router.get("/sla/status")
async def check_sla_compliance(
    timeframe: str = Query("week", pattern="^(day|week|month)$"),
    current_user: Dict[str, Any] = Depends(require_permission("support:read")),
    _: None = Depends(rate_limit_dependency),
):
    """
    Check SLA compliance for support tickets
    """
    try:
        from src.database.repositories.support_repository import SupportRepository

        support_repo = SupportRepository()

        sla_status = await support_repo.get_sla_compliance(
            timeframe=timeframe, user_id=current_user.get("id")
        )

        return {
            "success": True,
            "timeframe": timeframe,
            "sla_compliance_rate": sla_status.get("compliance_rate", 0),
            "total_tickets_assessed": sla_status.get("total_tickets", 0),
            "tickets_within_sla": sla_status.get("within_sla", 0),
            "tickets_exceeding_sla": sla_status.get("exceeding_sla", 0),
            "average_sla_exceedance": sla_status.get("average_exceedance", 0),
            "critical_tickets": sla_status.get("critical_tickets", []),
            "recommendations": sla_status.get("recommendations", []),
            "timestamp": DateTimeHelper.get_current_time(),
        }

    except Exception as e:
        logger.error(f"SLA compliance check error: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to check SLA compliance: {str(e)}",
        )
