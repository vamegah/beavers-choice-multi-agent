"""
Sales-related API Routes
"""

from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.responses import JSONResponse

from src.agents.sales.negotiation_agent import NegotiationAgent
from src.agents.sales.pricing_agent import PricingAgent
from src.agents.sales.sales_agent import SalesAgent
from src.api.core.authentication import get_current_user, require_permission
from src.api.core.rate_limiter import rate_limit_dependency
from src.api.schemas.request_schemas import (
    OrderRequest,
    ProductInquiryRequest,
    QuoteRequest,
    UpsellRequest,
)
from src.api.schemas.response_schemas import (
    OrderResponse,
    ProductInfoResponse,
    QuoteResponse,
    SalesMetricsResponse,
    UpsellOpportunityResponse,
)
from src.config.agent_registry import AgentRegistry
from src.config.logging import get_logger
from src.utils.helpers.datetime_helpers import DateTimeHelper
from src.utils.llm.prompt_templates import AgentRole

router = APIRouter()
logger = get_logger(__name__)

agent_registry = AgentRegistry()


@router.post("/quotes", response_model=QuoteResponse)
async def create_quote(
    request: QuoteRequest,
    current_user: Dict[str, Any] = Depends(require_permission("sales:write")),
    _: None = Depends(rate_limit_dependency),
):
    """
    Create a new sales quote
    """
    try:
        # Get sales agent
        sales_agent = agent_registry.get_agent_by_id(AgentRole.SALES)
        if not sales_agent:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Sales agent not available",
            )

        # Create quote using sales agent
        quote_data = {
            "customer_id": request.customer_id,
            "products": request.products,
            "quantities": request.quantities,
            "special_requirements": request.special_requirements,
            "user_id": current_user.get("id"),
        }

        # Execute quote generation
        result = await sales_agent.execute_task(
            {"task_type": "generate_quote", "data": quote_data}
        )

        return QuoteResponse(
            success=True,
            quote_id=result.get("quote_id"),
            customer_id=request.customer_id,
            total_amount=result.get("total_amount"),
            valid_until=result.get("valid_until"),
            items=result.get("items", []),
            discounts=result.get("discounts", []),
            timestamp=DateTimeHelper.get_current_time(),
            metadata=result.get("metadata", {}),
        )

    except Exception as e:
        logger.error(f"Create quote error: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to create quote: {str(e)}",
        )


@router.get("/quotes/{quote_id}", response_model=QuoteResponse)
async def get_quote(
    quote_id: str,
    current_user: Dict[str, Any] = Depends(require_permission("sales:read")),
    _: None = Depends(rate_limit_dependency),
):
    """
    Get quote details by ID
    """
    try:
        # This would typically query the database
        # For now, return mock data
        from src.database.repositories.sales_repository import SalesRepository

        sales_repo = SalesRepository()

        quote = await sales_repo.get_quote(quote_id)

        if not quote:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Quote with ID {quote_id} not found",
            )

        return QuoteResponse(
            success=True,
            quote_id=quote["quote_id"],
            customer_id=quote["customer_id"],
            total_amount=quote["total_amount"],
            valid_until=quote["valid_until"],
            items=quote.get("items", []),
            discounts=quote.get("discounts", []),
            timestamp=DateTimeHelper.get_current_time(),
            metadata=quote.get("metadata", {}),
        )

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Get quote error: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to get quote: {str(e)}",
        )


@router.post("/orders", response_model=OrderResponse)
async def create_order(
    request: OrderRequest,
    current_user: Dict[str, Any] = Depends(require_permission("sales:write")),
    _: None = Depends(rate_limit_dependency),
):
    """
    Create a new sales order
    """
    try:
        # Get sales agent
        sales_agent = agent_registry.get_agent_by_id(AgentRole.SALES)
        if not sales_agent:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Sales agent not available",
            )

        # Create order data
        order_data = {
            "quote_id": request.quote_id,
            "customer_id": request.customer_id,
            "shipping_address": request.shipping_address,
            "billing_address": request.billing_address,
            "payment_method": request.payment_method,
            "user_id": current_user.get("id"),
        }

        # Execute order creation
        result = await sales_agent.execute_task(
            {"task_type": "create_order", "data": order_data}
        )

        return OrderResponse(
            success=True,
            order_id=result.get("order_id"),
            quote_id=request.quote_id,
            customer_id=request.customer_id,
            total_amount=result.get("total_amount"),
            status=result.get("status", "pending"),
            estimated_delivery=result.get("estimated_delivery"),
            timestamp=DateTimeHelper.get_current_time(),
            metadata=result.get("metadata", {}),
        )

    except Exception as e:
        logger.error(f"Create order error: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to create order: {str(e)}",
        )


@router.get("/products/{product_id}", response_model=ProductInfoResponse)
async def get_product_info(
    product_id: str,
    include_pricing: bool = Query(True, description="Include pricing information"),
    include_specs: bool = Query(True, description="Include product specifications"),
    current_user: Dict[str, Any] = Depends(get_current_user),
    _: None = Depends(rate_limit_dependency),
):
    """
    Get detailed product information
    """
    try:
        # Get RAG agent for product information
        rag_agent = agent_registry.get_agent_by_id(AgentRole.PRODUCT_KNOWLEDGE)
        if not rag_agent:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Product knowledge agent not available",
            )

        # Query product information
        result = await rag_agent.execute_task(
            {
                "task_type": "retrieve_product_info",
                "data": {
                    "product_id": product_id,
                    "include_pricing": include_pricing,
                    "include_specs": include_specs,
                },
            }
        )

        return ProductInfoResponse(
            success=True,
            product_id=product_id,
            name=result.get("name"),
            description=result.get("description"),
            specifications=result.get("specifications", {}),
            pricing=result.get("pricing", {}),
            availability=result.get("availability", {}),
            similar_products=result.get("similar_products", []),
            timestamp=DateTimeHelper.get_current_time(),
            metadata=result.get("metadata", {}),
        )

    except Exception as e:
        logger.error(f"Get product info error: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to get product information: {str(e)}",
        )


@router.post("/products/inquire", response_model=ProductInfoResponse)
async def inquire_product(
    request: ProductInquiryRequest,
    current_user: Dict[str, Any] = Depends(get_current_user),
    _: None = Depends(rate_limit_dependency),
):
    """
    Inquire about products using natural language
    """
    try:
        # Get sales agent
        sales_agent = agent_registry.get_agent_by_id(AgentRole.SALES)
        if not sales_agent:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Sales agent not available",
            )

        # Process inquiry
        from src.core.domain.message import Message

        message = Message(
            role="user",
            content=request.inquiry,
            metadata={"user_id": current_user.get("id"), "inquiry_type": "product"},
        )

        response = await sales_agent.process(
            message=message,
            context={"user": current_user, "inquiry_details": request.details},
        )

        # Parse response for structured data
        # In practice, this would extract structured data from the response
        product_info = response.metadata.get("product_info", {})

        return ProductInfoResponse(
            success=True,
            product_id=product_info.get("product_id"),
            name=product_info.get("name"),
            description=product_info.get("description"),
            specifications=product_info.get("specifications", {}),
            pricing=product_info.get("pricing", {}),
            availability=product_info.get("availability", {}),
            response_text=response.content,
            timestamp=DateTimeHelper.get_current_time(),
            metadata=response.metadata,
        )

    except Exception as e:
        logger.error(f"Product inquiry error: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to process product inquiry: {str(e)}",
        )


@router.get("/metrics", response_model=SalesMetricsResponse)
async def get_sales_metrics(
    period: str = Query("day", pattern="^(day|week|month|quarter|year)$"),
    agent_id: Optional[str] = Query(None, description="Filter by sales agent ID"),
    current_user: Dict[str, Any] = Depends(require_permission("sales:read")),
    _: None = Depends(rate_limit_dependency),
):
    """
    Get sales performance metrics
    """
    try:
        from src.database.repositories.sales_repository import SalesRepository

        sales_repo = SalesRepository()

        metrics = await sales_repo.get_sales_metrics(
            period=period, agent_id=agent_id, user_id=current_user.get("id")
        )

        return SalesMetricsResponse(
            success=True,
            period=period,
            total_sales=metrics.get("total_sales", 0),
            total_orders=metrics.get("total_orders", 0),
            average_order_value=metrics.get("average_order_value", 0),
            conversion_rate=metrics.get("conversion_rate", 0),
            top_products=metrics.get("top_products", []),
            agent_performance=metrics.get("agent_performance", {}),
            timestamp=DateTimeHelper.get_current_time(),
        )

    except Exception as e:
        logger.error(f"Get sales metrics error: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to get sales metrics: {str(e)}",
        )


@router.post("/upsell/analyze", response_model=UpsellOpportunityResponse)
async def analyze_upsell_opportunity(
    request: UpsellRequest,
    current_user: Dict[str, Any] = Depends(require_permission("sales:write")),
    _: None = Depends(rate_limit_dependency),
):
    """
    Analyze upsell opportunities for a customer
    """
    try:
        # Get sales agent
        sales_agent = agent_registry.get_agent_by_id(AgentRole.SALES)
        if not sales_agent:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Sales agent not available",
            )

        # Analyze upsell opportunities
        result = await sales_agent.execute_task(
            {
                "task_type": "analyze_upsell",
                "data": {
                    "customer_id": request.customer_id,
                    "current_order": request.current_order,
                    "purchase_history": request.purchase_history,
                    "budget_constraints": request.budget_constraints,
                },
            }
        )

        return UpsellOpportunityResponse(
            success=True,
            customer_id=request.customer_id,
            opportunities=result.get("opportunities", []),
            confidence_score=result.get("confidence_score", 0),
            recommended_products=result.get("recommended_products", []),
            estimated_value=result.get("estimated_value", 0),
            timestamp=DateTimeHelper.get_current_time(),
            metadata=result.get("metadata", {}),
        )

    except Exception as e:
        logger.error(f"Upsell analysis error: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to analyze upsell opportunities: {str(e)}",
        )


@router.get("/forecast", response_model=Dict[str, Any])
async def get_sales_forecast(
    horizon: int = Query(30, ge=1, le=365, description="Forecast horizon in days"),
    current_user: Dict[str, Any] = Depends(require_permission("sales:read")),
    _: None = Depends(rate_limit_dependency),
):
    """
    Get sales forecast for the specified horizon
    """
    try:
        # This would use a forecasting agent or model
        # For now, return mock data

        forecast = {
            "horizon_days": horizon,
            "forecast_date": DateTimeHelper.get_current_time(),
            "predicted_sales": 150000.0,
            "confidence_interval": {"lower": 120000.0, "upper": 180000.0},
            "key_factors": [
                "Seasonal demand increase",
                "New product launch",
                "Marketing campaign",
            ],
            "recommendations": [
                "Increase inventory for premium products",
                "Schedule additional sales staff",
                "Run promotional campaigns",
            ],
        }

        return {
            "success": True,
            "forecast": forecast,
            "timestamp": DateTimeHelper.get_current_time(),
        }

    except Exception as e:
        logger.error(f"Sales forecast error: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to generate sales forecast: {str(e)}",
        )
