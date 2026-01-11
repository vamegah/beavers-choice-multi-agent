# src/database/repositories/customer_repository.py
"""
Repository for customer operations and analytics.
"""

from datetime import datetime, timedelta, timezone
from decimal import Decimal
from typing import Any, Dict, List, Optional, Tuple
from uuid import UUID

from sqlalchemy import and_, case, func, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import joinedload

from src.config.logging import get_logger
from src.database.core.models import (
    Conversation,
    Customer,
    Order,
    OrderStatus,
    Quote,
    QuoteStatus,
)
from src.database.crud.base_crud import CRUDBase as BaseCRUD

logger = get_logger(__name__)


class CustomerRepository(BaseCRUD[Customer]):
    """Repository for customer operations."""

    def __init__(self):
        super().__init__(Customer)

    async def get_by_email(self, db: AsyncSession, email: str) -> Optional[Customer]:
        """Get customer by email."""
        return await self.get_by(db, email=email)

    async def get_by_external_id(
        self, db: AsyncSession, external_id: str
    ) -> Optional[Customer]:
        """Get customer by external ID."""
        return await self.get_by(db, external_id=external_id)

    async def get_customer(
        self, db: AsyncSession, customer_id: UUID
    ) -> Optional[Customer]:
        """Get customer by ID with related data."""
        query = (
            select(Customer)
            .options(
                joinedload(Customer.orders),
                joinedload(Customer.conversations),
                joinedload(Customer.quotes),
            )
            .where(Customer.id == customer_id)
        )
        result = await db.execute(query)
        return result.scalars().first()

    async def update_outstanding_balance(
        self, db: AsyncSession, customer_id: UUID, amount: Decimal
    ) -> Optional[Customer]:
        """Update customer's outstanding balance."""
        customer = await self.get(db, customer_id)
        if not customer:
            return None

        new_balance = (customer.outstanding_balance or Decimal(0)) + amount

        return await self.update(
            db, db_obj=customer, obj_in={"outstanding_balance": new_balance}
        )

    async def validate_credit_card(
        self, db: AsyncSession, customer_id: UUID, card_number: str
    ) -> bool:
        """Validate customer's credit card number."""
        customer = await self.get(db, customer_id)
        if not customer or not customer.credit_card_info:
            return False

        stored_card_number = customer.credit_card_info.get("card_number")
        return stored_card_number == card_number

    async def get_customers_with_credit(
        self, db: AsyncSession, min_credit_limit: Decimal
    ) -> List[Customer]:
        """Get customers with credit limit above a threshold."""
        query = select(Customer).where(Customer.credit_limit >= min_credit_limit)
        result = await db.execute(query)
        return result.scalars().all()

    async def update_customer_status(
        self, db: AsyncSession, customer_id: UUID, new_status: str
    ) -> Optional[Customer]:
        """Update customer status."""
        customer = await self.get(db, customer_id)
        if not customer:
            return None

        return await self.update(db, db_obj=customer, obj_in={"status": new_status})

    async def search_customers(
        self,
        db: AsyncSession,
        query: Optional[str] = None,
        company: Optional[str] = None,
        industry: Optional[str] = None,
        tier: Optional[str] = None,
        status: Optional[str] = None,
        limit: int = 50,
    ) -> List[Customer]:
        """Search customers with filters."""
        filters = {}

        if company:
            filters["company_name"] = {"ilike": f"%{company}%"}
        if industry:
            filters["industry"] = industry
        if tier:
            filters["customer_tier"] = tier
        if status:
            filters["status"] = status

        customers = await self.get_multi(db, filters=filters, limit=limit)

        # Apply text search if query provided
        if query:
            query_lower = query.lower()
            customers = [
                c
                for c in customers
                if query_lower in c.email.lower()
                or query_lower in c.first_name.lower()
                or query_lower in c.last_name.lower()
                or (c.company_name and query_lower in c.company_name.lower())
            ]

        return customers

    async def create_customer(
        self, db: AsyncSession, email: str, first_name: str, last_name: str, **kwargs
    ) -> Customer:
        """Create a new customer with validation."""
        # Check if customer already exists
        existing = await self.get_by_email(db, email)
        if existing:
            raise ValueError(f"Customer with email {email} already exists")

        customer_data = {
            "email": email,
            "first_name": first_name,
            "last_name": last_name,
            **kwargs,
        }

        return await self.create(db, customer_data)

    async def update_customer_tier(
        self,
        db: AsyncSession,
        customer_id: UUID,
        new_tier: str,
        reason: Optional[str] = None,
    ) -> Optional[Customer]:
        """Update customer tier."""
        customer = await self.get(db, customer_id)
        if not customer:
            return None

        # Store tier change history
        preferences = customer.preferences or {}
        tier_history = preferences.get("tier_history", [])
        tier_history.append(
            {
                "old_tier": customer.customer_tier,
                "new_tier": new_tier,
                "changed_at": datetime.now(timezone.utc).isoformat(),
                "reason": reason,
            }
        )

        # Keep last 10 changes
        preferences["tier_history"] = tier_history[-10:]

        return await self.update(
            db,
            db_obj=customer,
            obj_in={"customer_tier": new_tier, "preferences": preferences},
        )

    async def get_customer_activity(
        self, db: AsyncSession, customer_id: UUID, days: int = 30
    ) -> Dict[str, Any]:
        """Get customer activity summary."""
        customer = await self.get(db, customer_id)
        if not customer:
            raise ValueError(f"Customer not found: {customer_id}")

        cutoff_date = datetime.now(timezone.utc) - timedelta(days=days)

        # Get recent orders
        order_query = (
            select(Order)
            .where(
                and_(
                    Order.customer_id == customer_id,
                    Order.order_date >= cutoff_date,
                    Order.status.not_in([OrderStatus.CANCELLED, OrderStatus.REFUNDED]),
                )
            )
            .order_by(Order.order_date.desc())
        )

        order_result = await db.execute(order_query)
        recent_orders = order_result.scalars().all()

        # Get recent conversations
        conv_query = (
            select(Conversation)
            .where(
                and_(
                    Conversation.customer_id == customer_id,
                    Conversation.created_at >= cutoff_date,
                )
            )
            .order_by(Conversation.created_at.desc())
        )

        conv_result = await db.execute(conv_query)
        recent_conversations = conv_result.scalars().all()

        # Get recent quotes
        quote_query = (
            select(Quote)
            .where(
                and_(Quote.customer_id == customer_id, Quote.created_at >= cutoff_date)
            )
            .order_by(Quote.created_at.desc())
        )

        quote_result = await db.execute(quote_query)
        recent_quotes = quote_result.scalars().all()

        # Calculate activity metrics
        order_count = len(recent_orders)
        conversation_count = len(recent_conversations)
        quote_count = len(recent_quotes)

        total_spent = sum(order.total_amount for order in recent_orders)
        avg_order_value = total_spent / order_count if order_count > 0 else 0

        # Calculate days since last activity
        last_activity_date = max(
            customer.last_order_date or datetime.min,
            max((c.updated_at for c in recent_conversations), default=datetime.min),
            max((q.updated_at for q in recent_quotes), default=datetime.min),
        )

        days_since_last_activity = (
            datetime.now(timezone.utc) - last_activity_date
        ).days

        return {
            "customer": {
                "id": str(customer.id),
                "name": customer.full_name,
                "email": customer.email,
                "tier": customer.customer_tier,
                "status": customer.status,
            },
            "activity_period": f"last_{days}_days",
            "metrics": {
                "order_count": order_count,
                "conversation_count": conversation_count,
                "quote_count": quote_count,
                "total_spent": float(total_spent),
                "average_order_value": float(avg_order_value),
                "days_since_last_activity": days_since_last_activity,
            },
            "recent_orders": [
                {
                    "order_number": order.order_number,
                    "date": order.order_date.isoformat(),
                    "status": order.status.value,
                    "total": float(order.total_amount),
                }
                for order in recent_orders[:5]  # Last 5 orders
            ],
            "recent_conversations": [
                {
                    "session_id": conv.session_id,
                    "topic": conv.topic,
                    "status": conv.status,
                    "created_at": conv.created_at.isoformat(),
                }
                for conv in recent_conversations[:5]  # Last 5 conversations
            ],
        }

    async def calculate_customer_lifetime_value(
        self, db: AsyncSession, customer_id: UUID
    ) -> Dict[str, Any]:
        """Calculate customer lifetime value (CLV)."""
        customer = await self.get(db, customer_id)
        if not customer:
            raise ValueError(f"Customer not found: {customer_id}")

        # Get all orders (excluding cancelled/refunded)
        order_query = (
            select(Order)
            .where(
                and_(
                    Order.customer_id == customer_id,
                    Order.status.not_in([OrderStatus.CANCELLED, OrderStatus.REFUNDED]),
                )
            )
            .order_by(Order.order_date)
        )

        order_result = await db.execute(order_query)
        all_orders = order_result.scalars().all()

        if not all_orders:
            return {
                "customer_id": str(customer_id),
                "clv": 0,
                "order_count": 0,
                "first_order_date": None,
                "last_order_date": None,
                "customer_age_days": 0,
            }

        # Calculate metrics
        total_revenue = sum(order.total_amount for order in all_orders)
        order_count = len(all_orders)
        first_order_date = all_orders[0].order_date
        last_order_date = all_orders[-1].order_date

        customer_age_days = (datetime.now(timezone.utc) - first_order_date).days

        # Calculate average order frequency (orders per month)
        if customer_age_days > 0:
            months_active = customer_age_days / 30.44  # Average days in month
            order_frequency = order_count / months_active
        else:
            order_frequency = 0

        # Calculate average order value
        average_order_value = total_revenue / order_count if order_count > 0 else 0

        # Simple CLV calculation: Average Order Value × Purchase Frequency × Customer Lifespan
        # Using 3 years as expected lifespan for B2B paper company
        expected_lifespan_years = 3
        clv = average_order_value * order_frequency * 12 * expected_lifespan_years

        return {
            "customer_id": str(customer_id),
            "customer_name": customer.full_name,
            "customer_tier": customer.customer_tier,
            "clv": float(clv),
            "total_revenue": float(total_revenue),
            "order_count": order_count,
            "average_order_value": float(average_order_value),
            "order_frequency_per_month": round(order_frequency, 2),
            "first_order_date": first_order_date.isoformat(),
            "last_order_date": last_order_date.isoformat(),
            "customer_age_days": customer_age_days,
            "expected_lifespan_years": expected_lifespan_years,
        }

    async def get_customer_segments(
        self, db: AsyncSession
    ) -> Dict[str, List[Dict[str, Any]]]:
        """Segment customers based on RFM (Recency, Frequency, Monetary) analysis."""
        # Calculate RFM scores for all active customers
        rfm_query = (
            select(
                Customer.id,
                Customer.first_name,
                Customer.last_name,
                Customer.company_name,
                Customer.customer_tier,
                Customer.email,
                func.max(Order.order_date).label("last_order_date"),
                func.count(Order.id).label("order_count"),
                func.sum(Order.total_amount).label("total_spent"),
            )
            .outerjoin(
                Order,
                and_(
                    Order.customer_id == Customer.id,
                    Order.status.not_in([OrderStatus.CANCELLED, OrderStatus.REFUNDED]),
                ),
            )
            .where(Customer.status == "active")
            .group_by(
                Customer.id,
                Customer.first_name,
                Customer.last_name,
                Customer.company_name,
                Customer.customer_tier,
                Customer.email,
            )
        )

        result = await db.execute(rfm_query)
        customers = result.all()

        segments = {
            "champions": [],  # High recency, high frequency, high monetary
            "loyal_customers": [],  # High recency, high frequency, medium monetary
            "potential_loyalists": [],  # High recency, medium frequency, any monetary
            "recent_customers": [],  # High recency, low frequency, low monetary
            "at_risk": [],  # Medium recency, low frequency, medium monetary
            "cant_lose": [],  # Low recency, high frequency, high monetary
            "hibernating": [],  # Low recency, low frequency, low monetary
            "new_customers": [],  # High recency, any frequency, any monetary, first-time buyers
        }

        for customer in customers:
            customer_data = {
                "customer_id": str(customer.id),
                "name": f"{customer.first_name} {customer.last_name}",
                "company": customer.company_name,
                "tier": customer.customer_tier,
                "email": customer.email,
                "last_order_date": (
                    customer.last_order_date.isoformat()
                    if customer.last_order_date
                    else None
                ),
                "order_count": customer.order_count or 0,
                "total_spent": float(customer.total_spent or 0),
            }

            # Calculate days since last order
            if customer.last_order_date:
                days_since_last_order = (
                    datetime.now(timezone.utc) - customer.last_order_date
                ).days
            else:
                days_since_last_order = 999  # Never ordered

            # Determine segment
            if customer.order_count == 0:
                segments["new_customers"].append(customer_data)
            elif days_since_last_order <= 30:
                if customer.order_count >= 10 and customer.total_spent >= 10000:
                    segments["champions"].append(customer_data)
                elif customer.order_count >= 5:
                    segments["loyal_customers"].append(customer_data)
                elif customer.order_count >= 2:
                    segments["potential_loyalists"].append(customer_data)
                else:
                    segments["recent_customers"].append(customer_data)
            elif days_since_last_order <= 90:
                if customer.order_count >= 5 and customer.total_spent >= 5000:
                    segments["at_risk"].append(customer_data)
            elif days_since_last_order <= 180:
                if customer.order_count >= 10 and customer.total_spent >= 10000:
                    segments["cant_lose"].append(customer_data)
            else:
                segments["hibernating"].append(customer_data)

        # Add segment statistics
        for segment_name, segment_customers in segments.items():
            if segment_customers:
                segment_stats = {
                    "customer_count": len(segment_customers),
                    "total_revenue": sum(c["total_spent"] for c in segment_customers),
                    "average_orders": sum(c["order_count"] for c in segment_customers)
                    / len(segment_customers),
                    "average_revenue": sum(c["total_spent"] for c in segment_customers)
                    / len(segment_customers),
                }
                segments[f"{segment_name}_stats"] = segment_stats

        return segments

    async def get_vip_candidates(
        self,
        db: AsyncSession,
        min_orders: int = 10,
        min_revenue: float = 10000,
        days_lookback: int = 365,
    ) -> List[Dict[str, Any]]:
        """Identify customers who qualify for VIP status."""
        cutoff_date = datetime.now(timezone.utc) - timedelta(days=days_lookback)

        query = (
            select(
                Customer.id,
                Customer.first_name,
                Customer.last_name,
                Customer.company_name,
                Customer.customer_tier,
                Customer.email,
                func.count(Order.id).label("order_count"),
                func.sum(Order.total_amount).label("total_spent"),
                func.max(Order.order_date).label("last_order_date"),
            )
            .join(
                Order,
                and_(
                    Order.customer_id == Customer.id,
                    Order.order_date >= cutoff_date,
                    Order.status.not_in([OrderStatus.CANCELLED, OrderStatus.REFUNDED]),
                ),
            )
            .where(
                Customer.status == "active",
                Customer.is_vip == False,  # Only non-VIP customers
            )
            .group_by(
                Customer.id,
                Customer.first_name,
                Customer.last_name,
                Customer.company_name,
                Customer.customer_tier,
                Customer.email,
            )
            .having(
                and_(
                    func.count(Order.id) >= min_orders,
                    func.sum(Order.total_amount) >= min_revenue,
                )
            )
            .order_by(func.sum(Order.total_amount).desc())
        )

        result = await db.execute(query)
        candidates = result.all()

        return [
            {
                "customer_id": str(row.id),
                "name": f"{row.first_name} {row.last_name}",
                "company": row.company_name,
                "current_tier": row.customer_tier,
                "email": row.email,
                "order_count": row.order_count,
                "total_spent": float(row.total_spent),
                "last_order_date": (
                    row.last_order_date.isoformat() if row.last_order_date else None
                ),
                "qualification_reason": f"{row.order_count} orders, ${row.total_spent:,.2f} in last {days_lookback} days",
            }
            for row in candidates
        ]

    async def get_customer_communication_preferences(
        self, db: AsyncSession, customer_id: UUID
    ) -> Dict[str, Any]:
        """Get customer communication preferences."""
        customer = await self.get(db, customer_id)
        if not customer:
            raise ValueError(f"Customer not found: {customer_id}")

        # Default preferences if not set
        default_preferences = {
            "email": {
                "marketing": True,
                "order_updates": True,
                "promotions": True,
                "newsletter": True,
            },
            "sms": {"order_updates": False, "promotions": False},
            "phone": {"sales_calls": True, "support_calls": True},
            "preferred_contact_time": "9am-5pm",
            "timezone": "America/New_York",
        }

        preferences = customer.communication_preferences or default_preferences

        # Merge with defaults for any missing keys
        for category, sub_prefs in default_preferences.items():
            if category not in preferences:
                preferences[category] = sub_prefs
            else:
                for key, value in sub_prefs.items():
                    if key not in preferences[category]:
                        preferences[category][key] = value

        return {
            "customer_id": str(customer_id),
            "customer_name": customer.full_name,
            "email": customer.email,
            "phone": customer.phone,
            "preferences": preferences,
        }

    async def update_customer_credit(
        self,
        db: AsyncSession,
        customer_id: UUID,
        credit_score: Optional[int] = None,
        credit_limit: Optional[float] = None,
        notes: Optional[str] = None,
    ) -> Optional[Customer]:
        """Update customer credit information."""
        customer = await self.get(db, customer_id)
        if not customer:
            return None

        update_data = {}

        if credit_score is not None:
            update_data["credit_score"] = credit_score

        if credit_limit is not None:
            update_data["credit_limit"] = credit_limit

        # Store credit history
        if credit_score is not None or credit_limit is not None:
            preferences = customer.preferences or {}
            credit_history = preferences.get("credit_history", [])

            credit_history.append(
                {
                    "timestamp": datetime.now(timezone.utc).isoformat(),
                    "old_credit_score": customer.credit_score,
                    "new_credit_score": credit_score,
                    "old_credit_limit": (
                        float(customer.credit_limit) if customer.credit_limit else None
                    ),
                    "new_credit_limit": credit_limit,
                    "notes": notes,
                }
            )

            # Keep last 20 changes
            preferences["credit_history"] = credit_history[-20:]
            update_data["preferences"] = preferences

        return await self.update(db, db_obj=customer, obj_in=update_data)

    async def get_customer_by_company(
        self, db: AsyncSession, company_name: str
    ) -> List[Customer]:
        """Get customers by company name."""
        query = select(Customer).where(
            func.lower(Customer.company_name) == func.lower(company_name)
        )
        result = await db.execute(query)
        return result.scalars().all()

    async def get_customer_by_email(
        self, db: AsyncSession, email: str
    ) -> Optional[Customer]:
        """Get customer by email address."""
        return await self.get_by_email(db, email)

    async def get_recent_interactions(
        self, db: AsyncSession, customer_id: UUID, limit: int = 10
    ) -> Dict[str, Any]:
        """Get customer's recent interactions across orders, conversations, and quotes."""
        customer = await self.get(db, customer_id)
        if not customer:
            raise ValueError(f"Customer not found: {customer_id}")

        # Get recent orders
        order_query = (
            select(Order)
            .where(Order.customer_id == customer_id)
            .order_by(Order.order_date.desc())
            .limit(limit)
        )
        order_result = await db.execute(order_query)
        orders = order_result.scalars().all()

        # Get recent conversations
        conv_query = (
            select(Conversation)
            .where(Conversation.customer_id == customer_id)
            .order_by(Conversation.created_at.desc())
            .limit(limit)
        )
        conv_result = await db.execute(conv_query)
        conversations = conv_result.scalars().all()

        # Get recent quotes
        quote_query = (
            select(Quote)
            .where(Quote.customer_id == customer_id)
            .order_by(Quote.created_at.desc())
            .limit(limit)
        )
        quote_result = await db.execute(quote_query)
        quotes = quote_result.scalars().all()

        # Combine and sort all interactions by date
        interactions = []

        for order in orders:
            interactions.append(
                {
                    "type": "order",
                    "id": str(order.id),
                    "date": order.order_date,
                    "details": {
                        "order_number": order.order_number,
                        "status": order.status.value,
                        "total": float(order.total_amount),
                    },
                }
            )

        for conv in conversations:
            interactions.append(
                {
                    "type": "conversation",
                    "id": str(conv.id),
                    "date": conv.created_at,
                    "details": {
                        "session_id": conv.session_id,
                        "topic": conv.topic,
                        "status": conv.status,
                    },
                }
            )

        for quote in quotes:
            interactions.append(
                {
                    "type": "quote",
                    "id": str(quote.id),
                    "date": quote.created_at,
                    "details": {
                        "quote_number": quote.quote_number,
                        "status": quote.status.value,
                        "total": float(quote.total_amount),
                    },
                }
            )

        # Sort by date descending
        interactions.sort(key=lambda x: x["date"], reverse=True)

        # Take only the requested limit
        interactions = interactions[:limit]

        # Format dates as ISO strings
        for interaction in interactions:
            interaction["date"] = interaction["date"].isoformat()

        return {
            "customer_id": str(customer_id),
            "customer_name": customer.full_name,
            "interactions": interactions,
            "total_interactions": len(interactions),
        }

    async def update_customer(
        self, db: AsyncSession, customer_id: UUID, update_data: Dict[str, Any]
    ) -> Optional[Customer]:
        """Update customer with provided data."""
        customer = await self.get(db, customer_id)
        if not customer:
            return None

        return await self.update(db, db_obj=customer, obj_in=update_data)

    async def delete_customer(self, db: AsyncSession, customer_id: UUID) -> bool:
        """Delete a customer by ID."""
        customer = await self.get(db, customer_id)
        if not customer:
            return False

        await self.delete(db, id=customer_id)
        return True

    async def get_all_customers(
        self, db: AsyncSession, skip: int = 0, limit: int = 100
    ) -> List[Customer]:
        """Get all customers with pagination."""
        return await self.get_multi(db, skip=skip, limit=limit)
