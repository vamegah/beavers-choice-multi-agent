# src/database/repositories/sales_repository.py
"""
Repository for sales-related operations.
Handles Quotes, Orders, and related sales data.
"""

from datetime import datetime, timedelta, timezone
from decimal import Decimal
from typing import Any, Dict, List, Optional, Tuple
from uuid import UUID

from sqlalchemy import and_, case, func, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from src.config import get_logger
from src.database.core.models import (
    Customer,
    Order,
    OrderItem,
    OrderStatus,
    Product,
    Quote,
    QuoteItem,
    QuoteStatus,
)
from src.database.crud.base_crud import CRUDBase as BaseCRUD

logger = get_logger(__name__)


class SalesRepository:
    """Repository for sales operations."""

    def __init__(self):
        self.order_crud = BaseCRUD(Order)
        self.quote_crud = BaseCRUD(Quote)
        self.customer_crud = BaseCRUD(Customer)
        self.product_crud = BaseCRUD(Product)

    # Order Operations

    async def create_order(
        self,
        db: AsyncSession,
        customer_id: UUID,
        items: List[Dict[str, Any]],
        shipping_address: Dict[str, Any],
        **kwargs,
    ) -> Optional[Order]:
        """Create a new order with items."""
        try:
            # Calculate order totals
            subtotal = Decimal("0")
            order_items = []

            for item in items:
                product = await self.product_crud.get(db, item["product_id"])
                if not product:
                    raise ValueError(f"Product not found: {item['product_id']}")

                quantity = item.get("quantity", 1)
                unit_price = item.get("unit_price", product.base_price)
                discount = item.get("discount_percentage", 0)

                line_total = unit_price * quantity * (1 - discount / 100)
                subtotal += line_total

                order_items.append(
                    {
                        "product_id": product.id,
                        "quantity": quantity,
                        "unit_price": unit_price,
                        "discount_percentage": discount,
                        "line_total": line_total,
                    }
                )

            # Calculate taxes and shipping (simplified)
            tax_rate = Decimal("0.08")  # 8%
            tax_amount = subtotal * tax_rate
            shipping_cost = Decimal("15.00")  # Fixed shipping for now
            total_amount = subtotal + tax_amount + shipping_cost

            # Create order
            order_data = {
                "customer_id": customer_id,
                "shipping_address": shipping_address,
                "subtotal": subtotal,
                "tax_amount": tax_amount,
                "shipping_cost": shipping_cost,
                "total_amount": total_amount,
                **kwargs,
            }

            order = await self.order_crud.create(db, order_data, commit=False)

            # Create order items
            for item_data in order_items:
                item_data["order_id"] = order.id
                order_item = OrderItem(**item_data)
                db.add(order_item)

            await db.commit()
            await db.refresh(order)

            logger.info(
                f"Created order {order.order_number} for customer {customer_id}"
            )
            return order

        except Exception as e:
            await db.rollback()
            logger.error(f"Failed to create order: {e}")
            raise

    async def get_customer_orders(
        self,
        db: AsyncSession,
        customer_id: UUID,
        status: Optional[str] = None,
        limit: int = 50,
    ) -> List[Order]:
        """Get orders for a customer."""
        filters = {"customer_id": customer_id}
        if status:
            filters["status"] = status

        return await self.order_crud.get_multi(
            db, filters=filters, limit=limit, order_by="order_date", descending=True
        )

    async def get_quote(
        self,
        db: AsyncSession,
        quote_id: UUID,
    ) -> Optional[Quote]:
        """Get a quote by ID."""
        return await self.quote_crud.get(db, quote_id)

    async def get_sales_metrics(
        self,
        db: AsyncSession,
        start_date: Optional[datetime] = None,
        end_date: Optional[datetime] = None,
    ) -> Dict[str, Any]:
        """Get comprehensive sales metrics including orders, revenue, and quotes."""
        # Get order metrics
        order_stats = await self.get_sales_stats(db, start_date, end_date)

        # Get quote metrics
        quote_stats = await self.get_quote_conversion_rate(db, start_date, end_date)

        # Get sales funnel data
        funnel_data = await self.get_sales_funnel_data(db, start_date, end_date)

        return {
            "orders": order_stats,
            "quotes": quote_stats,
            "funnel": funnel_data,
        }

    async def update_order_status(
        self,
        db: AsyncSession,
        order_id: UUID,
        status: OrderStatus,
        notes: Optional[str] = None,
    ) -> Optional[Order]:
        """Update order status."""
        order = await self.order_crud.get(db, order_id)
        if not order:
            return None

        update_data = {"status": status}
        if notes:
            update_data["processing_notes"] = notes

        # Set timestamps based on status
        now = datetime.now(timezone.utc)
        if status == OrderStatus.SHIPPED:
            update_data["shipped_date"] = now
        elif status == OrderStatus.DELIVERED:
            update_data["delivered_date"] = now
        elif status == OrderStatus.CANCELLED:
            update_data["cancelled_date"] = now

        return await self.order_crud.update(db, db_obj=order, obj_in=update_data)

    async def get_order_with_items(
        self, db: AsyncSession, order_id: UUID
    ) -> Optional[Tuple[Order, List[OrderItem]]]:
        """Get order with its items."""
        order = await self.order_crud.get(db, order_id)
        if not order:
            return None

        # Get order items
        query = select(OrderItem).where(OrderItem.order_id == order_id)
        result = await db.execute(query)
        items = result.scalars().all()

        return order, items

    async def get_sales_stats(
        self,
        db: AsyncSession,
        start_date: Optional[datetime] = None,
        end_date: Optional[datetime] = None,
    ) -> Dict[str, Any]:
        """Get sales statistics for a period."""
        query = select(
            func.count(Order.id).label("total_orders"),
            func.sum(Order.total_amount).label("total_revenue"),
            func.avg(Order.total_amount).label("average_order_value"),
            func.count(func.distinct(Order.customer_id)).label("unique_customers"),
        ).where(Order.status.not_in([OrderStatus.CANCELLED, OrderStatus.REFUNDED]))

        if start_date:
            query = query.where(Order.order_date >= start_date)
        if end_date:
            query = query.where(Order.order_date <= end_date)

        result = await db.execute(query)
        stats = result.first()

        return {
            "total_orders": stats.total_orders or 0,
            "total_revenue": float(stats.total_revenue or 0),
            "average_order_value": float(stats.average_order_value or 0),
            "unique_customers": stats.unique_customers or 0,
        }

    # Quote Operations

    async def create_quote(
        self, db: AsyncSession, customer_id: UUID, items: List[Dict[str, Any]], **kwargs
    ) -> Optional[Quote]:
        """Create a new quote."""
        try:
            # Calculate quote totals
            subtotal = Decimal("0")
            quote_items = []

            for item in items:
                product = await self.product_crud.get(db, item["product_id"])
                if not product:
                    raise ValueError(f"Product not found: {item['product_id']}")

                quantity = item.get("quantity", 1)
                unit_price = item.get("unit_price", product.base_price)
                discount = item.get("discount_percentage", 0)

                line_total = unit_price * quantity * (1 - discount / 100)
                subtotal += line_total

                quote_items.append(
                    {
                        "product_id": product.id,
                        "quantity": quantity,
                        "unit_price": unit_price,
                        "discount_percentage": discount,
                        "line_total": line_total,
                        "notes": item.get("notes"),
                    }
                )

            # Calculate taxes (simplified)
            tax_rate = Decimal("0.08")
            tax_amount = subtotal * tax_rate
            total_amount = subtotal + tax_amount

            # Set expiry date (default 30 days)
            expiry_date = datetime.now(timezone.utc) + timedelta(
                days=kwargs.pop("valid_days", 30)
            )

            # Create quote
            quote_data = {
                "customer_id": customer_id,
                "subtotal": subtotal,
                "tax_amount": tax_amount,
                "total_amount": total_amount,
                "expiry_date": expiry_date,
                **kwargs,
            }

            quote = await self.quote_crud.create(db, quote_data, commit=False)

            # Create quote items
            for item_data in quote_items:
                item_data["quote_id"] = quote.id
                quote_item = QuoteItem(**item_data)
                db.add(quote_item)

            await db.commit()
            await db.refresh(quote)

            logger.info(
                f"Created quote {quote.quote_number} for customer {customer_id}"
            )
            return quote

        except Exception as e:
            await db.rollback()
            logger.error(f"Failed to create quote: {e}")
            raise

    async def convert_quote_to_order(
        self, db: AsyncSession, quote_id: UUID, shipping_address: Dict[str, Any]
    ) -> Optional[Order]:
        """Convert a quote to an order."""
        try:
            # Get quote with items
            quote = await self.quote_crud.get(db, quote_id)
            if not quote or quote.status != QuoteStatus.ACCEPTED:
                raise ValueError("Quote not found or not accepted")

            # Get quote items
            query = select(QuoteItem).where(QuoteItem.quote_id == quote_id)
            result = await db.execute(query)
            quote_items = result.scalars().all()

            # Convert to order items format
            items = []
            for quote_item in quote_items:
                items.append(
                    {
                        "product_id": quote_item.product_id,
                        "quantity": quote_item.quantity,
                        "unit_price": quote_item.unit_price,
                        "discount_percentage": quote_item.discount_percentage,
                    }
                )

            # Create order
            order = await self.create_order(
                db,
                customer_id=quote.customer_id,
                items=items,
                shipping_address=shipping_address,
                source="quote",
                assigned_agent_id=quote.created_by_agent_id,
            )

            if order:
                # Update quote with conversion info
                await self.quote_crud.update(
                    db,
                    db_obj=quote,
                    obj_in={
                        "converted_to_order_id": order.id,
                        "conversion_date": datetime.now(timezone.utc),
                    },
                )

            return order

        except Exception as e:
            await db.rollback()
            logger.error(f"Failed to convert quote to order: {e}")
            raise

    async def get_expired_quotes(
        self, db: AsyncSession, days_old: int = 30
    ) -> List[Quote]:
        """Get quotes that have expired."""
        expiry_cutoff = datetime.now(timezone.utc) - timedelta(days=days_old)

        query = select(Quote).where(
            and_(
                Quote.expiry_date < datetime.now(timezone.utc),
                Quote.status == QuoteStatus.SENT,
            )
        )

        result = await db.execute(query)
        return result.scalars().all()

    async def get_quote_conversion_rate(
        self,
        db: AsyncSession,
        start_date: Optional[datetime] = None,
        end_date: Optional[datetime] = None,
    ) -> Dict[str, Any]:
        """Calculate quote conversion rate."""
        query = select(
            func.count(Quote.id).label("total_quotes"),
            func.sum(
                case((Quote.converted_to_order_id.is_not(None), 1), else_=0)
            ).label("converted_quotes"),
        )

        if start_date:
            query = query.where(Quote.created_at >= start_date)
        if end_date:
            query = query.where(Quote.created_at <= end_date)

        result = await db.execute(query)
        stats = result.first()

        total = stats.total_quotes or 0
        converted = stats.converted_quotes or 0

        conversion_rate = (converted / total * 100) if total > 0 else 0

        return {
            "total_quotes": total,
            "converted_quotes": converted,
            "conversion_rate": round(conversion_rate, 2),
        }

    # Customer Sales Analytics

    async def get_customer_purchase_history(
        self, db: AsyncSession, customer_id: UUID
    ) -> Dict[str, Any]:
        """Get customer purchase history and statistics."""
        customer = await self.customer_crud.get(db, customer_id)
        if not customer:
            raise ValueError(f"Customer not found: {customer_id}")

        # Get customer orders
        orders = await self.get_customer_orders(db, customer_id)

        # Calculate statistics
        total_spent = sum(
            order.total_amount
            for order in orders
            if order.status != OrderStatus.CANCELLED
        )
        order_count = len([o for o in orders if o.status != OrderStatus.CANCELLED])
        avg_order_value = total_spent / order_count if order_count > 0 else 0

        # Get favorite products
        product_query = (
            select(
                OrderItem.product_id,
                func.sum(OrderItem.quantity).label("total_quantity"),
                func.sum(OrderItem.line_total).label("total_spent"),
            )
            .join(Order)
            .where(
                and_(
                    Order.customer_id == customer_id,
                    Order.status.not_in([OrderStatus.CANCELLED, OrderStatus.REFUNDED]),
                )
            )
            .group_by(OrderItem.product_id)
            .order_by(func.sum(OrderItem.line_total).desc())
        )

        result = await db.execute(product_query)
        favorite_products = result.all()

        return {
            "customer": {
                "id": str(customer.id),
                "name": customer.full_name,
                "tier": customer.customer_tier,
                "since": customer.created_at.isoformat(),
            },
            "statistics": {
                "total_orders": order_count,
                "total_spent": float(total_spent),
                "average_order_value": float(avg_order_value),
                "last_order_date": (
                    customer.last_order_date.isoformat()
                    if customer.last_order_date
                    else None
                ),
            },
            "favorite_products": [
                {
                    "product_id": str(row.product_id),
                    "total_quantity": row.total_quantity,
                    "total_spent": float(row.total_spent),
                }
                for row in favorite_products[:5]  # Top 5 products
            ],
        }

    async def get_top_customers(
        self, db: AsyncSession, limit: int = 10, days: Optional[int] = None
    ) -> List[Dict[str, Any]]:
        """Get top customers by revenue."""
        query = (
            select(
                Customer.id,
                Customer.first_name,
                Customer.last_name,
                Customer.company_name,
                Customer.customer_tier,
                func.count(Order.id).label("order_count"),
                func.sum(Order.total_amount).label("total_spent"),
            )
            .join(Order)
            .where(
                and_(
                    Order.status.not_in([OrderStatus.CANCELLED, OrderStatus.REFUNDED]),
                    Customer.status == "active",
                )
            )
            .group_by(
                Customer.id,
                Customer.first_name,
                Customer.last_name,
                Customer.company_name,
                Customer.customer_tier,
            )
            .order_by(func.sum(Order.total_amount).desc())
        )

        if days:
            cutoff_date = datetime.now(timezone.utc) - timedelta(days=days)
            query = query.where(Order.order_date >= cutoff_date)

        query = query.limit(limit)

        result = await db.execute(query)
        rows = result.all()

        return [
            {
                "customer_id": str(row.id),
                "name": f"{row.first_name} {row.last_name}",
                "company": row.company_name,
                "tier": row.customer_tier,
                "order_count": row.order_count,
                "total_spent": float(row.total_spent or 0),
            }
            for row in rows
        ]

    async def get_sales_data(
        self,
        db: AsyncSession,
        start_date: Optional[datetime] = None,
        end_date: Optional[datetime] = None,
        group_by: str = "day",
    ) -> List[Dict[str, Any]]:
        """Get sales data grouped by time period."""
        # Determine date truncation based on grouping
        if group_by == "day":
            date_trunc = func.date_trunc("day", Order.order_date)
        elif group_by == "week":
            date_trunc = func.date_trunc("week", Order.order_date)
        elif group_by == "month":
            date_trunc = func.date_trunc("month", Order.order_date)
        else:
            date_trunc = func.date_trunc("day", Order.order_date)

        query = (
            select(
                date_trunc.label("period"),
                func.count(Order.id).label("order_count"),
                func.sum(Order.total_amount).label("revenue"),
                func.avg(Order.total_amount).label("avg_order_value"),
            )
            .where(Order.status.not_in([OrderStatus.CANCELLED, OrderStatus.REFUNDED]))
            .group_by("period")
            .order_by("period")
        )

        if start_date:
            query = query.where(Order.order_date >= start_date)
        if end_date:
            query = query.where(Order.order_date <= end_date)

        result = await db.execute(query)
        rows = result.all()

        return [
            {
                "period": row.period.isoformat() if row.period else None,
                "order_count": row.order_count or 0,
                "revenue": float(row.revenue or 0),
                "avg_order_value": float(row.avg_order_value or 0),
            }
            for row in rows
        ]

    async def get_customer_purchase_summary(
        self, db: AsyncSession, customer_id: UUID
    ) -> Dict[str, Any]:
        """Get summarized purchase information for a customer."""
        customer = await self.customer_crud.get(db, customer_id)
        if not customer:
            raise ValueError(f"Customer not found: {customer_id}")

        # Get order statistics
        order_query = select(
            func.count(Order.id).label("total_orders"),
            func.sum(Order.total_amount).label("total_spent"),
            func.avg(Order.total_amount).label("avg_order"),
            func.max(Order.order_date).label("last_order"),
            func.min(Order.order_date).label("first_order"),
        ).where(
            and_(
                Order.customer_id == customer_id,
                Order.status.not_in([OrderStatus.CANCELLED, OrderStatus.REFUNDED]),
            )
        )

        result = await db.execute(order_query)
        stats = result.first()

        return {
            "customer_id": str(customer_id),
            "total_orders": stats.total_orders or 0,
            "total_spent": float(stats.total_spent or 0),
            "average_order_value": float(stats.avg_order or 0),
            "first_order_date": stats.first_order.isoformat()
            if stats.first_order
            else None,
            "last_order_date": stats.last_order.isoformat()
            if stats.last_order
            else None,
        }

    async def get_product_performance(
        self,
        db: AsyncSession,
        start_date: Optional[datetime] = None,
        end_date: Optional[datetime] = None,
        limit: int = 20,
    ) -> List[Dict[str, Any]]:
        """Get product performance metrics."""
        query = (
            select(
                Product.id,
                Product.name,
                Product.sku,
                func.sum(OrderItem.quantity).label("units_sold"),
                func.sum(OrderItem.line_total).label("revenue"),
                func.count(func.distinct(Order.customer_id)).label("unique_buyers"),
                func.avg(OrderItem.unit_price).label("avg_price"),
            )
            .join(OrderItem, Product.id == OrderItem.product_id)
            .join(Order, OrderItem.order_id == Order.id)
            .where(Order.status.not_in([OrderStatus.CANCELLED, OrderStatus.REFUNDED]))
            .group_by(Product.id, Product.name, Product.sku)
            .order_by(func.sum(OrderItem.line_total).desc())
            .limit(limit)
        )

        if start_date:
            query = query.where(Order.order_date >= start_date)
        if end_date:
            query = query.where(Order.order_date <= end_date)

        result = await db.execute(query)
        rows = result.all()

        return [
            {
                "product_id": str(row.id),
                "name": row.name,
                "sku": row.sku,
                "units_sold": row.units_sold or 0,
                "revenue": float(row.revenue or 0),
                "unique_buyers": row.unique_buyers or 0,
                "average_price": float(row.avg_price or 0),
            }
            for row in rows
        ]

    async def get_sales_funnel_data(
        self,
        db: AsyncSession,
        start_date: Optional[datetime] = None,
        end_date: Optional[datetime] = None,
    ) -> Dict[str, Any]:
        """Get sales funnel metrics from quotes to completed orders."""
        # Quote statistics
        quote_query = select(
            func.count(Quote.id).label("total_quotes"),
            func.count(case((Quote.status == QuoteStatus.SENT, 1))).label(
                "quotes_sent"
            ),
            func.count(case((Quote.status == QuoteStatus.ACCEPTED, 1))).label(
                "quotes_accepted"
            ),
            func.count(case((Quote.converted_to_order_id.is_not(None), 1))).label(
                "quotes_converted"
            ),
        )

        if start_date:
            quote_query = quote_query.where(Quote.created_at >= start_date)
        if end_date:
            quote_query = quote_query.where(Quote.created_at <= end_date)

        quote_result = await db.execute(quote_query)
        quote_stats = quote_result.first()

        # Order statistics
        order_query = select(
            func.count(Order.id).label("total_orders"),
            func.count(case((Order.status == OrderStatus.DELIVERED, 1))).label(
                "delivered_orders"
            ),
            func.count(case((Order.status == OrderStatus.CANCELLED, 1))).label(
                "cancelled_orders"
            ),
        )

        if start_date:
            order_query = order_query.where(Order.order_date >= start_date)
        if end_date:
            order_query = order_query.where(Order.order_date <= end_date)

        order_result = await db.execute(order_query)
        order_stats = order_result.first()

        total_quotes = quote_stats.total_quotes or 0
        quotes_converted = quote_stats.quotes_converted or 0
        total_orders = order_stats.total_orders or 0
        delivered_orders = order_stats.delivered_orders or 0

        return {
            "quotes": {
                "total": total_quotes,
                "sent": quote_stats.quotes_sent or 0,
                "accepted": quote_stats.quotes_accepted or 0,
                "converted": quotes_converted,
            },
            "orders": {
                "total": total_orders,
                "delivered": delivered_orders,
                "cancelled": order_stats.cancelled_orders or 0,
            },
            "conversion_rates": {
                "quote_to_order": round(
                    (quotes_converted / total_quotes * 100) if total_quotes > 0 else 0,
                    2,
                ),
                "order_completion": round(
                    (delivered_orders / total_orders * 100) if total_orders > 0 else 0,
                    2,
                ),
            },
        }

    async def get_won_deals(
        self,
        db: AsyncSession,
        start_date: Optional[datetime] = None,
        end_date: Optional[datetime] = None,
    ) -> List[Order]:
        """Get won deals (completed orders)."""
        query = select(Order).where(Order.status == OrderStatus.DELIVERED)

        if start_date:
            query = query.where(Order.delivered_date >= start_date)
        if end_date:
            query = query.where(Order.delivered_date <= end_date)

        query = query.order_by(Order.delivered_date.desc())
        result = await db.execute(query)
        return result.scalars().all()

    async def get_agent_sales(
        self,
        db: AsyncSession,
        agent_id: UUID,
        start_date: Optional[datetime] = None,
        end_date: Optional[datetime] = None,
    ) -> Dict[str, Any]:
        """Get sales performance for a specific agent."""
        query = select(
            func.count(Order.id).label("total_orders"),
            func.sum(Order.total_amount).label("total_revenue"),
            func.avg(Order.total_amount).label("avg_order_value"),
        ).where(
            and_(
                Order.assigned_agent_id == agent_id,
                Order.status.not_in([OrderStatus.CANCELLED, OrderStatus.REFUNDED]),
            )
        )

        if start_date:
            query = query.where(Order.order_date >= start_date)
        if end_date:
            query = query.where(Order.order_date <= end_date)

        result = await db.execute(query)
        stats = result.first()

        return {
            "agent_id": str(agent_id),
            "total_orders": stats.total_orders or 0,
            "total_revenue": float(stats.total_revenue or 0),
            "average_order_value": float(stats.avg_order_value or 0),
        }

    async def track_stage_conversion(
        self,
        db: AsyncSession,
        start_date: Optional[datetime] = None,
        end_date: Optional[datetime] = None,
    ) -> Dict[str, Any]:
        """Track conversion rates through quote and order stages."""
        return await self.get_sales_funnel_data(db, start_date, end_date)

    async def record_sale(
        self,
        db: AsyncSession,
        customer_id: UUID,
        items: List[Dict[str, Any]],
        shipping_address: Dict[str, Any],
        agent_id: Optional[UUID] = None,
        **kwargs,
    ) -> Optional[Order]:
        """Record a new sale (create an order)."""
        order_data = {}
        if agent_id:
            order_data["assigned_agent_id"] = agent_id
        order_data.update(kwargs)

        return await self.create_order(
            db, customer_id, items, shipping_address, **order_data
        )

    async def save_follow_up(
        self,
        db: AsyncSession,
        quote_id: UUID,
        notes: str,
        next_follow_up_date: Optional[datetime] = None,
    ) -> Optional[Quote]:
        """Save follow-up information for a quote."""
        quote = await self.quote_crud.get(db, quote_id)
        if not quote:
            return None

        update_data = {"notes": notes}
        if next_follow_up_date:
            update_data["next_follow_up_date"] = next_follow_up_date

        return await self.quote_crud.update(db, db_obj=quote, obj_in=update_data)

    async def get_conversion_rate(
        self,
        db: AsyncSession,
        start_date: Optional[datetime] = None,
        end_date: Optional[datetime] = None,
    ) -> float:
        """Get overall quote to order conversion rate."""
        stats = await self.get_quote_conversion_rate(db, start_date, end_date)
        return stats["conversion_rate"]

    async def update_lead_stage(
        self,
        db: AsyncSession,
        quote_id: UUID,
        status: QuoteStatus,
    ) -> Optional[Quote]:
        """Update the stage/status of a lead (quote)."""
        quote = await self.quote_crud.get(db, quote_id)
        if not quote:
            return None

        return await self.quote_crud.update(db, db_obj=quote, obj_in={"status": status})

    async def save_proposal(
        self,
        db: AsyncSession,
        customer_id: UUID,
        items: List[Dict[str, Any]],
        notes: Optional[str] = None,
        **kwargs,
    ) -> Optional[Quote]:
        """Save a new proposal (create a quote)."""
        if notes:
            kwargs["notes"] = notes
        return await self.create_quote(db, customer_id, items, **kwargs)

    async def save_lead(
        self,
        db: AsyncSession,
        customer_id: UUID,
        items: List[Dict[str, Any]],
        notes: Optional[str] = None,
        **kwargs,
    ) -> Optional[Quote]:
        """Save a new lead as a quote."""
        if notes:
            kwargs["notes"] = notes
        kwargs.setdefault("status", QuoteStatus.DRAFT)
        return await self.create_quote(db, customer_id, items, **kwargs)

    async def save_order(
        self,
        db: AsyncSession,
        customer_id: UUID,
        items: List[Dict[str, Any]],
        shipping_address: Dict[str, Any],
        **kwargs,
    ) -> Optional[Order]:
        """Save a new order."""
        return await self.create_order(
            db, customer_id, items, shipping_address, **kwargs
        )

    async def get_recent_orders(
        self,
        db: AsyncSession,
        limit: int = 10,
        days: Optional[int] = None,
    ) -> List[Order]:
        """Get recent orders, optionally filtered by days."""
        query = select(Order).order_by(Order.order_date.desc())

        if days:
            cutoff_date = datetime.now(timezone.utc) - timedelta(days=days)
            query = query.where(Order.order_date >= cutoff_date)

        query = query.limit(limit)
        result = await db.execute(query)
        return result.scalars().all()

    async def get_campaign(
        self,
        db: AsyncSession,
        campaign_id: UUID,
    ) -> Optional[Dict[str, Any]]:
        """Get campaign details by analyzing orders with campaign references."""
        # Query orders associated with this campaign
        query = (
            select(
                Order.id,
                Order.order_number,
                Order.customer_id,
                Order.total_amount,
                Order.order_date,
                Order.status,
            )
            .where(Order.campaign_id == campaign_id)
            .order_by(Order.order_date.desc())
        )

        result = await db.execute(query)
        orders = result.all()

        if not orders:
            return None

        return {
            "campaign_id": str(campaign_id),
            "total_orders": len(orders),
            "orders": [
                {
                    "id": str(order.id),
                    "order_number": order.order_number,
                    "customer_id": str(order.customer_id),
                    "total_amount": float(order.total_amount),
                    "order_date": order.order_date.isoformat(),
                    "status": order.status.value
                    if hasattr(order.status, "value")
                    else order.status,
                }
                for order in orders
            ],
        }

    async def get_campaign_metrics(
        self,
        db: AsyncSession,
        campaign_id: UUID,
        start_date: Optional[datetime] = None,
        end_date: Optional[datetime] = None,
    ) -> Dict[str, Any]:
        """Get performance metrics for a campaign."""
        query = select(
            func.count(Order.id).label("total_orders"),
            func.sum(Order.total_amount).label("total_revenue"),
            func.avg(Order.total_amount).label("avg_order_value"),
            func.count(func.distinct(Order.customer_id)).label("unique_customers"),
        ).where(
            and_(
                Order.campaign_id == campaign_id,
                Order.status.not_in([OrderStatus.CANCELLED, OrderStatus.REFUNDED]),
            )
        )

        if start_date:
            query = query.where(Order.order_date >= start_date)
        if end_date:
            query = query.where(Order.order_date <= end_date)

        result = await db.execute(query)
        stats = result.first()

        return {
            "campaign_id": str(campaign_id),
            "total_orders": stats.total_orders or 0,
            "total_revenue": float(stats.total_revenue or 0),
            "average_order_value": float(stats.avg_order_value or 0),
            "unique_customers": stats.unique_customers or 0,
        }
