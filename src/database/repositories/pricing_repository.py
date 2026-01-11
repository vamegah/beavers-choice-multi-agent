# src/database/repositories/pricing_repository.py
"""
Pricing Repository for handling product pricing, discounts, and quotes.
"""
import uuid
from datetime import date, datetime, timezone
from decimal import Decimal
from typing import Any, Dict, List, Optional, Tuple

from sqlalchemy import and_, delete, func, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import joinedload, selectinload

from src.config.logging import get_logger
from src.core.exceptions import DatabaseError, PricingError
from src.database.core.models import (
    Competitor,
    CompetitorPricing,
    Customer,
    CustomerTier,
    Discount,
    PricingRule,
    Product,
    Quote,
    QuoteItem,
)
from src.database.crud.base_crud import BaseRepository
from datetime import datetime
from decimal import Decimal
from typing import Optional
from sqlalchemy.orm import Mapped, mapped_column, relationship
from src.database.core.models import Base

from sqlalchemy import (
    Boolean,
    DateTime,
    ForeignKey,
    Integer,
    Numeric,
    String,
    Text,
)



logger = get_logger(__name__)


class PricingRepository(BaseRepository):
    """
    Repository for pricing-related operations including:
    - Product pricing management
    - Discount rules and calculations
    - Quote generation and management
    - Pricing history and analytics
    """

    def __init__(self, session: AsyncSession):
        super().__init__(session)

    async def get_product_price(
        self,
        product_id: str,
        quantity: int = 1,
        customer_id: Optional[str] = None,
        effective_date: Optional[date] = None,
    ) -> Dict[str, Any]:
        """
        Get current price for a product with all applicable discounts.

        Args:
            product_id: Product identifier
            quantity: Quantity for volume pricing
            customer_id: Optional customer ID for customer-specific pricing
            effective_date: Date to check pricing for (default: today)

        Returns:
            Dictionary with price details and applicable discounts
        """
        try:
            effective_date = effective_date or date.today()

            # Get product with pricing rules
            stmt = (
                select(Product)
                .options(joinedload(Product.pricing_rules))
                .where(Product.id == product_id)
            )
            result = await self.session.execute(stmt)
            product = result.scalar_one_or_none()

            if not product:
                raise PricingError(f"Product {product_id} not found")

            # Get base price
            base_price = product.base_price

            # Get applicable pricing rules
            applicable_rules = []
            for rule in product.pricing_rules:
                if await self._is_rule_applicable(
                    rule, quantity, customer_id, effective_date
                ):
                    applicable_rules.append(rule)

            # Apply rules in priority order
            final_price = base_price
            applied_discounts = []

            for rule in sorted(applicable_rules, key=lambda r: r.priority):
                price_before = final_price
                final_price = await self._apply_pricing_rule(
                    rule, final_price, quantity
                )

                if final_price != price_before:
                    applied_discounts.append(
                        {
                            "rule_id": rule.id,
                            "rule_name": rule.name,
                            "discount_amount": float(price_before - final_price),
                            "discount_percentage": rule.discount_percentage,
                        }
                    )

            # Calculate total
            total_price = final_price * quantity

            return {
                "product_id": product_id,
                "product_name": product.name,
                "base_price": float(base_price),
                "unit_price": float(final_price),
                "quantity": quantity,
                "total_price": float(total_price),
                "applied_discounts": applied_discounts,
                "currency": product.currency,
                "effective_date": effective_date.isoformat(),
            }

        except Exception as e:
            logger.error(f"Failed to get product price: {e}")
            raise DatabaseError(f"Failed to get product price: {e}")

    async def create_quote(
        self,
        customer_id: str,
        items: List[Dict[str, Any]],
        sales_agent_id: str,
        valid_until: Optional[date] = None,
        notes: Optional[str] = None,
    ) -> Dict[str, Any]:
        """
        Create a quote for a customer.

        Args:
            customer_id: Customer identifier
            items: List of quote items with product_id and quantity
            sales_agent_id: ID of sales agent creating the quote
            valid_until: Quote expiry date (default: 30 days from now)
            notes: Additional notes

        Returns:
            Quote details with calculated totals
        """
        try:
            valid_until = valid_until or date.today().replace(day=date.today().day + 30)
            quote_id = str(uuid.uuid4())

            # Calculate quote totals
            quote_items = []
            subtotal = Decimal("0")
            total_discount = Decimal("0")

            for item in items:
                product_id = item["product_id"]
                quantity = item.get("quantity", 1)

                # Get price with discounts
                price_info = await self.get_product_price(
                    product_id=product_id, quantity=quantity, customer_id=customer_id
                )

                # Create quote line item
                line_item = QuoteItem(
                    id=str(uuid.uuid4()),
                    quote_id=quote_id,
                    product_id=product_id,
                    quantity=quantity,
                    unit_price=Decimal(str(price_info["unit_price"])),
                    discount_amount=Decimal(str(price_info.get("total_discount", 0))),
                    notes=item.get("notes"),
                )

                quote_items.append(line_item)
                subtotal += Decimal(str(price_info["total_price"]))
                total_discount += Decimal(str(price_info.get("total_discount", 0)))

            # Calculate taxes (simplified)
            tax_rate = Decimal("0.1")  # 10% tax
            tax_amount = subtotal * tax_rate

            # Calculate total
            total_amount = subtotal + tax_amount

            # Create quote
            quote = Quote(
                id=quote_id,
                customer_id=customer_id,
                sales_agent_id=sales_agent_id,
                status="draft",
                subtotal=subtotal,
                tax_amount=tax_amount,
                total_amount=total_amount,
                total_discount=total_discount,
                valid_until=valid_until,
                notes=notes,
                created_at=datetime.now(timezone.utc),
                line_items=quote_items,
            )

            self.session.add(quote)
            await self.session.commit()

            # Return quote details
            return await self.get_quote_details(quote_id)

        except Exception as e:
            await self.session.rollback()
            logger.error(f"Failed to create quote: {e}")
            raise DatabaseError(f"Failed to create quote: {e}")

    async def get_quote_details(self, quote_id: str) -> Dict[str, Any]:
        """
        Get detailed quote information.

        Args:
            quote_id: Quote identifier

        Returns:
            Complete quote details with line items
        """
        try:
            stmt = (
                select(Quote)
                .options(
                    selectinload(Quote.line_items).selectinload(QuoteItem.product),
                    selectinload(Quote.customer),
                    selectinload(Quote.sales_agent),
                )
                .where(Quote.id == quote_id)
            )
            result = await self.session.execute(stmt)
            quote = result.scalar_one_or_none()

            if not quote:
                raise PricingError(f"Quote {quote_id} not found")

            # Format response
            line_items = []
            for item in quote.line_items:
                line_items.append(
                    {
                        "product_id": item.product_id,
                        "product_name": item.product.name
                        if item.product
                        else "Unknown",
                        "quantity": item.quantity,
                        "unit_price": float(item.unit_price),
                        "discount_amount": float(item.discount_amount),
                        "line_total": float(item.unit_price * item.quantity),
                        "notes": item.notes,
                    }
                )

            return {
                "quote_id": quote.id,
                "customer_id": quote.customer_id,
                "customer_name": quote.customer.name if quote.customer else "Unknown",
                "sales_agent_id": quote.sales_agent_id,
                "status": quote.status,
                "subtotal": float(quote.subtotal),
                "tax_amount": float(quote.tax_amount),
                "total_amount": float(quote.total_amount),
                "total_discount": float(quote.total_discount),
                "valid_until": quote.valid_until.isoformat()
                if quote.valid_until
                else None,
                "created_at": quote.created_at.isoformat()
                if quote.created_at
                else None,
                "updated_at": quote.updated_at.isoformat()
                if quote.updated_at
                else None,
                "notes": quote.notes,
                "line_items": line_items,
            }

        except Exception as e:
            logger.error(f"Failed to get quote details: {e}")
            raise DatabaseError(f"Failed to get quote details: {e}")

    async def update_quote_status(
        self, quote_id: str, status: str, notes: Optional[str] = None
    ) -> bool:
        """
        Update quote status (draft, sent, accepted, rejected, expired).

        Args:
            quote_id: Quote identifier
            status: New status
            notes: Status change notes

        Returns:
            True if successful
        """
        try:
            stmt = (
                update(Quote)
                .where(Quote.id == quote_id)
                .values(
                    status=status,
                    updated_at=datetime.now(timezone.utc),
                    status_notes=notes,
                )
            )
            result = await self.session.execute(stmt)
            await self.session.commit()

            return result.rowcount > 0

        except Exception as e:
            await self.session.rollback()
            logger.error(f"Failed to update quote status: {e}")
            raise DatabaseError(f"Failed to update quote status: {e}")

    async def get_customer_quotes(
        self,
        customer_id: str,
        status: Optional[str] = None,
        limit: int = 100,
        offset: int = 0,
    ) -> List[Dict[str, Any]]:
        """
        Get quotes for a customer.

        Args:
            customer_id: Customer identifier
            status: Filter by status
            limit: Maximum number of quotes
            offset: Pagination offset

        Returns:
            List of quote summaries
        """
        try:
            stmt = select(Quote).where(Quote.customer_id == customer_id)

            if status:
                stmt = stmt.where(Quote.status == status)

            stmt = stmt.order_by(Quote.created_at.desc()).limit(limit).offset(offset)

            result = await self.session.execute(stmt)
            quotes = result.scalars().all()

            return [
                {
                    "quote_id": quote.id,
                    "status": quote.status,
                    "total_amount": float(quote.total_amount),
                    "created_at": quote.created_at.isoformat()
                    if quote.created_at
                    else None,
                    "valid_until": quote.valid_until.isoformat()
                    if quote.valid_until
                    else None,
                }
                for quote in quotes
            ]

        except Exception as e:
            logger.error(f"Failed to get customer quotes: {e}")
            raise DatabaseError(f"Failed to get customer quotes: {e}")

    async def create_pricing_rule(
        self,
        name: str,
        rule_type: str,
        product_id: Optional[str] = None,
        customer_tier_id: Optional[str] = None,
        min_quantity: Optional[int] = None,
        max_quantity: Optional[int] = None,
        discount_percentage: Optional[float] = None,
        discount_amount: Optional[float] = None,
        valid_from: Optional[date] = None,
        valid_to: Optional[date] = None,
        priority: int = 1,
        is_active: bool = True,
    ) -> str:
        """
        Create a new pricing rule.

        Args:
            name: Rule name
            rule_type: Type of rule (volume, customer_tier, seasonal, etc.)
            product_id: Optional specific product
            customer_tier_id: Optional customer tier
            min_quantity: Minimum quantity for volume pricing
            max_quantity: Maximum quantity for volume pricing
            discount_percentage: Percentage discount (0-100)
            discount_amount: Fixed amount discount
            valid_from: Rule start date
            valid_to: Rule end date
            priority: Rule priority (higher = applied later)
            is_active: Whether rule is active

        Returns:
            Rule ID
        """
        try:
            rule_id = str(uuid.uuid4())

            rule = PricingRule(
                id=rule_id,
                name=name,
                rule_type=rule_type,
                product_id=product_id,
                customer_tier_id=customer_tier_id,
                min_quantity=min_quantity,
                max_quantity=max_quantity,
                discount_percentage=Decimal(str(discount_percentage))
                if discount_percentage
                else None,
                discount_amount=Decimal(str(discount_amount))
                if discount_amount
                else None,
                valid_from=valid_from,
                valid_to=valid_to,
                priority=priority,
                is_active=is_active,
                created_at=datetime.now(timezone.utc),
            )

            self.session.add(rule)
            await self.session.commit()

            logger.info(f"Created pricing rule {rule_id}: {name}")
            return rule_id

        except Exception as e:
            await self.session.rollback()
            logger.error(f"Failed to create pricing rule: {e}")
            raise DatabaseError(f"Failed to create pricing rule: {e}")

    async def get_pricing_rules(
        self,
        product_id: Optional[str] = None,
        customer_tier_id: Optional[str] = None,
        rule_type: Optional[str] = None,
        is_active: bool = True,
    ) -> List[Dict[str, Any]]:
        """
        Get pricing rules with filters.

        Args:
            product_id: Filter by product
            customer_tier_id: Filter by customer tier
            rule_type: Filter by rule type
            is_active: Filter by active status

        Returns:
            List of pricing rules
        """
        try:
            stmt = select(PricingRule)

            if product_id:
                stmt = stmt.where(PricingRule.product_id == product_id)
            if customer_tier_id:
                stmt = stmt.where(PricingRule.customer_tier_id == customer_tier_id)
            if rule_type:
                stmt = stmt.where(PricingRule.rule_type == rule_type)
            if is_active is not None:
                stmt = stmt.where(PricingRule.is_active == is_active)

            stmt = stmt.order_by(PricingRule.priority)

            result = await self.session.execute(stmt)
            rules = result.scalars().all()

            return [
                {
                    "rule_id": rule.id,
                    "name": rule.name,
                    "rule_type": rule.rule_type,
                    "product_id": rule.product_id,
                    "customer_tier_id": rule.customer_tier_id,
                    "min_quantity": rule.min_quantity,
                    "max_quantity": rule.max_quantity,
                    "discount_percentage": float(rule.discount_percentage)
                    if rule.discount_percentage
                    else None,
                    "discount_amount": float(rule.discount_amount)
                    if rule.discount_amount
                    else None,
                    "valid_from": rule.valid_from.isoformat()
                    if rule.valid_from
                    else None,
                    "valid_to": rule.valid_to.isoformat() if rule.valid_to else None,
                    "priority": rule.priority,
                    "is_active": rule.is_active,
                    "created_at": rule.created_at.isoformat()
                    if rule.created_at
                    else None,
                }
                for rule in rules
            ]

        except Exception as e:
            logger.error(f"Failed to get pricing rules: {e}")
            raise DatabaseError(f"Failed to get pricing rules: {e}")

    async def create_discount(
        self,
        code: str,
        discount_type: str,
        discount_value: float,
        valid_from: date,
        valid_to: date,
        max_uses: Optional[int] = None,
        min_purchase_amount: Optional[float] = None,
        applicable_product_ids: Optional[List[str]] = None,
        applicable_customer_tiers: Optional[List[str]] = None,
    ) -> str:
        """
        Create a discount code.

        Args:
            code: Discount code
            discount_type: Type (percentage, fixed_amount, free_shipping)
            discount_value: Discount value
            valid_from: Start date
            valid_to: End date
            max_uses: Maximum number of uses
            min_purchase_amount: Minimum purchase amount required
            applicable_product_ids: List of applicable product IDs
            applicable_customer_tiers: List of applicable customer tiers

        Returns:
            Discount ID
        """
        try:
            discount_id = str(uuid.uuid4())

            discount = Discount(
                id=discount_id,
                code=code,
                discount_type=discount_type,
                discount_value=Decimal(str(discount_value)),
                valid_from=valid_from,
                valid_to=valid_to,
                max_uses=max_uses,
                current_uses=0,
                min_purchase_amount=Decimal(str(min_purchase_amount))
                if min_purchase_amount
                else None,
                applicable_product_ids=applicable_product_ids,
                applicable_customer_tiers=applicable_customer_tiers,
                is_active=True,
                created_at=datetime.now(timezone.utc),
            )

            self.session.add(discount)
            await self.session.commit()

            logger.info(f"Created discount {discount_id}: {code}")
            return discount_id

        except Exception as e:
            await self.session.rollback()
            logger.error(f"Failed to create discount: {e}")
            raise DatabaseError(f"Failed to create discount: {e}")

    async def apply_discount(
        self,
        discount_code: str,
        purchase_amount: float,
        customer_id: Optional[str] = None,
        product_ids: Optional[List[str]] = None,
    ) -> Dict[str, Any]:
        """
        Apply a discount code and calculate discounted amount.

        Args:
            discount_code: Discount code to apply
            purchase_amount: Total purchase amount
            customer_id: Optional customer ID
            product_ids: Optional list of product IDs in purchase

        Returns:
            Discount application result
        """
        try:
            stmt = select(Discount).where(
                Discount.code == discount_code, Discount.is_active == True
            )
            result = await self.session.execute(stmt)
            discount = result.scalar_one_or_none()

            if not discount:
                raise PricingError(
                    f"Discount code {discount_code} not found or inactive"
                )

            # Check validity dates
            today = date.today()
            if discount.valid_from and today < discount.valid_from:
                raise PricingError(
                    f"Discount code not valid until {discount.valid_from}"
                )
            if discount.valid_to and today > discount.valid_to:
                raise PricingError(f"Discount code expired on {discount.valid_to}")

            # Check max uses
            if discount.max_uses and discount.current_uses >= discount.max_uses:
                raise PricingError(f"Discount code has reached maximum uses")

            # Check minimum purchase amount
            if discount.min_purchase_amount and purchase_amount < float(
                discount.min_purchase_amount
            ):
                raise PricingError(
                    f"Minimum purchase amount {float(discount.min_purchase_amount)} required"
                )

            # Check applicable products
            if discount.applicable_product_ids and product_ids:
                if not any(
                    pid in discount.applicable_product_ids for pid in product_ids
                ):
                    raise PricingError(
                        "Discount code not applicable to purchased products"
                    )

            # Check applicable customer tiers
            if discount.applicable_customer_tiers and customer_id:
                # Get customer tier
                stmt = select(Customer).where(Customer.id == customer_id)
                result = await self.session.execute(stmt)
                customer = result.scalar_one_or_none()

                if customer and customer.tier_id:
                    if customer.tier_id not in discount.applicable_customer_tiers:
                        raise PricingError(
                            "Discount code not applicable to customer tier"
                        )

            # Calculate discount
            discount_amount = Decimal("0")
            if discount.discount_type == "percentage":
                discount_amount = Decimal(str(purchase_amount)) * (
                    discount.discount_value / Decimal("100")
                )
            elif discount.discount_type == "fixed_amount":
                discount_amount = discount.discount_value
            elif discount.discount_type == "free_shipping":
                # Handle free shipping separately
                discount_amount = Decimal("0")  # Would be shipping cost

            # Cap discount at purchase amount
            if discount_amount > Decimal(str(purchase_amount)):
                discount_amount = Decimal(str(purchase_amount))

            discounted_amount = Decimal(str(purchase_amount)) - discount_amount

            # Increment uses
            discount.current_uses += 1
            if discount.max_uses and discount.current_uses >= discount.max_uses:
                discount.is_active = False

            await self.session.commit()

            return {
                "discount_code": discount_code,
                "discount_type": discount.discount_type,
                "discount_value": float(discount.discount_value),
                "discount_amount": float(discount_amount),
                "original_amount": purchase_amount,
                "discounted_amount": float(discounted_amount),
                "remaining_uses": discount.max_uses - discount.current_uses
                if discount.max_uses
                else None,
            }

        except Exception as e:
            await self.session.rollback()
            logger.error(f"Failed to apply discount: {e}")
            raise DatabaseError(f"Failed to apply discount: {e}")

    async def get_price_history(
        self, product_id: str, start_date: date, end_date: date
    ) -> List[Dict[str, Any]]:
        """
        Get price history for a product.

        Args:
            product_id: Product identifier
            start_date: Start date for history
            end_date: End date for history

        Returns:
            List of price changes
        """
        try:
            # Verify product exists
            stmt = select(Product).where(Product.id == product_id)
            result = await self.session.execute(stmt)
            product = result.scalar_one_or_none()

            if not product:
                raise PricingError(f"Product {product_id} not found")

            # Get quotes containing this product in the date range
            stmt = (
                select(QuoteItem, Quote)
                .join(Quote, QuoteItem.quote_id == Quote.id)
                .where(
                    QuoteItem.product_id == product_id,
                    Quote.created_at
                    >= datetime.combine(start_date, datetime.min.time()),
                    Quote.created_at <= datetime.combine(end_date, datetime.max.time()),
                )
                .order_by(Quote.created_at.desc())
            )

            result = await self.session.execute(stmt)
            quote_items = result.all()

            # Build price history from quote items
            price_history = []
            seen_prices = set()

            for quote_item, quote in quote_items:
                price_key = (float(quote_item.unit_price), quote.created_at.date())

                # Only add unique price points
                if price_key not in seen_prices:
                    seen_prices.add(price_key)
                    price_history.append(
                        {
                            "product_id": product_id,
                            "product_name": product.name,
                            "price": float(quote_item.unit_price),
                            "discount_amount": float(quote_item.discount_amount)
                            if quote_item.discount_amount
                            else 0.0,
                            "effective_date": quote.created_at.date().isoformat(),
                            "quote_id": quote.id,
                            "quote_status": quote.status,
                            "currency": product.currency,
                        }
                    )

            # Add current price if not already in history
            current_price_key = (float(product.base_price), date.today())
            if (
                current_price_key not in seen_prices
                and start_date <= date.today() <= end_date
            ):
                price_history.insert(
                    0,
                    {
                        "product_id": product_id,
                        "product_name": product.name,
                        "price": float(product.base_price),
                        "discount_amount": 0.0,
                        "effective_date": date.today().isoformat(),
                        "quote_id": None,
                        "quote_status": "current",
                        "currency": product.currency,
                    },
                )

            return price_history

        except PricingError:
            raise
        except Exception as e:
            logger.error(f"Failed to get price history: {e}")
            raise DatabaseError(f"Failed to get price history: {e}")

    async def get_pricing_analytics(
        self, start_date: date, end_date: date, product_id: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        Get pricing analytics for reporting.

        Args:
            start_date: Start date for analytics
            end_date: End date for analytics
            product_id: Optional specific product

        Returns:
            Pricing analytics data
        """
        try:
            # Get quotes in date range
            stmt = select(Quote).where(
                Quote.created_at >= start_date, Quote.created_at <= end_date
            )

            if product_id:
                stmt = stmt.join(QuoteItem).where(QuoteItem.product_id == product_id)

            result = await self.session.execute(stmt)
            quotes = result.scalars().all()

            # Calculate metrics
            total_quotes = len(quotes)
            accepted_quotes = [q for q in quotes if q.status == "accepted"]
            total_quote_value = sum(float(q.total_amount) for q in quotes)
            total_discount_given = sum(float(q.total_discount) for q in quotes)

            # Average discount percentage
            avg_discount_pct = 0
            if total_quote_value > 0:
                avg_discount_pct = (total_discount_given / total_quote_value) * 100

            # Quote conversion rate
            conversion_rate = 0
            if total_quotes > 0:
                conversion_rate = (len(accepted_quotes) / total_quotes) * 100

            return {
                "period": {
                    "start_date": start_date.isoformat(),
                    "end_date": end_date.isoformat(),
                },
                "summary": {
                    "total_quotes": total_quotes,
                    "accepted_quotes": len(accepted_quotes),
                    "rejected_quotes": len(
                        [q for q in quotes if q.status == "rejected"]
                    ),
                    "pending_quotes": len(
                        [q for q in quotes if q.status in ["draft", "sent"]]
                    ),
                    "total_quote_value": total_quote_value,
                    "total_discount_given": total_discount_given,
                    "average_discount_percentage": avg_discount_pct,
                    "conversion_rate": conversion_rate,
                },
                "by_status": {
                    status: len([q for q in quotes if q.status == status])
                    for status in ["draft", "sent", "accepted", "rejected", "expired"]
                },
            }

        except Exception as e:
            logger.error(f"Failed to get pricing analytics: {e}")
            raise DatabaseError(f"Failed to get pricing analytics: {e}")

    async def _is_rule_applicable(
        self,
        rule: PricingRule,
        quantity: int,
        customer_id: Optional[str],
        effective_date: date,
    ) -> bool:
        """Check if a pricing rule is applicable."""
        if not rule.is_active:
            return False

        # Check date validity
        if rule.valid_from and effective_date < rule.valid_from:
            return False
        if rule.valid_to and effective_date > rule.valid_to:
            return False

        # Check quantity range
        if rule.min_quantity and quantity < rule.min_quantity:
            return False
        if rule.max_quantity and quantity > rule.max_quantity:
            return False

        # Check customer tier if specified
        if rule.customer_tier_id and customer_id:
            # Get customer tier
            stmt = select(Customer).where(Customer.id == customer_id)
            result = await self.session.execute(stmt)
            customer = result.scalar_one_or_none()

            if not customer or customer.tier_id != rule.customer_tier_id:
                return False

        return True

    async def _apply_pricing_rule(
        self, rule: PricingRule, current_price: Decimal, quantity: int
    ) -> Decimal:
        """Apply a pricing rule to calculate new price."""
        new_price = current_price

        if rule.discount_percentage:
            discount = current_price * (rule.discount_percentage / Decimal("100"))
            new_price = current_price - discount

        if rule.discount_amount:
            new_price = current_price - rule.discount_amount

        # Ensure price doesn't go below zero
        if new_price < Decimal("0"):
            new_price = Decimal("0")

        return new_price

    async def bulk_update_prices(
        self, price_updates: List[Dict[str, Any]], changed_by: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        Bulk update product prices with history tracking.

        Args:
            price_updates: List of dicts with product_id and new_price
            changed_by: User/system identifier making the change

        Returns:
            Detailed statistics of updates including errors
        """
        try:
            updated_count = 0
            failed_count = 0
            errors = []
            updated_products = []

            for update_data in price_updates:
                try:
                    product_id = update_data.get("product_id")
                    new_price = update_data.get("new_price")

                    if not product_id or new_price is None:
                        failed_count += 1
                        errors.append(
                            {
                                "product_id": product_id,
                                "error": "Missing product_id or new_price",
                            }
                        )
                        continue

                    # Validate price
                    try:
                        new_price_decimal = Decimal(str(new_price))
                        if new_price_decimal < 0:
                            raise ValueError("Price cannot be negative")
                    except (ValueError, TypeError) as e:
                        failed_count += 1
                        errors.append(
                            {
                                "product_id": product_id,
                                "error": f"Invalid price value: {str(e)}",
                            }
                        )
                        continue

                    # Get current product to retrieve old price
                    stmt = select(Product).where(Product.id == product_id)
                    result = await self.session.execute(stmt)
                    product = result.scalar_one_or_none()

                    if not product:
                        failed_count += 1
                        errors.append(
                            {"product_id": product_id, "error": "Product not found"}
                        )
                        logger.warning(
                            f"Product {product_id} not found for price update"
                        )
                        continue

                    old_price = product.base_price

                    # Update product price
                    stmt = (
                        update(Product)
                        .where(Product.id == product_id)
                        .values(
                            base_price=new_price_decimal,
                            updated_at=datetime.now(timezone.utc),
                        )
                    )
                    result = await self.session.execute(stmt)

                    if result.rowcount > 0:
                        updated_count += 1
                        updated_products.append(
                            {
                                "product_id": product_id,
                                "product_name": product.name,
                                "old_price": float(old_price),
                                "new_price": float(new_price_decimal),
                                "price_change": float(new_price_decimal - old_price),
                                "price_change_percentage": float(
                                    ((new_price_decimal - old_price) / old_price * 100)
                                    if old_price > 0
                                    else 0
                                ),
                            }
                        )

                        logger.info(
                            f"Updated price for product {product_id} from "
                            f"{float(old_price)} to {float(new_price_decimal)}"
                        )
                    else:
                        failed_count += 1
                        errors.append(
                            {
                                "product_id": product_id,
                                "error": "Update failed - no rows affected",
                            }
                        )

                except Exception as e:
                    failed_count += 1
                    error_msg = str(e)
                    errors.append(
                        {
                            "product_id": update_data.get("product_id", "unknown"),
                            "error": error_msg,
                        }
                    )
                    logger.error(
                        f"Failed to update price for product "
                        f"{update_data.get('product_id')}: {error_msg}"
                    )

            # Commit all successful updates
            await self.session.commit()

            logger.info(
                f"Bulk price update completed: {updated_count} successful, "
                f"{failed_count} failed out of {len(price_updates)} total"
            )

            return {
                "total_updates": len(price_updates),
                "successful": updated_count,
                "failed": failed_count,
                "updated_products": updated_products,
                "errors": errors,
                "changed_by": changed_by,
                "timestamp": datetime.now(timezone.utc).isoformat(),
            }

        except Exception as e:
            await self.session.rollback()
            logger.error(f"Bulk price update failed: {e}")
            raise DatabaseError(f"Bulk price update failed: {e}")

    async def get_competitor_pricing(
        self,
        product_id: str,
        competitor_ids: Optional[List[str]] = None,
        limit: int = 10,
    ) -> List[Dict[str, Any]]:
        """
        Get competitor pricing data for a product.

        Args:
            product_id: Product identifier
            competitor_ids: Optional list of specific competitor IDs to filter
            limit: Maximum number of results

        Returns:
            List of competitor pricing information
        """
        try:
            # Verify product exists
            stmt = select(Product).where(Product.id == product_id)
            result = await self.session.execute(stmt)
            product = result.scalar_one_or_none()

            if not product:
                raise PricingError(f"Product {product_id} not found")

            # Query competitor pricing data

            stmt = (
                select(CompetitorPricing, Competitor)
                .join(Competitor, CompetitorPricing.competitor_id == Competitor.id)
                .where(CompetitorPricing.product_id == product_id)
            )

            if competitor_ids:
                stmt = stmt.where(CompetitorPricing.competitor_id.in_(competitor_ids))

            stmt = stmt.order_by(CompetitorPricing.updated_at.desc()).limit(limit)

            result = await self.session.execute(stmt)
            pricing_records = result.all()

            # Format response with comparison to our price
            our_price = product.base_price
            competitor_pricing = []

            for pricing, competitor in pricing_records:
                price_diff = pricing.price - our_price
                price_diff_pct = (price_diff / our_price * 100) if our_price > 0 else 0

                competitor_pricing.append(
                    {
                        "competitor_id": competitor.id,
                        "competitor_name": competitor.name,
                        "price": float(pricing.price),
                        "currency": pricing.currency,
                        "our_price": float(our_price),
                        "price_difference": float(price_diff),
                        "price_difference_percentage": float(price_diff_pct),
                        "is_cheaper": pricing.price < our_price,
                        "source_url": pricing.source_url,
                        "availability": pricing.availability,
                        "last_updated": pricing.updated_at.isoformat()
                        if pricing.updated_at
                        else None,
                        "notes": pricing.notes,
                    }
                )

            logger.info(
                f"Retrieved {len(competitor_pricing)} competitor prices for product {product_id}"
            )

            return competitor_pricing

        except PricingError:
            raise
        except Exception as e:
            logger.error(f"Failed to get competitor pricing: {e}")
            raise DatabaseError(f"Failed to get competitor pricing: {e}")

    async def get_base_cost(
        self, product_id: str, effective_date: Optional[date] = None
    ) -> Dict[str, Any]:
        """
        Get base cost information for a product.

        Args:
            product_id: Product identifier
            effective_date: Date to check cost for (default: today)

        Returns:
            Product cost details including margins
        """
        try:
            effective_date = effective_date or date.today()

            # Get product
            stmt = select(Product).where(Product.id == product_id)
            result = await self.session.execute(stmt)
            product = result.scalar_one_or_none()

            if not product:
                raise PricingError(f"Product {product_id} not found")

            # Get base cost (assuming Product model has cost_price field)
            # If there's a ProductCost history table, query that instead
            base_cost = getattr(product, "cost_price", None)
            if base_cost is None:
                logger.warning(f"No cost price found for product {product_id}")
                base_cost = Decimal("0")

            base_price = product.base_price

            # Calculate margin
            margin_amount = base_price - base_cost
            margin_percentage = Decimal("0")
            if base_cost > 0:
                margin_percentage = (margin_amount / base_cost) * Decimal("100")

            # Calculate markup
            markup_percentage = Decimal("0")
            if base_cost > 0:
                markup_percentage = (margin_amount / base_cost) * Decimal("100")

            return {
                "product_id": product_id,
                "product_name": product.name,
                "base_cost": float(base_cost),
                "base_price": float(base_price),
                "margin_amount": float(margin_amount),
                "margin_percentage": float(margin_percentage),
                "markup_percentage": float(markup_percentage),
                "currency": product.currency,
                "effective_date": effective_date.isoformat(),
            }

        except Exception as e:
            logger.error(f"Failed to get base cost: {e}")
            raise DatabaseError(f"Failed to get base cost: {e}")
