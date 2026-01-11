# src/database/repositories/order_repository.py
"""
Repository for order operations and analytics.
"""

from datetime import datetime, timedelta, timezone
from decimal import Decimal
from typing import Any, Dict, List, Optional, Tuple
from uuid import UUID

from sqlalchemy import and_, case, desc, func, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import joinedload

from src.config.logging import get_logger
from src.core.exceptions import RepositoryError
from src.database.core.models import (
    Customer,
    Order,
    OrderItem,
    OrderStatus,
    Payment,
    Product,
    Shipment,
)
from src.database.crud.base_crud import CRUDBase

logger = get_logger(__name__)


class OrderRepository(CRUDBase[Order]):
    """Repository for order operations."""

    def __init__(self):
        super().__init__(Order)
        self.order_item_crud = CRUDBase(OrderItem)
        self.customer_crud = CRUDBase(Customer)
        self.product_crud = CRUDBase(Product)

    async def get_by_order_number(
        self, db: AsyncSession, order_number: str
    ) -> Optional[Order]:
        """Get order by order number."""
        return await self.get_by(db, order_number=order_number)

    async def get_order_with_details(
        self, db: AsyncSession, order_id: UUID
    ) -> Optional[Dict[str, Any]]:
        """Get order with all related details (items, customer, shipments, payments)."""
        order = await self.get(db, order_id)
        if not order:
            return None

        # Get order items with product details
        items_query = (
            select(OrderItem, Product.name, Product.sku, Product.category)
            .join(Product)
            .where(OrderItem.order_id == order_id)
        )

        items_result = await db.execute(items_query)
        items_with_products = items_result.all()

        # Get shipments
        shipment_query = select(Shipment).where(Shipment.order_id == order_id)
        shipment_result = await db.execute(shipment_query)
        shipments = shipment_result.scalars().all()

        # Get payments
        payment_query = select(Payment).where(Payment.order_id == order_id)
        payment_result = await db.execute(payment_query)
        payments = payment_result.scalars().all()

        # Get customer
        customer = await self.customer_crud.get(db, order.customer_id)

        return {
            "order": order,
            "customer": customer,
            "items": [
                {
                    "order_item": item.OrderItem,
                    "product_name": item.name,
                    "sku": item.sku,
                    "category": item.category,
                }
                for item in items_with_products
            ],
            "shipments": shipments,
            "payments": payments,
        }

    async def search_orders(
        self,
        db: AsyncSession,
        customer_email: Optional[str] = None,
        customer_name: Optional[str] = None,
        order_number: Optional[str] = None,
        status: Optional[str] = None,
        date_from: Optional[datetime] = None,
        date_to: Optional[datetime] = None,
        min_amount: Optional[float] = None,
        max_amount: Optional[float] = None,
        limit: int = 100,
    ) -> List[Order]:
        """Search orders with various filters."""
        query = select(Order).options(joinedload(Order.customer))

        conditions = []

        if customer_email:
            # Join with customer to filter by email
            query = query.join(Customer)
            conditions.append(Customer.email.ilike(f"%{customer_email}%"))

        if customer_name:
            if "Customer" not in [str(j.right) for j in query._setup_joins]:
                query = query.join(Customer)
            conditions.append(
                or_(
                    Customer.first_name.ilike(f"%{customer_name}%"),
                    Customer.last_name.ilike(f"%{customer_name}%"),
                )
            )

        if order_number:
            conditions.append(Order.order_number.ilike(f"%{order_number}%"))

        if status:
            conditions.append(Order.status == status)

        if date_from:
            conditions.append(Order.order_date >= date_from)

        if date_to:
            conditions.append(Order.order_date <= date_to)

        if min_amount:
            conditions.append(Order.total_amount >= min_amount)

        if max_amount:
            conditions.append(Order.total_amount <= max_amount)

        if conditions:
            query = query.where(and_(*conditions))

        query = query.order_by(desc(Order.order_date)).limit(limit)

        result = await db.execute(query)
        orders = result.scalars().all()

        return orders

    async def get_orders_by_status(
        self, db: AsyncSession, status: OrderStatus, limit: int = 100
    ) -> List[Order]:
        """Get orders by status."""
        return await self.get_multi(
            db,
            filters={"status": status},
            limit=limit,
            order_by="order_date",
            descending=True,
        )

    async def get_pending_orders(
        self, db: AsyncSession, hours_threshold: int = 24
    ) -> List[Order]:
        """Get orders that are pending for longer than threshold."""
        threshold_time = datetime.now(timezone.utc) - timedelta(hours=hours_threshold)

        query = (
            select(Order)
            .where(
                and_(
                    Order.status == OrderStatus.PENDING,
                    Order.order_date < threshold_time,
                )
            )
            .order_by(Order.order_date)
        )

        result = await db.execute(query)
        return result.scalars().all()

    async def update_order_with_items(
        self, db: AsyncSession, order_id: UUID, items: List[Dict[str, Any]], **kwargs
    ) -> Optional[Order]:
        """Update an order and its items."""
        try:
            order = await self.get(db, order_id)
            if not order:
                return None

            # Remove existing items
            delete_query = select(OrderItem).where(OrderItem.order_id == order_id)
            result = await db.execute(delete_query)
            existing_items = result.scalars().all()

            for item in existing_items:
                await db.delete(item)

            # Calculate new totals
            subtotal = Decimal("0")
            new_items = []

            for item in items:
                product = await self.product_crud.get(db, item["product_id"])
                if not product:
                    raise ValueError(f"Product not found: {item['product_id']}")

                quantity = item.get("quantity", 1)
                unit_price = item.get("unit_price", product.base_price)
                discount = item.get("discount_percentage", 0)

                line_total = unit_price * quantity * (1 - discount / 100)
                subtotal += line_total

                new_items.append(
                    {
                        "order_id": order_id,
                        "product_id": product.id,
                        "quantity": quantity,
                        "unit_price": unit_price,
                        "discount_percentage": discount,
                        "line_total": line_total,
                    }
                )

            # Recalculate order totals
            tax_rate = Decimal("0.08")  # 8%
            tax_amount = subtotal * tax_rate
            shipping_cost = order.shipping_cost or Decimal("15.00")
            total_amount = subtotal + tax_amount + shipping_cost

            # Update order
            update_data = {
                "subtotal": subtotal,
                "tax_amount": tax_amount,
                "total_amount": total_amount,
                **kwargs,
            }

            updated_order = await self.update(
                db, db_obj=order, obj_in=update_data, commit=False
            )

            # Create new items
            for item_data in new_items:
                order_item = OrderItem(**item_data)
                db.add(order_item)

            await db.commit()
            await db.refresh(updated_order)

            logger.info(
                f"Updated order {order.order_number} with {len(new_items)} items"
            )
            return updated_order

        except Exception as e:
            await db.rollback()
            logger.error(f"Failed to update order: {e}")
            raise

    async def cancel_order(
        self, db: AsyncSession, order_id: UUID, reason: Optional[str] = None
    ) -> Optional[Order]:
        """Cancel an order and release inventory."""
        try:
            order = await self.get(db, order_id)
            if not order:
                return None

            if order.status in [
                OrderStatus.CANCELLED,
                OrderStatus.SHIPPED,
                OrderStatus.DELIVERED,
            ]:
                raise ValueError(f"Cannot cancel order in status: {order.status}")

            # Get order items to release inventory
            items_query = select(OrderItem).where(OrderItem.order_id == order_id)
            result = await db.execute(items_query)
            items = result.scalars().all()

            # Release reserved inventory for each item
            from src.database.repositories.inventory_repository import (
                InventoryRepository,
            )

            inventory_repo = InventoryRepository()

            for item in items:
                # Find which warehouse the item was allocated from
                if item.allocated_from_warehouse:
                    await inventory_repo.release_inventory(
                        db,
                        item.product_id,
                        item.quantity,
                        item.allocated_from_warehouse,
                    )

            # Update order status
            update_data = {
                "status": OrderStatus.CANCELLED,
                "cancelled_date": datetime.now(timezone.utc),
                "processing_notes": f"Cancelled: {reason}" if reason else "Cancelled",
            }

            cancelled_order = await self.update(db, db_obj=order, obj_in=update_data)

            logger.info(f"Cancelled order {order.order_number}")
            return cancelled_order

        except Exception as e:
            await db.rollback()
            logger.error(f"Failed to cancel order: {e}")
            raise

    async def get_order_analytics(
        self, db: AsyncSession, period_days: int = 30
    ) -> Dict[str, Any]:
        """Get order analytics for a period."""
        end_date = datetime.now(timezone.utc)
        start_date = end_date - timedelta(days=period_days)

        # Total orders and revenue
        total_query = select(
            func.count(Order.id).label("total_orders"),
            func.sum(Order.total_amount).label("total_revenue"),
            func.avg(Order.total_amount).label("avg_order_value"),
        ).where(
            and_(
                Order.order_date >= start_date,
                Order.order_date <= end_date,
                Order.status.not_in([OrderStatus.CANCELLED, OrderStatus.REFUNDED]),
            )
        )

        total_result = await db.execute(total_query)
        total_stats = total_result.first()

        # Orders by status
        status_query = (
            select(
                Order.status,
                func.count(Order.id).label("count"),
                func.sum(Order.total_amount).label("revenue"),
            )
            .where(and_(Order.order_date >= start_date, Order.order_date <= end_date))
            .group_by(Order.status)
        )

        status_result = await db.execute(status_query)
        status_stats = {
            row.status.value: {"count": row.count, "revenue": float(row.revenue or 0)}
            for row in status_result.all()
        }

        # Daily trends
        daily_query = (
            select(
                func.date(Order.order_date).label("order_date"),
                func.count(Order.id).label("order_count"),
                func.sum(Order.total_amount).label("daily_revenue"),
            )
            .where(
                and_(
                    Order.order_date >= start_date,
                    Order.order_date <= end_date,
                    Order.status.not_in([OrderStatus.CANCELLED, OrderStatus.REFUNDED]),
                )
            )
            .group_by(func.date(Order.order_date))
            .order_by(func.date(Order.order_date))
        )

        daily_result = await db.execute(daily_query)
        daily_trends = [
            {
                "date": row.order_date.isoformat(),
                "order_count": row.order_count,
                "revenue": float(row.daily_revenue or 0),
            }
            for row in daily_result.all()
        ]

        # Top products by revenue
        product_query = (
            select(
                Product.name,
                Product.sku,
                func.sum(OrderItem.quantity).label("total_quantity"),
                func.sum(OrderItem.line_total).label("total_revenue"),
            )
            .join(OrderItem, OrderItem.product_id == Product.id)
            .join(Order, Order.id == OrderItem.order_id)
            .where(
                and_(
                    Order.order_date >= start_date,
                    Order.order_date <= end_date,
                    Order.status.not_in([OrderStatus.CANCELLED, OrderStatus.REFUNDED]),
                )
            )
            .group_by(Product.id, Product.name, Product.sku)
            .order_by(func.sum(OrderItem.line_total).desc())
            .limit(10)
        )

        product_result = await db.execute(product_query)
        top_products = [
            {
                "product_name": row.name,
                "sku": row.sku,
                "quantity_sold": row.total_quantity,
                "revenue": float(row.total_revenue or 0),
            }
            for row in product_result.all()
        ]

        return {
            "period": {
                "start_date": start_date.isoformat(),
                "end_date": end_date.isoformat(),
                "days": period_days,
            },
            "totals": {
                "total_orders": total_stats.total_orders or 0,
                "total_revenue": float(total_stats.total_revenue or 0),
                "average_order_value": float(total_stats.avg_order_value or 0),
            },
            "status_distribution": status_stats,
            "daily_trends": daily_trends,
            "top_products": top_products,
        }

    async def get_fulfillment_metrics(
        self, db: AsyncSession, days: int = 30
    ) -> Dict[str, Any]:
        """Get order fulfillment metrics."""
        cutoff_date = datetime.now(timezone.utc) - timedelta(days=days)

        # Fulfillment time (order to shipment)
        fulfillment_query = select(
            func.avg(
                func.extract("epoch", Order.shipped_date - Order.order_date) / 3600
            ).label("avg_fulfillment_hours"),
            func.min(
                func.extract("epoch", Order.shipped_date - Order.order_date) / 3600
            ).label("min_fulfillment_hours"),
            func.max(
                func.extract("epoch", Order.shipped_date - Order.order_date) / 3600
            ).label("max_fulfillment_hours"),
        ).where(
            and_(
                Order.order_date >= cutoff_date,
                Order.shipped_date.is_not(None),
                Order.status.in_([OrderStatus.SHIPPED, OrderStatus.DELIVERED]),
            )
        )

        fulfillment_result = await db.execute(fulfillment_query)
        fulfillment_stats = fulfillment_result.first()

        # On-time shipment rate
        ontime_query = select(
            func.count(Order.id).label("total_orders"),
            func.sum(
                case((Order.shipped_date <= Order.required_date, 1), else_=0)
            ).label("ontime_orders"),
        ).where(
            and_(
                Order.order_date >= cutoff_date,
                Order.shipped_date.is_not(None),
                Order.required_date.is_not(None),
                Order.status.in_([OrderStatus.SHIPPED, OrderStatus.DELIVERED]),
            )
        )

        ontime_result = await db.execute(ontime_query)
        ontime_stats = ontime_result.first()

        total_orders = ontime_stats.total_orders or 0
        ontime_orders = ontime_stats.ontime_orders or 0
        ontime_rate = (ontime_orders / total_orders * 100) if total_orders > 0 else 0

        # Backorder rate
        backorder_query = select(func.count(Order.id).label("backorder_count")).where(
            and_(
                Order.order_date >= cutoff_date,
                Order.status == OrderStatus.PROCESSING,
                Order.processing_notes.ilike("%backorder%"),
            )
        )

        backorder_result = await db.execute(backorder_query)
        backorder_count = backorder_result.scalar() or 0

        return {
            "period_days": days,
            "fulfillment_time_hours": {
                "average": round(fulfillment_stats.avg_fulfillment_hours or 0, 2),
                "minimum": round(fulfillment_stats.min_fulfillment_hours or 0, 2),
                "maximum": round(fulfillment_stats.max_fulfillment_hours or 0, 2),
            },
            "on_time_shipment": {
                "total_orders": total_orders,
                "ontime_orders": ontime_orders,
                "ontime_rate": round(ontime_rate, 2),
            },
            "backorders": {
                "count": backorder_count,
                "rate": round(
                    (backorder_count / total_orders * 100) if total_orders > 0 else 0, 2
                ),
            },
        }

    async def get_revenue_by_agent(
        self,
        db: AsyncSession,
        start_date: Optional[datetime] = None,
        end_date: Optional[datetime] = None,
    ) -> List[Dict[str, Any]]:
        """Get revenue generated by each sales agent."""
        query = select(
            Order.assigned_agent_id,
            func.count(Order.id).label("order_count"),
            func.sum(Order.total_amount).label("total_revenue"),
            func.avg(Order.total_amount).label("avg_order_value"),
        ).where(
            and_(
                Order.status.not_in([OrderStatus.CANCELLED, OrderStatus.REFUNDED]),
                Order.assigned_agent_id.is_not(None),
            )
        )

        if start_date:
            query = query.where(Order.order_date >= start_date)
        if end_date:
            query = query.where(Order.order_date <= end_date)

        query = query.group_by(Order.assigned_agent_id).order_by(
            func.sum(Order.total_amount).desc()
        )

        result = await db.execute(query)
        agent_stats = result.all()

        # Get agent names
        from src.database.repositories.agent_repository import AgentRepository

        agent_repo = AgentRepository()

        detailed_stats = []
        for stat in agent_stats:
            agent = await agent_repo.get(db, stat.assigned_agent_id)
            if agent:
                detailed_stats.append(
                    {
                        "agent_id": str(stat.assigned_agent_id),
                        "agent_name": agent.name,
                        "agent_role": agent.role,
                        "order_count": stat.order_count,
                        "total_revenue": float(stat.total_revenue or 0),
                        "average_order_value": float(stat.avg_order_value or 0),
                    }
                )

        return detailed_stats

    async def create_shipment_for_order(
        self,
        db: AsyncSession,
        order_id: UUID,
        tracking_number: str,
        carrier: str,
        **kwargs,
    ) -> Optional[Shipment]:
        """Create a shipment for an order."""
        from src.database.core.models import Shipment

        order = await self.get(db, order_id)
        if not order:
            return None

        # Check if shipment already exists
        existing_query = select(Shipment).where(Shipment.order_id == order_id)
        existing_result = await db.execute(existing_query)
        existing_shipment = existing_result.scalar_one_or_none()

        if existing_shipment:
            raise ValueError(f"Shipment already exists for order {order.order_number}")

        # Create shipment
        shipment_data = {
            "order_id": order_id,
            "tracking_number": tracking_number,
            "carrier": carrier,
            "from_address": {
                "name": "Beaver's Choice Paper Company",
                "street": "123 Paper Mill Road",
                "city": "Portland",
                "state": "OR",
                "zip": "97201",
                "country": "USA",
            },
            "to_address": order.shipping_address,
            "shipped_date": datetime.now(timezone.utc),
            **kwargs,
        }

        shipment = Shipment(**shipment_data)
        db.add(shipment)

        # Update order status
        await self.update(
            db,
            db_obj=order,
            obj_in={
                "status": OrderStatus.SHIPPED,
                "shipped_date": datetime.now(timezone.utc),
            },
            commit=False,
        )

        await db.commit()
        await db.refresh(shipment)

        logger.info(
            f"Created shipment {tracking_number} for order {order.order_number}"
        )
        return shipment

    async def get_order_timeline(
        self, db: AsyncSession, order_id: UUID
    ) -> List[Dict[str, Any]]:
        """Get timeline of events for an order."""
        order = await self.get(db, order_id)
        if not order:
            return []

        timeline = []

        # Order created
        timeline.append(
            {
                "event": "order_created",
                "timestamp": order.created_at.isoformat(),
                "description": f"Order {order.order_number} created",
                "details": {
                    "customer_id": str(order.customer_id),
                    "total_amount": float(order.total_amount),
                    "status": order.status.value,
                },
            }
        )

        # Order confirmed (if different from created)
        if order.order_date and order.order_date != order.created_at:
            timeline.append(
                {
                    "event": "order_confirmed",
                    "timestamp": order.order_date.isoformat(),
                    "description": "Order confirmed",
                    "details": {},
                }
            )

        # Payments
        payment_query = select(Payment).where(Payment.order_id == order_id)
        payment_result = await db.execute(payment_query)
        payments = payment_result.scalars().all()

        for payment in payments:
            timeline.append(
                {
                    "event": "payment_" + payment.status,
                    "timestamp": payment.payment_date.isoformat(),
                    "description": f"Payment {payment.status}: ${payment.amount}",
                    "details": {
                        "transaction_id": payment.transaction_id,
                        "method": payment.payment_method,
                        "status": payment.status,
                    },
                }
            )

        # Status changes
        if order.shipped_date:
            timeline.append(
                {
                    "event": "order_shipped",
                    "timestamp": order.shipped_date.isoformat(),
                    "description": "Order shipped",
                    "details": {},
                }
            )

        if order.delivered_date:
            timeline.append(
                {
                    "event": "order_delivered",
                    "timestamp": order.delivered_date.isoformat(),
                    "description": "Order delivered",
                    "details": {},
                }
            )

        if order.cancelled_date:
            timeline.append(
                {
                    "event": "order_cancelled",
                    "timestamp": order.cancelled_date.isoformat(),
                    "description": "Order cancelled",
                    "details": {"notes": order.processing_notes},
                }
            )

        # Sort by timestamp
        timeline.sort(key=lambda x: x["timestamp"])

        return timeline

    async def get_order(self, db: AsyncSession, order_id: UUID) -> Optional[Order]:
        """Get order by ID."""
        return await self.get(db, order_id)

    async def update_order_status(self, order_id: str, status: str) -> bool:
        """
        Update the status of an order associated with a shipment.

        Args:
            order_id: Order ID
            status: New status

        Returns:
            True if successful
        """
        try:
            query = (
                update(Order)
                .where(Order.order_id == order_id)
                .values(status=status, updated_at=datetime.now(timezone.utc))
            )

            await self.session.execute(query)
            logger.info(f"Updated order {order_id} status to {status}")
            return True

        except Exception as e:
            logger.error(f"Failed to update order {order_id} status: {e}")
            raise RepositoryError(f"Failed to update order status: {e}")
