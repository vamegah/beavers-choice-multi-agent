# src/database/repositories/inventory_repository.py
"""
Repository for inventory and product operations.
"""

from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional, Tuple
from uuid import UUID

from sqlalchemy import and_, case, func, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from src.config.logging import get_logger
from src.database.core.models import Inventory, Order, OrderItem, OrderStatus, Product
from src.database.crud.base_crud import CRUDBase

logger = get_logger(__name__)


class InventoryRepository:
    """Repository for inventory operations."""

    def __init__(self):
        self.product_crud = CRUDBase(Product)
        self.inventory_crud = CRUDBase(Inventory)
        self.order_crud = CRUDBase(Order)

    # Product Operations

    async def get_product_by_sku(self, db: AsyncSession, sku: str) -> Optional[Product]:
        """Get product by SKU."""
        return await self.product_crud.get_by(db, sku=sku)

    async def search_products(
        self,
        db: AsyncSession,
        query: Optional[str] = None,
        category: Optional[str] = None,
        min_price: Optional[float] = None,
        max_price: Optional[float] = None,
        in_stock: Optional[bool] = None,
        limit: int = 50,
    ) -> List[Product]:
        """Search products with filters."""
        filters = {}

        if category:
            filters["category"] = category

        if min_price is not None or max_price is not None:
            price_filters = {}
            if min_price is not None:
                price_filters["gte"] = min_price
            if max_price is not None:
                price_filters["lte"] = max_price
            filters["base_price"] = price_filters

        if in_stock is not None:
            # This would require a join with inventory
            pass

        products = await self.product_crud.get_multi(db, filters=filters, limit=limit)

        # Apply text search if query provided
        if query:
            query_lower = query.lower()
            products = [
                p
                for p in products
                if query_lower in p.name.lower()
                or query_lower in p.description.lower()
                or any(query_lower in kw.lower() for kw in (p.keywords or []))
            ]

        return products

    async def get_products_by_category(
        self, db: AsyncSession, category: str, subcategory: Optional[str] = None
    ) -> List[Product]:
        """Get products by category."""
        filters = {"category": category}
        if subcategory:
            filters["subcategory"] = subcategory

        return await self.product_crud.get_multi(db, filters=filters)

    async def update_product_pricing(
        self,
        db: AsyncSession,
        product_id: UUID,
        new_price: float,
        reason: Optional[str] = None,
    ) -> Optional[Product]:
        """Update product price."""
        product = await self.product_crud.get(db, product_id)
        if not product:
            return None

        # Store old price in attributes for audit
        attributes = product.attributes or {}
        price_history = attributes.get("price_history", [])
        price_history.append(
            {
                "old_price": float(product.base_price),
                "new_price": new_price,
                "changed_at": datetime.now(timezone.utc).isoformat(),
                "reason": reason,
            }
        )

        attributes["price_history"] = price_history[-10:]  # Keep last 10 changes

        return await self.product_crud.update(
            db,
            db_obj=product,
            obj_in={"base_price": new_price, "attributes": attributes},
        )

    # Inventory Operations

    async def get_inventory_for_product(
        self, db: AsyncSession, product_id: UUID, warehouse_id: Optional[str] = None
    ) -> List[Inventory]:
        """Get inventory records for a product."""
        filters = {"product_id": product_id}
        if warehouse_id:
            filters["warehouse_id"] = warehouse_id

        return await self.inventory_crud.get_multi(db, filters=filters)

    async def check_availability(
        self,
        db: AsyncSession,
        product_id: UUID,
        quantity: int,
        warehouse_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Check if a product is available in required quantity."""
        inventory_list = await self.get_inventory_for_product(
            db, product_id, warehouse_id
        )

        if not inventory_list:
            return {
                "available": False,
                "available_quantity": 0,
                "message": "Product not found in inventory",
            }

        total_available = sum(inv.quantity_available for inv in inventory_list)
        total_reserved = sum(inv.quantity_reserved for inv in inventory_list)
        total_on_order = sum(inv.quantity_on_order for inv in inventory_list)

        can_fulfill = total_available >= quantity

        return {
            "available": can_fulfill,
            "available_quantity": total_available,
            "reserved_quantity": total_reserved,
            "on_order_quantity": total_on_order,
            "total_quantity": total_available + total_reserved + total_on_order,
            "inventory_locations": [
                {
                    "warehouse_id": inv.warehouse_id,
                    "available": inv.quantity_available,
                    "reserved": inv.quantity_reserved,
                    "status": inv.status,
                }
                for inv in inventory_list
            ],
        }

    async def reserve_inventory(
        self,
        db: AsyncSession,
        product_id: UUID,
        quantity: int,
        warehouse_id: Optional[str] = None,
        reservation_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Reserve inventory for an order."""
        try:
            # Find available inventory
            query = select(Inventory).where(
                and_(
                    Inventory.product_id == product_id, Inventory.quantity_available > 0
                )
            )

            if warehouse_id:
                query = query.where(Inventory.warehouse_id == warehouse_id)

            query = query.order_by(Inventory.quantity_available.desc())

            result = await db.execute(query)
            inventory_records = result.scalars().all()

            if not inventory_records:
                return {
                    "success": False,
                    "message": "No inventory available",
                    "reserved_quantity": 0,
                }

            # Reserve inventory
            remaining_quantity = quantity
            reservations = []

            for inv in inventory_records:
                if remaining_quantity <= 0:
                    break

                to_reserve = min(inv.quantity_available, remaining_quantity)

                inv.quantity_available -= to_reserve
                inv.quantity_reserved += to_reserve

                # Update inventory status
                if inv.quantity_available <= inv.safety_stock:
                    inv.status = "low_stock"
                elif inv.quantity_available == 0:
                    inv.status = "out_of_stock"

                remaining_quantity -= to_reserve

                reservations.append(
                    {
                        "warehouse_id": inv.warehouse_id,
                        "quantity": to_reserve,
                        "inventory_id": str(inv.id),
                    }
                )

            if remaining_quantity > 0:
                # Couldn't reserve all requested quantity
                await db.rollback()
                return {
                    "success": False,
                    "message": f"Only {quantity - remaining_quantity} of {quantity} available",
                    "reserved_quantity": quantity - remaining_quantity,
                    "reservations": reservations,
                }

            await db.commit()

            logger.info(f"Reserved {quantity} of product {product_id}")
            return {
                "success": True,
                "message": f"Reserved {quantity} units",
                "reserved_quantity": quantity,
                "reservations": reservations,
                "reservation_id": reservation_id
                or f"res-{datetime.now(timezone.utc).timestamp()}",
            }

        except Exception as e:
            await db.rollback()
            logger.error(f"Failed to reserve inventory: {e}")
            return {"success": False, "message": str(e), "reserved_quantity": 0}

    async def release_inventory(
        self,
        db: AsyncSession,
        product_id: UUID,
        quantity: int,
        warehouse_id: Optional[str] = None,
        reservation_id: Optional[str] = None,
    ) -> bool:
        """Release reserved inventory."""
        try:
            query = select(Inventory).where(
                and_(
                    Inventory.product_id == product_id, Inventory.quantity_reserved > 0
                )
            )

            if warehouse_id:
                query = query.where(Inventory.warehouse_id == warehouse_id)

            result = await db.execute(query)
            inventory_records = result.scalars().all()

            if not inventory_records:
                return False

            # Release inventory
            remaining_quantity = quantity

            for inv in inventory_records:
                if remaining_quantity <= 0:
                    break

                to_release = min(inv.quantity_reserved, remaining_quantity)

                inv.quantity_reserved -= to_release
                inv.quantity_available += to_release

                # Update inventory status
                if inv.quantity_available > 0:
                    inv.status = "in_stock"

                remaining_quantity -= to_release

            await db.commit()

            logger.info(f"Released {quantity} of product {product_id}")
            return True

        except Exception as e:
            await db.rollback()
            logger.error(f"Failed to release inventory: {e}")
            return False

    async def update_inventory_levels(
        self,
        db: AsyncSession,
        product_id: UUID,
        warehouse_id: str,
        adjustment: int,
        adjustment_type: str,  # 'receipt', 'adjustment', 'damage', 'return'
        notes: Optional[str] = None,
    ) -> Optional[Inventory]:
        """Update inventory levels (positive or negative adjustment)."""
        inventory = await self.inventory_crud.get_by(
            db, product_id=product_id, warehouse_id=warehouse_id
        )

        if not inventory:
            # Create new inventory record
            product = await self.product_crud.get(db, product_id)
            if not product:
                return None

            inventory_data = {
                "product_id": product_id,
                "warehouse_id": warehouse_id,
                "warehouse_name": warehouse_id.replace("_", " ").title(),
                "quantity_available": max(adjustment, 0),
                "quantity_reserved": 0,
                "quantity_on_order": 0,
            }

            inventory = await self.inventory_crud.create(
                db, inventory_data, commit=False
            )

        # Apply adjustment
        new_available = inventory.quantity_available + adjustment

        if adjustment_type == "receipt":
            inventory.quantity_on_order = max(
                inventory.quantity_on_order - adjustment, 0
            )
            inventory.last_restocked = datetime.now(timezone.utc)

        inventory.quantity_available = max(new_available, 0)

        # Update status
        if inventory.quantity_available <= 0:
            inventory.status = "out_of_stock"
        elif inventory.quantity_available <= inventory.safety_stock:
            inventory.status = "low_stock"
        else:
            inventory.status = "in_stock"

        # Store adjustment history
        attributes = inventory.product.attributes or {} if inventory.product else {}
        adjustments = attributes.get("inventory_adjustments", [])
        adjustments.append(
            {
                "date": datetime.now(timezone.utc).isoformat(),
                "adjustment": adjustment,
                "type": adjustment_type,
                "notes": notes,
                "previous_quantity": inventory.quantity_available - adjustment,
                "new_quantity": inventory.quantity_available,
            }
        )

        attributes["inventory_adjustments"] = adjustments[
            -50:
        ]  # Keep last 50 adjustments

        if inventory.product:
            await self.product_crud.update(
                db,
                db_obj=inventory.product,
                obj_in={"attributes": attributes},
                commit=False,
            )

        await db.commit()
        await db.refresh(inventory)

        logger.info(
            f"Adjusted inventory for {product_id} in {warehouse_id}: {adjustment} ({adjustment_type})"
        )
        return inventory

    async def get_low_stock_items(
        self, db: AsyncSession, threshold: Optional[int] = None
    ) -> List[Dict[str, Any]]:
        """Get items that are low on stock."""
        query = (
            select(Inventory, Product.name, Product.sku, Product.base_price)
            .join(Product)
            .where(
                or_(Inventory.status == "low_stock", Inventory.status == "out_of_stock")
            )
        )

        if threshold:
            query = query.where(Inventory.quantity_available <= threshold)

        result = await db.execute(query)
        rows = result.all()

        return [
            {
                "product_id": str(row.Inventory.product_id),
                "product_name": row.name,
                "sku": row.sku,
                "warehouse_id": row.Inventory.warehouse_id,
                "available_quantity": row.Inventory.quantity_available,
                "reserved_quantity": row.Inventory.quantity_reserved,
                "safety_stock": row.Inventory.safety_stock,
                "status": row.Inventory.status,
                "price": float(row.base_price),
            }
            for row in rows
        ]

    async def get_inventory_turnover(
        self, db: AsyncSession, product_id: Optional[UUID] = None, days: int = 30
    ) -> Dict[str, Any]:
        """Calculate inventory turnover rate."""
        end_date = datetime.now(timezone.utc)
        start_date = end_date - timedelta(days=days)

        # Get sales in period
        sales_query = (
            select(
                func.sum(OrderItem.quantity).label("total_sold"),
                func.sum(OrderItem.line_total).label("total_revenue"),
            )
            .join(Order)
            .where(
                and_(
                    Order.order_date >= start_date,
                    Order.order_date <= end_date,
                    Order.status.not_in([OrderStatus.CANCELLED, OrderStatus.REFUNDED]),
                )
            )
        )

        if product_id:
            sales_query = sales_query.where(OrderItem.product_id == product_id)

        sales_result = await db.execute(sales_query)
        sales_stats = sales_result.first()

        # Get average inventory
        inventory_query = (
            select(
                func.avg(
                    Inventory.quantity_available + Inventory.quantity_reserved
                ).label("avg_inventory")
            ).where(Inventory.product_id == product_id)
            if product_id
            else select(
                func.avg(
                    Inventory.quantity_available + Inventory.quantity_reserved
                ).label("avg_inventory")
            )
        )

        inventory_result = await db.execute(inventory_query)
        inventory_stats = inventory_result.first()

        total_sold = sales_stats.total_sold or 0
        avg_inventory = inventory_stats.avg_inventory or 1  # Avoid division by zero

        turnover_rate = total_sold / avg_inventory if avg_inventory > 0 else 0

        return {
            "period_days": days,
            "total_sold": total_sold,
            "average_inventory": round(avg_inventory, 2),
            "turnover_rate": round(turnover_rate, 2),
            "total_revenue": float(sales_stats.total_revenue or 0),
        }

    async def get_reorder_suggestions(
        self, db: AsyncSession, warehouse_id: Optional[str] = None
    ) -> List[Dict[str, Any]]:
        """Get suggestions for reordering inventory."""
        query = (
            select(
                Inventory,
                Product.name,
                Product.sku,
                Product.lead_time_days,
                Product.supplier_name,
            )
            .join(Product)
            .where(
                and_(
                    Inventory.quantity_available <= Inventory.reorder_point,
                    Inventory.status.in_(["low_stock", "out_of_stock"]),
                )
            )
        )

        if warehouse_id:
            query = query.where(Inventory.warehouse_id == warehouse_id)

        result = await db.execute(query)
        rows = result.all()

        suggestions = []

        for row in rows:
            inv = row.Inventory
            product = row

            days_of_supply = (
                inv.quantity_available / inv.average_monthly_sales * 30
                if inv.average_monthly_sales > 0
                else 0
            )

            suggestions.append(
                {
                    "product_id": str(inv.product_id),
                    "product_name": product.name,
                    "sku": product.sku,
                    "warehouse_id": inv.warehouse_id,
                    "current_stock": inv.quantity_available,
                    "safety_stock": inv.safety_stock,
                    "reorder_point": inv.reorder_point,
                    "reorder_quantity": inv.reorder_quantity or inv.safety_stock * 3,
                    "days_of_supply": round(days_of_supply, 1),
                    "lead_time_days": product.lead_time_days,
                    "supplier": product.supplier_name,
                    "urgency": (
                        "critical"
                        if inv.quantity_available == 0
                        else (
                            "high"
                            if days_of_supply < product.lead_time_days
                            else "medium"
                        )
                    ),
                }
            )

        # Sort by urgency
        urgency_order = {"critical": 0, "high": 1, "medium": 2}
        suggestions.sort(key=lambda x: urgency_order.get(x["urgency"], 3))

        return suggestions

    async def get_inventory_levels(
        self, db: AsyncSession, product_ids: List[UUID]
    ) -> Dict[UUID, Dict[str, int]]:
        """Get inventory levels for multiple products."""
        query = select(Inventory).where(Inventory.product_id.in_(product_ids))

        result = await db.execute(query)
        inventory_records = result.scalars().all()

        inventory_levels = {}

        for inv in inventory_records:
            inventory_levels.setdefault(
                inv.product_id,
                {
                    "available": 0,
                    "reserved": 0,
                    "on_order": 0,
                },
            )
            inventory_levels[inv.product_id]["available"] += inv.quantity_available
            inventory_levels[inv.product_id]["reserved"] += inv.quantity_reserved
            inventory_levels[inv.product_id]["on_order"] += inv.quantity_on_order

        return inventory_levels

    async def get_sales_history(
        self, db: AsyncSession, product_id: UUID, days: int = 30
    ) -> List[Dict[str, Any]]:
        """Get sales history for a product over a number of days."""
        end_date = datetime.now(timezone.utc)
        start_date = end_date - timedelta(days=days)

        query = (
            select(
                func.date_trunc("day", Order.order_date).label("sale_date"),
                func.sum(OrderItem.quantity).label("total_quantity"),
                func.sum(OrderItem.line_total).label("total_revenue"),
            )
            .join(Order, Order.id == OrderItem.order_id)
            .where(
                and_(
                    OrderItem.product_id == product_id,
                    Order.order_date >= start_date,
                    Order.order_date <= end_date,
                    Order.status.not_in([OrderStatus.CANCELLED, OrderStatus.REFUNDED]),
                )
            )
            .group_by(func.date_trunc("day", Order.order_date))
            .order_by(func.date_trunc("day", Order.order_date).desc())
        )

        result = await db.execute(query)
        rows = result.all()

        sales_history = [
            {
                "date": row.sale_date.date().isoformat(),
                "total_quantity": row.total_quantity,
                "total_revenue": float(row.total_revenue),
            }
            for row in rows
        ]

        return sales_history

    async def reserve_stock(
        self,
        db: AsyncSession,
        product_id: UUID,
        quantity: int,
        warehouse_id: Optional[str] = None,
    ) -> bool:
        """Reserve stock for a product."""
        inventory_list = await self.get_inventory_for_product(
            db, product_id, warehouse_id
        )

        if not inventory_list:
            return False

        remaining_quantity = quantity

        for inv in inventory_list:
            if remaining_quantity <= 0:
                break

            to_reserve = min(inv.quantity_available, remaining_quantity)

            inv.quantity_available -= to_reserve
            inv.quantity_reserved += to_reserve

            remaining_quantity -= to_reserve

        if remaining_quantity > 0:
            await db.rollback()
            return False

        await db.commit()
        return True

    async def update_inventory_level(
        self,
        db: AsyncSession,
        product_id: UUID,
        warehouse_id: str,
        new_level: int,
    ) -> Optional[Inventory]:
        """Set inventory level to a specific value."""
        inventory = await self.inventory_crud.get_by(
            db, product_id=product_id, warehouse_id=warehouse_id
        )

        if not inventory:
            return None

        inventory.quantity_available = new_level

        # Update status
        if inventory.quantity_available <= 0:
            inventory.status = "out_of_stock"
        elif inventory.quantity_available <= inventory.safety_stock:
            inventory.status = "low_stock"
        else:
            inventory.status = "in_stock"

        await db.commit()
        await db.refresh(inventory)

        logger.info(
            f"Set inventory level for {product_id} in {warehouse_id} to {new_level}"
        )
        return inventory

    async def get_next_receipt(
        self, db: AsyncSession, product_id: UUID
    ) -> Optional[Dict[str, Any]]:
        """Get the next expected receipt for a product."""
        query = (
            select(Inventory)
            .where(
                and_(
                    Inventory.product_id == product_id,
                    Inventory.next_expected_receipt != None,
                )
            )
            .order_by(Inventory.next_expected_receipt.asc())
        )

        result = await db.execute(query)
        inventory_record = result.scalars().first()

        if not inventory_record:
            return None

        return {
            "warehouse_id": inventory_record.warehouse_id,
            "next_expected_receipt": inventory_record.next_expected_receipt.isoformat(),
            "days_until": (
                inventory_record.next_expected_receipt - datetime.now(timezone.utc)
            ).days,
        }

    async def get_inventory_with_receipt_dates(
        self, db: AsyncSession, days_ahead: int = 7
    ) -> List[Dict[str, Any]]:
        """Get inventory items with expected receipt dates within the next specified days."""
        cutoff_date = datetime.now(timezone.utc) + timedelta(days=days_ahead)

        query = (
            select(Inventory, Product.name, Product.sku)
            .join(Product)
            .where(
                and_(
                    Inventory.next_expected_receipt != None,
                    Inventory.next_expected_receipt <= cutoff_date,
                )
            )
            .order_by(Inventory.next_expected_receipt.asc())
        )

        result = await db.execute(query)
        rows = result.all()

        return [
            {
                "product_id": str(row.Inventory.product_id),
                "product_name": row.name,
                "sku": row.sku,
                "warehouse_id": row.Inventory.warehouse_id,
                "next_expected_receipt": row.Inventory.next_expected_receipt.isoformat(),
                "days_until": (
                    row.Inventory.next_expected_receipt - datetime.now(timezone.utc)
                ).days,
            }
            for row in rows
        ]

    async def log_transaction(
        self,
        db: AsyncSession,
        product_id: UUID,
        quantity: int,
        transaction_type: str,  # 'sale', 'return', 'adjustment'
        notes: Optional[str] = None,
    ) -> bool:
        """Log inventory transaction in product attributes."""
        product = await self.product_crud.get(db, product_id)
        if not product:
            return False

        attributes = product.attributes or {}
        transactions = attributes.get("inventory_transactions", [])
        transactions.append(
            {
                "date": datetime.now(timezone.utc).isoformat(),
                "quantity": quantity,
                "type": transaction_type,
                "notes": notes,
            }
        )

        attributes["inventory_transactions"] = transactions[-100:]  # Keep last 100

        await self.product_crud.update(
            db, db_obj=product, obj_in={"attributes": attributes}, commit=True
        )

        logger.info(
            f"Logged transaction for product {product_id}: {transaction_type} of {quantity}"
        )
        return True
