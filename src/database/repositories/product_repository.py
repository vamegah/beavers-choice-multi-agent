# src/database/repositories/product_repository.py
"""
Repository for product operations and catalog management.
"""

from datetime import datetime, timedelta, timezone
from decimal import Decimal
from typing import Any, Dict, List, Optional, Tuple
from uuid import UUID

from sqlalchemy import and_, case, distinct, func, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import joinedload

from src.config.logging import get_logger
from src.database.core.models import (
    Inventory,
    KnowledgeDocument,
    Order,
    OrderItem,
    OrderStatus,
    Product,
)
from src.database.crud.base_crud import CRUDBase

logger = get_logger(__name__)


class ProductRepository(CRUDBase[Product]):
    """Repository for product operations."""

    def __init__(self):
        super().__init__(Product)
        self.inventory_crud = CRUDBase(Inventory)

    async def get_product_with_inventory(
        self, db: AsyncSession, product_id: UUID
    ) -> Optional[Dict[str, Any]]:
        """Get product with inventory information."""
        product = await self.get(db, product_id)
        if not product:
            return None

        # Get inventory for this product
        inventory_query = select(Inventory).where(Inventory.product_id == product_id)
        inventory_result = await db.execute(inventory_query)
        inventory = inventory_result.scalars().all()

        # Calculate total inventory
        total_available = sum(inv.quantity_available for inv in inventory)
        total_reserved = sum(inv.quantity_reserved for inv in inventory)
        total_on_order = sum(inv.quantity_on_order for inv in inventory)

        return {
            "product": product,
            "inventory": inventory,
            "inventory_summary": {
                "total_available": total_available,
                "total_reserved": total_reserved,
                "total_on_order": total_on_order,
                "total_quantity": total_available + total_reserved + total_on_order,
            },
        }

    async def search_products_advanced(
        self,
        db: AsyncSession,
        query: Optional[str] = None,
        category: Optional[str] = None,
        subcategory: Optional[str] = None,
        min_price: Optional[float] = None,
        max_price: Optional[float] = None,
        in_stock: bool = True,
        sort_by: str = "name",
        sort_order: str = "asc",
        limit: int = 50,
        offset: int = 0,
    ) -> Tuple[List[Product], int]:
        """Advanced product search with pagination."""
        # Base query
        base_query = select(Product)

        # Apply filters
        conditions = []

        if category:
            conditions.append(Product.category == category)

        if subcategory:
            conditions.append(Product.subcategory == subcategory)

        if min_price is not None:
            conditions.append(Product.base_price >= min_price)

        if max_price is not None:
            conditions.append(Product.base_price <= max_price)

        if in_stock:
            # Join with inventory to check stock
            base_query = base_query.join(Inventory)
            conditions.append(Inventory.quantity_available > 0)
            conditions.append(Inventory.status == "in_stock")

        if query:
            search_conditions = []
            search_terms = query.split()

            for term in search_terms:
                term_pattern = f"%{term}%"
                search_conditions.extend(
                    [
                        Product.name.ilike(term_pattern),
                        Product.description.ilike(term_pattern),
                        Product.sku.ilike(term_pattern),
                    ]
                )

            # Also search in keywords
            if hasattr(Product, "keywords"):
                # JSON array contains search
                for term in search_terms:
                    search_conditions.append(Product.keywords.contains([term]))

            conditions.append(or_(*search_conditions))

        if conditions:
            base_query = base_query.where(and_(*conditions))

        # Get total count for pagination
        count_query = select(func.count()).select_from(base_query.subquery())
        count_result = await db.execute(count_query)
        total_count = count_result.scalar()

        # Apply sorting
        sort_column = getattr(Product, sort_by, Product.name)
        if sort_order.lower() == "desc":
            sort_column = sort_column.desc()

        base_query = base_query.order_by(sort_column)

        # Apply pagination
        base_query = base_query.offset(offset).limit(limit)

        # Execute query
        result = await db.execute(base_query)
        products = result.scalars().all()

        return products, total_count

    async def get_product_categories(self, db: AsyncSession) -> List[Dict[str, Any]]:
        """Get all product categories with counts."""
        query = (
            select(
                Product.category,
                func.count(Product.id).label("product_count"),
                func.min(Product.base_price).label("min_price"),
                func.max(Product.base_price).label("max_price"),
                func.avg(Product.base_price).label("avg_price"),
            )
            .group_by(Product.category)
            .order_by(Product.category)
        )

        result = await db.execute(query)
        categories = result.all()

        return [
            {
                "category": row.category,
                "product_count": row.product_count,
                "price_range": {
                    "min": float(row.min_price or 0),
                    "max": float(row.max_price or 0),
                    "average": float(row.avg_price or 0),
                },
            }
            for row in categories
        ]

    async def get_products_by_sales(
        self, db: AsyncSession, days: int = 30, limit: int = 20
    ) -> List[Dict[str, Any]]:
        """Get products ranked by sales volume."""
        cutoff_date = datetime.now(timezone.utc) - timedelta(days=days)

        query = (
            select(
                Product.id,
                Product.name,
                Product.sku,
                Product.category,
                Product.base_price,
                func.sum(OrderItem.quantity).label("total_sold"),
                func.sum(OrderItem.line_total).label("total_revenue"),
                func.count(distinct(OrderItem.order_id)).label("order_count"),
            )
            .join(OrderItem, OrderItem.product_id == Product.id)
            .join(Order, Order.id == OrderItem.order_id)
            .where(
                and_(
                    Order.order_date >= cutoff_date,
                    Order.status.not_in(["cancelled", "refunded"]),
                )
            )
            .group_by(
                Product.id,
                Product.name,
                Product.sku,
                Product.category,
                Product.base_price,
            )
            .order_by(func.sum(OrderItem.line_total).desc())
            .limit(limit)
        )

        result = await db.execute(query)
        products = result.all()

        return [
            {
                "product_id": str(row.id),
                "name": row.name,
                "sku": row.sku,
                "category": row.category,
                "price": float(row.base_price),
                "total_sold": row.total_sold,
                "total_revenue": float(row.total_revenue or 0),
                "order_count": row.order_count,
                "popularity_score": round(
                    (row.total_sold or 0) * (row.order_count or 0) / 100, 2
                ),
            }
            for row in products
        ]

    async def update_product_specifications(
        self,
        db: AsyncSession,
        product_id: UUID,
        specifications: Dict[str, Any],
        update_reason: Optional[str] = None,
    ) -> Optional[Product]:
        """Update product specifications with versioning."""
        product = await self.get(db, product_id)
        if not product:
            return None

        # Store old specifications in version history
        attributes = product.attributes or {}
        spec_history = attributes.get("specification_history", [])

        spec_history.append(
            {
                "timestamp": datetime.now(timezone.utc).isoformat(),
                "old_specifications": product.specifications,
                "new_specifications": specifications,
                "reason": update_reason,
            }
        )

        attributes["specification_history"] = spec_history[-20:]  # Keep last 20 changes

        return await self.update(
            db,
            db_obj=product,
            obj_in={
                "specifications": specifications,
                "attributes": attributes,
                "updated_at": datetime.now(timezone.utc),
            },
        )

    async def get_product_recommendations(
        self, db: AsyncSession, product_id: UUID, limit: int = 5
    ) -> List[Product]:
        """Get product recommendations based on purchase history."""
        # Find products frequently bought together
        together_query = (
            select(
                OrderItem.product_id,
                func.count(distinct(Order.id)).label("co_purchase_count"),
            )
            .join(Order, Order.id == OrderItem.order_id)
            .where(
                and_(
                    Order.id.in_(
                        select(OrderItem.order_id).where(
                            OrderItem.product_id == product_id
                        )
                    ),
                    OrderItem.product_id != product_id,
                    Order.status.not_in(["cancelled", "refunded"]),
                )
            )
            .group_by(OrderItem.product_id)
            .order_by(func.count(distinct(Order.id)).desc())
            .limit(limit * 2)
        )

        result = await db.execute(together_query)
        co_purchased = result.all()

        product_ids = [row.product_id for row in co_purchased]

        if not product_ids:
            # Fallback: Get products from same category
            product = await self.get(db, product_id)
            if not product:
                return []

            similar_query = (
                select(Product)
                .where(
                    and_(
                        Product.category == product.category,
                        Product.id != product_id,
                        Product.status == "active",
                    )
                )
                .order_by(func.random())
                .limit(limit)
            )

            similar_result = await db.execute(similar_query)
            return similar_result.scalars().all()

        # Get the recommended products
        rec_query = (
            select(Product)
            .where(Product.id.in_(product_ids), Product.status == "active")
            .limit(limit)
        )

        rec_result = await db.execute(rec_query)
        return rec_result.scalars().all()

    async def get_product_price_history(
        self, db: AsyncSession, product_id: UUID
    ) -> List[Dict[str, Any]]:
        """Get price change history for a product."""
        product = await self.get(db, product_id)
        if not product:
            return []

        attributes = product.attributes or {}
        price_history = attributes.get("price_history", [])

        return sorted(
            price_history, key=lambda x: x.get("changed_at", ""), reverse=True
        )

    async def create_product_variant(
        self, db: AsyncSession, base_product_id: UUID, variant_data: Dict[str, Any]
    ) -> Optional[Product]:
        """Create a variant of an existing product."""
        base_product = await self.get(db, base_product_id)
        if not base_product:
            return None

        # Generate SKU for variant
        base_sku = base_product.sku
        variant_suffix = variant_data.get("variant_suffix", "VAR")
        variant_sku = f"{base_sku}-{variant_suffix}"

        # Check if variant SKU already exists
        existing = await self.get_by(db, sku=variant_sku)
        if existing:
            raise ValueError(f"Product with SKU {variant_sku} already exists")

        # Create variant product
        variant_product_data = {
            "sku": variant_sku,
            "name": f"{base_product.name} - {variant_data.get('variant_name', 'Variant')}",
            "description": base_product.description,
            "category": base_product.category,
            "subcategory": base_product.subcategory,
            "product_type": base_product.product_type,
            "brand": base_product.brand,
            "specifications": {
                **base_product.specifications,
                **variant_data.get("specifications", {}),
            },
            "attributes": {
                "is_variant": True,
                "base_product_id": str(base_product_id),
                "variant_attributes": variant_data.get("variant_attributes", {}),
            },
            "base_price": variant_data.get("price", base_product.base_price),
            "cost_price": variant_data.get("cost_price", base_product.cost_price),
            "unit_of_measure": base_product.unit_of_measure,
            "units_per_case": base_product.units_per_case,
            "weight_per_unit": variant_data.get("weight", base_product.weight_per_unit),
            "status": "active",
        }

        variant_product = await self.create(db, variant_product_data)

        logger.info(f"Created variant {variant_sku} for product {base_product.sku}")
        return variant_product

    async def get_product_documents(
        self, db: AsyncSession, product_id: UUID
    ) -> List[KnowledgeDocument]:
        """Get knowledge documents related to a product."""
        query = (
            select(KnowledgeDocument)
            .where(
                and_(
                    KnowledgeDocument.category == "product",
                    KnowledgeDocument.tags.contains([str(product_id)]),
                )
            )
            .order_by(KnowledgeDocument.created_at.desc())
        )

        result = await db.execute(query)
        return result.scalars().all()

    async def calculate_product_profitability(
        self, db: AsyncSession, product_id: UUID, days: int = 90
    ) -> Dict[str, Any]:
        """Calculate product profitability metrics."""
        cutoff_date = datetime.utcnow() - timedelta(days=days)

        # Get sales data
        sales_query = (
            select(
                func.sum(OrderItem.quantity).label("total_sold"),
                func.sum(OrderItem.line_total).label("total_revenue"),
                func.avg(OrderItem.unit_price).label("avg_sale_price"),
            )
            .join(Order, Order.id == OrderItem.order_id)
            .where(
                and_(
                    OrderItem.product_id == product_id,
                    Order.order_date >= cutoff_date,
                    Order.status.not_in(["cancelled", "refunded"]),
                )
            )
        )

        sales_result = await db.execute(sales_query)
        sales_stats = sales_result.first()

        # Get product cost
        product = await self.get(db, product_id)
        if not product:
            return {"error": "Product not found"}

        cost_price = product.cost_price or product.base_price * Decimal(
            "0.6"
        )  # Estimate if not set

        # Calculate profitability
        total_sold = sales_stats.total_sold or 0
        total_revenue = sales_stats.total_revenue or Decimal("0")
        avg_sale_price = sales_stats.avg_sale_price or product.base_price

        total_cost = cost_price * total_sold
        total_profit = total_revenue - total_cost
        profit_margin = (total_profit / total_revenue * 100) if total_revenue > 0 else 0

        # Get inventory holding cost (simplified)
        inventory_query = select(
            func.avg(Inventory.quantity_available + Inventory.quantity_reserved).label(
                "avg_inventory"
            )
        ).where(Inventory.product_id == product_id)

        inventory_result = await db.execute(inventory_query)
        avg_inventory = inventory_result.scalar() or 0

        # Assume 25% annual holding cost
        holding_cost_per_unit_per_day = cost_price * Decimal("0.25") / Decimal("365")
        total_holding_cost = (
            holding_cost_per_unit_per_day
            * Decimal(str(avg_inventory))
            * Decimal(str(days))
        )

        # Calculate ROI
        investment = total_cost + total_holding_cost
        roi = (total_profit / investment * 100) if investment > 0 else 0

        return {
            "period_days": days,
            "product_id": str(product_id),
            "product_name": product.name,
            "sku": product.sku,
            "metrics": {
                "total_sold": total_sold,
                "total_revenue": float(total_revenue),
                "average_sale_price": float(avg_sale_price),
                "cost_price": float(cost_price),
                "total_cost": float(total_cost),
                "total_profit": float(total_profit),
                "profit_margin": round(float(profit_margin), 2),
                "average_inventory": round(avg_inventory, 2),
                "inventory_turnover": (
                    round(total_sold / avg_inventory, 2) if avg_inventory > 0 else 0
                ),
                "holding_cost": float(total_holding_cost),
                "roi_percentage": round(float(roi), 2),
            },
        }

    async def get_slow_moving_products(
        self, db: AsyncSession, days_threshold: int = 90, max_sales: int = 10
    ) -> List[Dict[str, Any]]:
        """Identify slow-moving products."""
        cutoff_date = datetime.now(timezone.utc) - timedelta(days=days_threshold)

        query = (
            select(
                Product.id,
                Product.name,
                Product.sku,
                Product.category,
                Product.base_price,
                Inventory.quantity_available,
                Inventory.quantity_reserved,
                Inventory.last_restocked,
                func.coalesce(
                    select(func.sum(OrderItem.quantity))
                    .where(
                        and_(
                            OrderItem.product_id == Product.id,
                            OrderItem.order_id.in_(
                                select(Order.id).where(Order.order_date >= cutoff_date)
                            ),
                        )
                    )
                    .scalar_subquery(),
                    0,
                ).label("recent_sales"),
            )
            .join(Inventory, Inventory.product_id == Product.id)
            .where(and_(Product.status == "active", Inventory.quantity_available > 0))
            .having(
                func.coalesce(
                    select(func.sum(OrderItem.quantity))
                    .where(
                        and_(
                            OrderItem.product_id == Product.id,
                            OrderItem.order_id.in_(
                                select(Order.id).where(Order.order_date >= cutoff_date)
                            ),
                        )
                    )
                    .scalar_subquery(),
                    0,
                )
                <= max_sales
            )
            .order_by(
                func.coalesce(
                    select(func.sum(OrderItem.quantity))
                    .where(
                        and_(
                            OrderItem.product_id == Product.id,
                            OrderItem.order_id.in_(
                                select(Order.id).where(Order.order_date >= cutoff_date)
                            ),
                        )
                    )
                    .scalar_subquery(),
                    0,
                )
            )
        )

        result = await db.execute(query)
        slow_products = result.all()

        return [
            {
                "product_id": str(row.id),
                "name": row.name,
                "sku": row.sku,
                "category": row.category,
                "price": float(row.base_price),
                "current_stock": row.quantity_available,
                "reserved_stock": row.quantity_reserved,
                "last_restocked": (
                    row.last_restocked.isoformat() if row.last_restocked else None
                ),
                "recent_sales": row.recent_sales,
                "days_since_last_sale": (
                    days_threshold if row.recent_sales == 0 else None
                ),
                "action_recommended": (
                    "clearance" if row.recent_sales == 0 else "promotion"
                ),
            }
            for row in slow_products
        ]

    async def get_product(
        self, db: AsyncSession, product_id: UUID
    ) -> Optional[Product]:
        """Get product by ID."""
        return await self.get(db, product_id)

    async def get_active_products(
        self, db: AsyncSession, since_days: int = 30
    ) -> List[Product]:
        """Get products that have had sales in the last 'since_days' days."""
        end_date = datetime.utcnow()
        start_date = end_date - timedelta(days=since_days)

        subquery = (
            select(OrderItem.product_id)
            .join(Order, Order.id == OrderItem.order_id)
            .where(
                and_(
                    Order.order_date >= start_date,
                    Order.order_date <= end_date,
                    Order.status.not_in([OrderStatus.CANCELLED, OrderStatus.REFUNDED]),
                )
            )
            .distinct()
            .subquery()
        )

        query = select(Product).where(Product.id.in_(select(subquery.c.product_id)))

        result = await db.execute(query)
        products = result.scalars().all()

        return products

    async def get_product_by_code(
        self, db: AsyncSession, code: str
    ) -> Optional[Product]:
        """Get product by SKU or other product code."""
        return await self.get_by(db, sku=code)

    async def get_products_by_category(
        self, db: AsyncSession, category: str, limit: int = 100
    ) -> List[Product]:
        """Get all products in a specific category."""
        query = (
            select(Product)
            .where(and_(Product.category == category, Product.status == "active"))
            .order_by(Product.name)
            .limit(limit)
        )

        result = await db.execute(query)
        return result.scalars().all()

    async def get_featured_products(
        self, db: AsyncSession, limit: int = 10
    ) -> List[Product]:
        """Get featured products based on sales and ratings."""
        cutoff_date = datetime.now(timezone.utc) - timedelta(days=30)

        query = (
            select(
                Product,
                func.coalesce(func.sum(OrderItem.quantity), 0).label("sales_count"),
            )
            .outerjoin(OrderItem, OrderItem.product_id == Product.id)
            .outerjoin(
                Order,
                and_(
                    Order.id == OrderItem.order_id,
                    Order.order_date >= cutoff_date,
                    Order.status.not_in(["cancelled", "refunded"]),
                ),
            )
            .where(Product.status == "active")
            .group_by(Product.id)
            .order_by(func.coalesce(func.sum(OrderItem.quantity), 0).desc())
            .limit(limit)
        )

        result = await db.execute(query)
        products = [row[0] for row in result.all()]

        return products
