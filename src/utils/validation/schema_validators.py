# src/utils/validation/schema_validators.py
"""
Schema validators using Pydantic for type-safe data validation
"""
import logging
import uuid
from datetime import date, datetime
from typing import Any, Dict, List, Optional, Tuple, Union

from pydantic import BaseModel, Field, field_validator, model_validator

logger = logging.getLogger(__name__)


class SchemaValidator:
    """Base schema validator using Pydantic"""

    @staticmethod
    def validate_with_schema(
        data: Dict[str, Any], schema_class: type, strict: bool = False
    ) -> Tuple[bool, Optional[BaseModel], str]:
        """
        Validate data against a Pydantic schema.
        Returns (is_valid, validated_model, error_message)
        """
        try:
            if strict:
                # Only allow fields defined in schema
                model = schema_class(**data)
            else:
                # Allow extra fields
                model = schema_class.parse_obj(data)
            return True, model, ""
        except Exception as e:
            logger.error(f"Schema validation error: {e}")
            return False, None, str(e)


class CustomerSchema(BaseModel):
    """Customer data schema"""

    id: str = Field(..., min_length=1, max_length=50)
    name: str = Field(..., min_length=1, max_length=100)
    email: str = Field(..., pattern=r"^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$")
    phone: Optional[str] = Field(None, pattern=r"^\+?[1-9]\d{1,14}$")
    company: Optional[str] = Field(None, max_length=100)
    customer_type: str = Field(..., pattern="^(new|existing|enterprise|premium)$")
    credit_limit: Optional[float] = Field(None, ge=0)
    created_at: datetime = Field(default_factory=datetime.now)

    @field_validator("credit_limit")
    @classmethod
    def validate_credit_limit(cls, v):
        if v is not None and v > 1000000:  # Max credit limit
            raise ValueError("Credit limit cannot exceed $1,000,000")
        return v


class ProductSchema(BaseModel):
    """Product data schema"""

    code: str = Field(..., pattern=r"^PAPER-[A-Z]+-\w+-\d+[A-Z]+-\w+$")
    name: str = Field(..., min_length=1, max_length=200)
    description: Optional[str] = Field(None, max_length=1000)
    category: str = Field(..., pattern="^(bond|recycled|gloss|matte|card|specialty)$")
    unit_price: float = Field(..., gt=0)
    stock_quantity: int = Field(..., ge=0)
    min_order_quantity: int = Field(..., ge=1)
    weight_per_unit_kg: float = Field(..., gt=0)
    dimensions: Optional[Dict[str, float]] = None
    lead_time_days: int = Field(..., ge=0)
    active: bool = Field(default=True)

    @field_validator("stock_quantity")
    @classmethod
    def validate_stock_quantity(cls, v):
        # Note: Can't access other fields in field_validator
        # This validation moved to model_validator if cross-field check needed
        return v


class OrderItemSchema(BaseModel):
    """Order item schema"""

    product_code: str
    quantity: int = Field(..., gt=0, le=10000)
    unit_price: float = Field(..., gt=0)
    discount_percentage: float = Field(0.0, ge=0, le=100)

    @field_validator("unit_price")
    @classmethod
    def validate_unit_price(cls, v):
        if v > 10000:  # Max unit price for paper products
            raise ValueError("Unit price cannot exceed $10,000")
        return v

    @property
    def total_price(self) -> float:
        discounted_price = self.unit_price * (1 - self.discount_percentage / 100)
        return discounted_price * self.quantity


class OrderSchema(BaseModel):
    """Order schema"""

    order_id: str = Field(
        default_factory=lambda: f"ORD-{datetime.now().strftime('%Y%m%d')}-{uuid.uuid4().hex[:8]}"
    )
    customer_id: str
    items: List[OrderItemSchema]
    order_date: datetime = Field(default_factory=datetime.now)
    shipping_address: Dict[str, Any]
    billing_address: Dict[str, Any]
    shipping_method: str = Field(..., pattern="^(standard|express|overnight|freight)$")
    payment_method: str = Field(
        ..., pattern="^(credit_card|invoice|bank_transfer|paypal)$"
    )
    payment_status: str = Field("pending", pattern="^(pending|paid|failed|refunded)$")
    order_status: str = Field(
        "pending", pattern="^(pending|processing|shipped|delivered|cancelled)$"
    )
    notes: Optional[str] = None
    tax_rate: float = Field(0.0, ge=0, le=50)
    shipping_cost: float = Field(0.0, ge=0)

    @model_validator(mode="after")
    def validate_order_totals(self):
        items = self.items
        if not items:
            raise ValueError("Order must contain at least one item")

        # Calculate subtotal
        subtotal = sum(item.total_price for item in items)

        # Validate shipping cost
        shipping_cost = self.shipping_cost
        if (
            shipping_cost > subtotal * 0.5
        ):  # Shipping shouldn't exceed 50% of order value
            logger.warning(
                f"Shipping cost {shipping_cost} seems high for order value {subtotal}"
            )

        return self

    @property
    def subtotal(self) -> float:
        return sum(item.total_price for item in self.items)

    @property
    def tax_amount(self) -> float:
        return self.subtotal * (self.tax_rate / 100)

    @property
    def total_amount(self) -> float:
        return self.subtotal + self.tax_amount + self.shipping_cost


class QuoteSchema(BaseModel):
    """Quote schema"""

    quote_id: str = Field(
        default_factory=lambda: f"QTE-{datetime.now().strftime('%Y%m%d')}-{uuid.uuid4().hex[:8]}"
    )
    customer_id: str
    items: List[OrderItemSchema]
    created_at: datetime = Field(default_factory=datetime.now)
    valid_until: datetime
    shipping_cost: float = Field(0.0, ge=0)
    tax_rate: float = Field(0.0, ge=0, le=50)
    notes: Optional[str] = None
    terms_and_conditions: Optional[str] = None

    @field_validator("valid_until")
    def validate_valid_until(cls, v, values):
        created_at = values.get("created_at", datetime.now())
        if v <= created_at:
            raise ValueError("Quote validity must be in the future")

        max_validity = created_at.replace(year=created_at.year + 1)  # Max 1 year
        if v > max_validity:
            raise ValueError("Quote cannot be valid for more than 1 year")

        return v

    @property
    def subtotal(self) -> float:
        return sum(item.total_price for item in self.items)

    @property
    def tax_amount(self) -> float:
        return self.subtotal * (self.tax_rate / 100)

    @property
    def total_amount(self) -> float:
        return self.subtotal + self.tax_amount + self.shipping_cost


class AgentResponseSchema(BaseModel):
    """Schema for agent responses"""

    agent_id: str
    conversation_id: str
    response_id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    content: str
    intent: str
    confidence: float = Field(..., ge=0, le=1)
    suggested_actions: List[str] = Field(default_factory=list)
    metadata: Dict[str, Any] = Field(default_factory=dict)
    created_at: datetime = Field(default_factory=datetime.now)

    @field_validator("content")
    def validate_content(cls, v):
        if not v or not v.strip():
            raise ValueError("Response content cannot be empty")
        if len(v) > 10000:
            raise ValueError("Response content too long (max 10000 characters)")
        return v.strip()


class CustomerDataValidator:
    """Validator for customer-related data"""

    @staticmethod
    def validate_customer_create(
        data: Dict[str, Any],
    ) -> Tuple[bool, Optional[CustomerSchema], str]:
        """Validate customer creation data"""
        return SchemaValidator.validate_with_schema(data, CustomerSchema)

    @staticmethod
    def validate_customer_update(
        data: Dict[str, Any],
    ) -> Tuple[bool, Optional[CustomerSchema], str]:
        """Validate customer update data (allows partial updates)"""

        class CustomerUpdateSchema(CustomerSchema):
            # All fields optional for updates
            id: Optional[str] = None
            name: Optional[str] = None
            email: Optional[str] = None
            customer_type: Optional[str] = None
            created_at: Optional[datetime] = None

        return SchemaValidator.validate_with_schema(data, CustomerUpdateSchema)


class OrderSchemaValidator:
    """Validator for order-related data"""

    @staticmethod
    def validate_order_create(
        data: Dict[str, Any],
    ) -> Tuple[bool, Optional[OrderSchema], str]:
        """Validate order creation data"""
        return SchemaValidator.validate_with_schema(data, OrderSchema)

    @staticmethod
    def validate_order_update(
        data: Dict[str, Any],
    ) -> Tuple[bool, Optional[OrderSchema], str]:
        """Validate order update data"""

        class OrderUpdateSchema(OrderSchema):
            # Fields that can be updated after creation
            order_status: Optional[str] = None
            payment_status: Optional[str] = None
            shipping_method: Optional[str] = None
            notes: Optional[str] = None

        return SchemaValidator.validate_with_schema(data, OrderUpdateSchema)


class QuoteSchemaValidator:
    """Validator for quote-related data"""

    @staticmethod
    def validate_quote_create(
        data: Dict[str, Any],
    ) -> Tuple[bool, Optional[QuoteSchema], str]:
        """Validate quote creation data"""
        return SchemaValidator.validate_with_schema(data, QuoteSchema)

    @staticmethod
    def validate_quote_to_order(
        quote: QuoteSchema,
    ) -> Tuple[bool, Optional[OrderSchema], str]:
        """Convert a quote to an order schema"""
        try:
            order_data = {
                "customer_id": quote.customer_id,
                "items": [item.dict() for item in quote.items],
                "shipping_address": {},  # Should be filled from customer profile
                "billing_address": {},  # Should be filled from customer profile
                "shipping_method": "standard",
                "payment_method": "invoice",
                "shipping_cost": quote.shipping_cost,
                "tax_rate": quote.tax_rate,
                "notes": f"Converted from quote {quote.quote_id}",
            }

            order = OrderSchema(**order_data)
            return True, order, ""

        except Exception as e:
            return False, None, str(e)


class AgentResponseValidator:
    """Validator for agent responses"""

    @staticmethod
    def validate_response(
        data: Dict[str, Any],
    ) -> Tuple[bool, Optional[AgentResponseSchema], str]:
        """Validate agent response data"""
        return SchemaValidator.validate_with_schema(data, AgentResponseSchema)

    @staticmethod
    def validate_intent_classification(
        data: Dict[str, Any],
    ) -> Tuple[bool, Dict[str, Any], str]:
        """Validate intent classification response"""
        required_fields = ["intent", "confidence", "required_agents"]

        for field in required_fields:
            if field not in data:
                return False, {}, f"Missing required field: {field}"

        intent = data["intent"]
        valid_intents = [
            "sales_inquiry",
            "order_status",
            "customer_support",
            "inventory_check",
            "logistics",
            "billing",
            "general",
        ]

        if intent not in valid_intents:
            return False, data, f"Invalid intent: {intent}"

        confidence = data["confidence"]
        if not isinstance(confidence, (int, float)) or not (0 <= confidence <= 1):
            return False, data, "Confidence must be a float between 0 and 1"

        required_agents = data["required_agents"]
        if not isinstance(required_agents, list):
            return False, data, "required_agents must be a list"

        return True, data, ""
