"""
SQLAlchemy models for Beaver's Choice Paper Company.
All models use UUID primary keys and include audit fields.
"""

import enum
import logging
import uuid
from datetime import datetime, timezone
from decimal import Decimal
from enum import Enum as PyEnum
from typing import Any, Dict, List, Optional

from sqlalchemy import (
    JSON,
    BigInteger,
    Boolean,
    CheckConstraint,
    Column,
    Date,
    DateTime,
)
from sqlalchemy import Enum as SQLEnum
from sqlalchemy import (
    Float,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    event,
    func,
)
from sqlalchemy.dialects.postgresql import ARRAY, JSONB, UUID
from sqlalchemy.ext.asyncio import create_async_engine
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.ext.hybrid import hybrid_property
from sqlalchemy.orm import (
    backref,
    declarative_base,
    deferred,
    relationship,
    validates,
    Mapped,
    mapped_column,
    relationship,
)

logger = logging.getLogger(__name__)


Base = declarative_base()


def generate_uuid():
    """Generate a UUID for primary keys."""
    return str(uuid.uuid4())


class SessionStatus(enum.Enum):
    """Status of a session"""

    ACTIVE = "active"
    PAUSED = "paused"
    COMPLETED = "completed"
    TERMINATED = "terminated"
    TIMEOUT = "timeout"


class MessageType(enum.Enum):
    """Type of message"""

    USER = "user"
    AGENT = "agent"
    SYSTEM = "system"
    ERROR = "error"


class AuditAction(enum.Enum):
    """Audit log actions"""

    CREATE = "create"
    READ = "read"
    UPDATE = "update"
    DELETE = "delete"
    LOGIN = "login"
    LOGOUT = "logout"
    ERROR = "error"
    SYSTEM = "system"


class AgentType(enum.Enum):
    """Types of agents in the system"""

    SALES = "sales"
    INVENTORY = "inventory"
    PRICING = "pricing"
    CUSTOMER_SUPPORT = "customer_support"
    LOGISTICS = "logistics"
    FINANCE = "finance"
    ROUTING = "routing"
    ORCHESTRATION = "orchestration"
    RAG = "rag"
    SUPERVISOR = "supervisor"


class UserRole(PyEnum):
    """User roles in the system"""

    ADMIN = "admin"
    MANAGER = "manager"
    AGENT = "agent"
    CUSTOMER = "customer"
    SYSTEM = "system"


class ComplianceStatus(str, PyEnum):
    PENDING = "pending"
    APPROVED = "approved"
    REJECTED = "rejected"
    UNDER_REVIEW = "under_review"
    REQUIRES_UPDATE = "requires_update"


class CustomerTier(enum.Enum):
    """Customer tiers for pricing"""

    BASIC = "basic"
    SILVER = "silver"
    GOLD = "gold"
    PLATINUM = "platinum"
    ENTERPRISE = "enterprise"


# Enums
class EmployeeRole(enum.Enum):
    """Employee roles in the organization"""

    SALES_REPRESENTATIVE = "sales_representative"
    SALES_MANAGER = "sales_manager"
    INVENTORY_MANAGER = "inventory_manager"
    LOGISTICS_COORDINATOR = "logistics_coordinator"
    CUSTOMER_SUPPORT = "customer_support"
    FINANCE_ANALYST = "finance_analyst"
    SYSTEM_ADMIN = "system_admin"
    AGENT_OPERATOR = "agent_operator"


class Department(enum.Enum):
    """Company departments"""

    SALES = "sales"
    OPERATIONS = "operations"
    FINANCE = "finance"
    SUPPORT = "support"
    IT = "it"
    MANAGEMENT = "management"


class ComplianceType(str, PyEnum):
    REGULATORY = "regulatory"
    QUALITY = "quality"
    ENVIRONMENTAL = "environmental"
    SAFETY = "safety"
    EXPORT = "export"
    IMPORT = "import"
    CUSTOMS = "customs"
    TAX = "tax"
    DATA_PRIVACY = "data_privacy"
    CONTRACTUAL = "contractual"


class SeverityLevel(str, PyEnum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


class Region(str, PyEnum):
    NORTH_AMERICA = "north_america"
    EUROPE = "europe"
    ASIA_PACIFIC = "asia_pacific"
    MIDDLE_EAST = "middle_east"
    AFRICA = "africa"
    LATIN_AMERICA = "latin_america"


class AgentStatus(PyEnum):
    """Agent status enumeration."""

    INITIALIZED = "initialized"
    IDLE = "idle"
    BUSY = "busy"
    ERROR = "error"
    OFFLINE = "offline"
    MAINTENANCE = "maintenance"


class OrderStatus(PyEnum):
    """Order status enumeration."""

    DRAFT = "draft"
    PENDING = "pending"
    CONFIRMED = "confirmed"
    PROCESSING = "processing"
    SHIPPED = "shipped"
    DELIVERED = "delivered"
    CANCELLED = "cancelled"
    REFUNDED = "refunded"


class QuoteStatus(PyEnum):
    """Quote status enumeration."""

    DRAFT = "draft"
    SENT = "sent"
    ACCEPTED = "accepted"
    REJECTED = "rejected"
    EXPIRED = "expired"


class PriorityLevel(PyEnum):
    """Priority level enumeration."""

    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


class ShipmentStatus(PyEnum):
    """Shipment status enumeration"""

    PENDING = "pending"
    PROCESSING = "processing"
    PICKED_UP = "picked_up"
    IN_TRANSIT = "in_transit"
    OUT_FOR_DELIVERY = "out_for_delivery"
    DELIVERED = "delivered"
    DELAYED = "delayed"
    CANCELLED = "cancelled"
    RETURNED = "returned"
    LOST = "lost"


class CarrierType(PyEnum):
    """Carrier type enumeration"""

    GROUND = "ground"
    AIR = "air"
    SEA = "sea"
    RAIL = "rail"
    EXPRESS = "express"
    LOCAL = "local"


class FulfillmentStatus(PyEnum):
    """Fulfillment status enumeration"""

    PENDING = "pending"
    PROCESSING = "processing"
    PICKING = "picking"
    PACKING = "packing"
    SHIPPED = "shipped"
    DELIVERED = "delivered"
    CANCELLED = "cancelled"
    RETURNED = "returned"
    ON_HOLD = "on_hold"


class ShippingMethod(PyEnum):
    """Shipping method enumeration"""

    STANDARD = "standard"
    EXPEDITED = "expedited"
    NEXT_DAY = "next_day"
    TWO_DAY = "two_day"
    ECONOMY = "economy"
    FREIGHT = "freight"
    LOCAL_PICKUP = "local_pickup"


class Agent(Base):
    """Agent metadata and configuration."""

    __tablename__ = "agents"
    __table_args__ = (
        Index("idx_agent_role", "role"),
        Index("idx_agent_status", "status"),
        Index("idx_agent_created", "created_at"),
    )

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    agent_id = Column(String(100), unique=True, nullable=False, index=True)
    name = Column(String(200), nullable=False)
    # sales, inventory, pricing, etc.
    role = Column(String(100), nullable=False)
    description = Column(Text, nullable=True)
    version = Column(String(50), default="1.0.0")

    # Configuration
    config = Column(JSONB, default=dict)  # Agent-specific configuration
    capabilities = Column(JSONB, default=list)  # List of capabilities
    tools = Column(JSONB, default=list)  # Available tools

    # Status
    status = Column(SQLEnum(AgentStatus), default=AgentStatus.INITIALIZED)
    last_heartbeat = Column(DateTime(timezone=True), nullable=True)
    error_count = Column(Integer, default=0)
    last_error = Column(Text, nullable=True)

    # Performance metrics
    total_tasks = Column(Integer, default=0)
    successful_tasks = Column(Integer, default=0)
    average_response_time = Column(Float, default=0.0)

    # Audit fields
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())
    created_by = Column(String(100), nullable=True)
    updated_by = Column(String(100), nullable=True)

    # Relationships
    states = relationship(
        "AgentState", back_populates="agent", cascade="all, delete-orphan"
    )
    conversations = relationship("Conversation", back_populates="assigned_agent")
    workflows = relationship("Workflow", back_populates="orchestrating_agent")

    def __repr__(self):
        return f"<Agent(id={self.agent_id}, name={self.name}, role={self.role})>"

    @validates("agent_id")
    def validate_agent_id(self, key, agent_id):
        """Validate agent ID format."""
        if not agent_id or len(agent_id) > 100:
            raise ValueError("Agent ID must be between 1 and 100 characters")
        return agent_id


class AgentState(Base):
    """Current state of an agent for state management."""

    __tablename__ = "agent_states"
    __table_args__ = (
        Index("idx_agent_state_agent", "agent_id"),
        Index("idx_agent_state_updated", "updated_at"),
        UniqueConstraint("agent_id", name="uq_agent_state_agent"),
    )

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    agent_id = Column(
        UUID(as_uuid=True), ForeignKey("agents.id", ondelete="CASCADE"), nullable=False
    )

    # State data
    current_context = Column(
        JSONB, default=dict
    )  # Current conversation/working context
    memory = Column(JSONB, default=dict)  # Agent's memory store
    conversation_history = deferred(
        Column(JSONB, default=list)
    )  # Recent conversation history

    # Resource locks
    locked_resources = Column(
        JSONB, default=list
    )  # Resources currently locked by agent

    # Performance state
    current_task = Column(String(200), nullable=True)
    task_start_time = Column(DateTime(timezone=True), nullable=True)

    # Audit fields
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())

    # Relationships
    agent = relationship("Agent", back_populates="states")

    @hybrid_property
    def is_busy(self) -> bool:
        """Check if agent is currently busy with a task."""
        return self.current_task is not None

    def __repr__(self):
        return f"<AgentState(agent={self.agent_id}, busy={self.is_busy})>"


class Conversation(Base):
    """Conversation tracking between users and agents."""

    __tablename__ = "conversations"
    __table_args__ = (
        Index("idx_conversation_customer", "customer_id"),
        Index("idx_conversation_status", "status"),
        Index("idx_conversation_created", "created_at"),
    )

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    session_id = Column(String(100), unique=True, nullable=False, index=True)

    # Participants
    customer_id = Column(UUID(as_uuid=True), ForeignKey("customers.id"), nullable=True)
    assigned_agent_id = Column(
        UUID(as_uuid=True), ForeignKey("agents.id"), nullable=True
    )

    # Conversation metadata
    topic = Column(String(200), nullable=True)
    priority = Column(SQLEnum(PriorityLevel), default=PriorityLevel.MEDIUM)
    status = Column(
        String(50), default="active"
    )  # active, resolved, escalated, archived
    channel = Column(String(50), default="web")  # web, mobile, email, phone

    # Context
    initial_query = Column(Text, nullable=False)
    summary = Column(Text, nullable=True)
    tags = Column(JSONB, default=list)

    # Metrics
    message_count = Column(Integer, default=0)
    resolution_time = Column(Float, nullable=True)  # in seconds
    customer_satisfaction = Column(Integer, nullable=True)  # 1-5

    # Audit fields
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())
    resolved_at = Column(DateTime(timezone=True), nullable=True)

    # Relationships
    customer = relationship("Customer", back_populates="conversations")
    assigned_agent = relationship("Agent", back_populates="conversations")
    messages = relationship(
        "Message", back_populates="conversation", cascade="all, delete-orphan"
    )

    def __repr__(self):
        return f"<Conversation(session={self.session_id}, topic={self.topic})>"


class Message(Base):
    """Individual messages within conversations."""

    __tablename__ = "messages"
    __table_args__ = (
        Index("idx_message_conversation", "conversation_id"),
        Index("idx_message_sender", "sender_id"),
        Index("idx_message_timestamp", "timestamp"),
        Index("idx_message_sequence", "conversation_id", "sequence_number"),
    )

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    conversation_id = Column(
        UUID(as_uuid=True),
        ForeignKey("conversations.id", ondelete="CASCADE"),
        nullable=False,
    )

    # Message metadata
    sequence_number = Column(Integer, nullable=False)
    sender_type = Column(String(50), nullable=False)  # user, agent, system
    sender_id = Column(String(100), nullable=True)  # user_id or agent_id
    sender_name = Column(String(200), nullable=True)

    # Message content
    content = Column(Text, nullable=False)
    content_type = Column(String(50), default="text")  # text, json, attachment
    msg_metadata = Column(
        JSONB, default=dict
    )  # Renamed from 'metadata' to avoid SQLAlchemy conflict

    # Processing info
    processed_by_agent = Column(Boolean, default=False)
    agent_response_time = Column(Float, nullable=True)  # in seconds

    # Sentiment/analysis
    sentiment_score = Column(Float, nullable=True)  # -1 to 1
    intent = Column(String(100), nullable=True)
    entities = Column(JSONB, default=list)

    # Timestamps
    timestamp = Column(DateTime(timezone=True), server_default=func.now())
    delivered_at = Column(DateTime(timezone=True), nullable=True)
    read_at = Column(DateTime(timezone=True), nullable=True)

    # Relationships
    conversation = relationship("Conversation", back_populates="messages")

    def __repr__(self):
        return f"<Message(seq={self.sequence_number}, sender={self.sender_name}, content={self.content[:50]}...)>"


class Customer(Base):
    """Customer information and profiles."""

    __tablename__ = "customers"
    __table_args__ = (
        Index("idx_customer_email", "email"),
        Index("idx_customer_company", "company_name"),
        Index("idx_customer_tier", "customer_tier"),
        Index("idx_customer_created", "created_at"),
        UniqueConstraint("email", name="uq_customer_email"),
    )

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)

    # Basic info
    external_id = Column(String(100), unique=True, nullable=True, index=True)
    first_name = Column(String(100), nullable=False)
    last_name = Column(String(100), nullable=False)
    email = Column(String(255), nullable=False)
    phone = Column(String(50), nullable=True)
    country = Column(String(100), nullable=True)

    # Company info
    company_name = Column(String(200), nullable=True)
    # small, medium, large, enterprise
    company_size = Column(String(50), nullable=True)
    industry = Column(String(100), nullable=True)

    # Billing info
    billing_address = Column(JSONB, nullable=True)
    shipping_address = Column(JSONB, nullable=True)

    # Customer classification
    customer_tier = Column(
        String(50), default="standard"
    )  # standard, premium, enterprise
    credit_score = Column(Integer, nullable=True)
    credit_limit = Column(Numeric(12, 2), nullable=True)
    credit_card_info = Column(JSONB, nullable=True)

    # Preferences
    preferences = Column(JSONB, default=dict)
    communication_preferences = Column(JSONB, default=dict)

    # Export licenses
    export_license_required = Column(Boolean, default=False)
    export_license_number = Column(String(100), nullable=True)
    gdpr_compliant = Column(Boolean, default=True)

    # Metrics
    total_orders = Column(Integer, default=0)
    total_spent = Column(Numeric(12, 2), default=0)
    average_order_value = Column(Numeric(12, 2), default=0)
    last_order_date = Column(DateTime(timezone=True), nullable=True)
    outstanding_balance = Column(Numeric(12, 2), default=0)

    # Status
    status = Column(String(50), default="active")  # active, inactive, banned
    is_vip = Column(Boolean, default=False)
    notes = Column(Text, nullable=True)

    # Audit fields
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())
    onboarded_at = Column(DateTime(timezone=True), nullable=True)

    # Relationships
    conversations = relationship("Conversation", back_populates="customer")
    orders = relationship("Order", back_populates="customer")
    quotes = relationship("Quote", back_populates="customer")
    tier = relationship("CustomerTierTable", back_populates="customers")

    @hybrid_property
    def full_name(self) -> str:
        """Get customer's full name."""
        return f"{self.first_name} {self.last_name}"

    def __repr__(self):
        return f"<Customer(id={self.id}, name={self.full_name}, email={self.email})>"


class Product(Base):
    """Product catalog for paper products."""

    __tablename__ = "products"
    __table_args__ = (
        Index("idx_product_sku", "sku"),
        Index("idx_product_category", "category"),
        Index("idx_product_status", "status"),
        Index("idx_product_supplier", "supplier_id"),
        UniqueConstraint("sku", name="uq_product_sku"),
    )

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)

    # Product identification
    sku = Column(String(50), nullable=False, unique=True)
    name = Column(String(200), nullable=False)
    description = Column(Text, nullable=True)

    # Classification
    # copy_paper, specialty_paper, etc.
    category = Column(String(100), nullable=False)
    subcategory = Column(String(100), nullable=True)
    # paper_weight, finish, etc.
    product_type = Column(String(100), nullable=True)
    brand = Column(String(100), nullable=True)

    # Specifications
    # weight, size, color, finish, etc.
    specifications = Column(JSONB, default=dict)
    # eco_friendly, recycled_content, etc.
    attributes = Column(JSONB, default=dict)

    # Pricing
    base_price = Column(Numeric(10, 2), nullable=False)
    cost_price = Column(Numeric(10, 2), nullable=True)
    currency = Column(String(3), default="USD")

    # Supplier info
    supplier_id = Column(String(100), nullable=True)
    supplier_name = Column(String(200), nullable=True)
    lead_time_days = Column(Integer, default=7)

    # Inventory
    unit_of_measure = Column(String(50), default="ream")  # ream, case, pallet
    units_per_case = Column(Integer, default=1)
    weight_per_unit = Column(Float, nullable=True)  # in kg

    # Compliance
    compliance_certifications = Column(JSONB, default=list)
    compliance_records = Column(JSONB, default=list)

    # Status
    # active, discontinued, out_of_stock
    status = Column(String(50), default="active")
    is_featured = Column(Boolean, default=False)

    # Marketing
    keywords = Column(JSONB, default=list)
    image_urls = Column(JSONB, default=list)
    documentation_urls = Column(JSONB, default=list)

    # Audit fields
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())

    # Relationships
    inventory = relationship("Inventory", back_populates="product", uselist=False)
    order_items = relationship("OrderItem", back_populates="product")
    quotes = relationship("Quote", secondary="quote_items", back_populates="products")
    pricing_rules = relationship("PricingRule", back_populates="product")
    inventory_items = relationship("InventoryItem", back_populates="product")
    quote_line_items = relationship("QuoteLineItem", back_populates="product")

    def __repr__(self):
        return f"<Product(sku={self.sku}, name={self.name}, price={self.base_price})>"


class Inventory(Base):
    """Inventory tracking for products."""

    __tablename__ = "inventory"
    __table_args__ = (
        Index("idx_inventory_product", "product_id"),
        Index("idx_inventory_warehouse", "warehouse_id"),
        Index("idx_inventory_status", "status"),
        UniqueConstraint("product_id", "warehouse_id", name="uq_inventory_location"),
    )

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    product_id = Column(
        UUID(as_uuid=True),
        ForeignKey("products.id", ondelete="CASCADE"),
        nullable=False,
    )

    # Location
    warehouse_id = Column(String(100), nullable=False)
    warehouse_name = Column(String(200), nullable=True)
    location_code = Column(String(50), nullable=True)

    # Stock levels
    quantity_available = Column(Integer, default=0)
    quantity_reserved = Column(Integer, default=0)
    quantity_on_order = Column(Integer, default=0)
    safety_stock = Column(Integer, default=10)
    reorder_point = Column(Integer, nullable=True)
    reorder_quantity = Column(Integer, nullable=True)

    # Status
    status = Column(
        String(50), default="in_stock"
    )  # in_stock, low_stock, out_of_stock, backordered

    # Metrics
    last_restocked = Column(DateTime(timezone=True), nullable=True)
    average_monthly_sales = Column(Integer, default=0)
    days_of_supply = Column(Integer, nullable=True)

    # Audit fields
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())

    # Relationships
    product = relationship("Product", back_populates="inventory")

    @hybrid_property
    def quantity_total(self) -> int:
        """Calculate total quantity (available + reserved)."""
        return self.quantity_available + self.quantity_reserved

    @hybrid_property
    def is_low_stock(self) -> bool:
        """Check if inventory is below safety stock."""
        return self.quantity_available <= self.safety_stock

    def __repr__(self):
        return f"<Inventory(product={self.product_id}, available={self.quantity_available}, warehouse={self.warehouse_id})>"


class Order(Base):
    """Customer orders."""

    __tablename__ = "orders"
    __table_args__ = (
        Index("idx_order_customer", "customer_id"),
        Index("idx_order_status", "status"),
        Index("idx_order_date", "order_date"),
        Index("idx_order_number", "order_number"),
        UniqueConstraint("order_number", name="uq_order_number"),
    )

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    order_number = Column(String(50), nullable=False, unique=True)

    # Customer info
    customer_id = Column(UUID(as_uuid=True), ForeignKey("customers.id"), nullable=False)

    # Order details
    status = Column(SQLEnum(OrderStatus), default=OrderStatus.PENDING)
    priority = Column(SQLEnum(PriorityLevel), default=PriorityLevel.MEDIUM)
    source = Column(String(50), default="web")  # web, phone, email, agent

    # Pricing
    subtotal = Column(Numeric(12, 2), default=0)
    tax_amount = Column(Numeric(12, 2), default=0)
    shipping_cost = Column(Numeric(12, 2), default=0)
    discount_amount = Column(Numeric(12, 2), default=0)
    total_amount = Column(Numeric(12, 2), default=0)
    currency = Column(String(3), default="USD")

    # Shipping
    shipping_address = Column(JSONB, nullable=False)
    shipping_method = Column(String(100), nullable=True)
    estimated_delivery = Column(DateTime(timezone=True), nullable=True)

    # Payment
    payment_status = Column(String(50), default="pending")
    payment_method = Column(String(100), nullable=True)

    # Agent info
    assigned_agent_id = Column(
        UUID(as_uuid=True), ForeignKey("agents.id"), nullable=True
    )
    processing_notes = Column(Text, nullable=True)

    # Timestamps
    order_date = Column(DateTime(timezone=True), server_default=func.now())
    required_date = Column(DateTime(timezone=True), nullable=True)
    shipped_date = Column(DateTime(timezone=True), nullable=True)
    delivered_date = Column(DateTime(timezone=True), nullable=True)
    cancelled_date = Column(DateTime(timezone=True), nullable=True)

    # Documentations
    export_documentation_required = Column(Boolean, default=False)

    # Audit fields
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())

    # Relationships
    customer = relationship("Customer", back_populates="orders")
    assigned_agent = relationship("Agent", backref="orders")
    items = relationship(
        "OrderItem", back_populates="order", cascade="all, delete-orphan"
    )
    payments = relationship("Payment", back_populates="order")
    shipments = relationship("Shipment", back_populates="order")
    shipments = relationship(
        "LogisticsShipment", back_populates="order", cascade="all, delete-orphan"
    )

    def __repr__(self):
        return f"<Order(number={self.order_number}, customer={self.customer_id}, total={self.total_amount})>"


class OrderItem(Base):
    """Items within an order."""

    __tablename__ = "order_items"
    __table_args__ = (
        Index("idx_orderitem_order", "order_id"),
        Index("idx_orderitem_product", "product_id"),
        UniqueConstraint("order_id", "product_id", name="uq_order_item"),
    )

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    order_id = Column(
        UUID(as_uuid=True), ForeignKey("orders.id", ondelete="CASCADE"), nullable=False
    )
    product_id = Column(UUID(as_uuid=True), ForeignKey("products.id"), nullable=False)

    # Item details
    quantity = Column(Integer, nullable=False, default=1)
    unit_price = Column(Numeric(10, 2), nullable=False)
    discount_percentage = Column(Numeric(5, 2), default=0)

    # Extended pricing
    line_total = Column(Numeric(12, 2), nullable=False)

    # Inventory tracking
    allocated_from_warehouse = Column(String(100), nullable=True)
    allocation_status = Column(
        String(50), default="pending"
    )  # pending, allocated, picked, packed

    # Relationships
    order = relationship("Order", back_populates="items")
    product = relationship("Product", back_populates="order_items")

    def __repr__(self):
        return f"<OrderItem(order={self.order_id}, product={self.product_id}, quantity={self.quantity})>"


class Quote(Base):
    """Price quotes for customers."""

    __tablename__ = "quotes"
    __table_args__ = (
        Index("idx_quote_customer", "customer_id"),
        Index("idx_quote_status", "status"),
        Index("idx_quote_expiry", "expiry_date"),
        Index("idx_quote_number", "quote_number"),
        UniqueConstraint("quote_number", name="uq_quote_number"),
    )

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    quote_number = Column(String(50), nullable=False, unique=True)

    # Customer info
    customer_id = Column(UUID(as_uuid=True), ForeignKey("customers.id"), nullable=False)

    # Quote details
    status = Column(SQLEnum(QuoteStatus), default=QuoteStatus.DRAFT)
    title = Column(String(200), nullable=True)
    notes = Column(Text, nullable=True)

    # Pricing
    subtotal = Column(Numeric(12, 2), default=0)
    tax_amount = Column(Numeric(12, 2), default=0)
    discount_amount = Column(Numeric(12, 2), default=0)
    total_amount = Column(Numeric(12, 2), default=0)
    currency = Column(String(3), default="USD")

    # Validity
    expiry_date = Column(DateTime(timezone=True), nullable=True)
    valid_days = Column(Integer, default=30)

    # Conversion tracking
    converted_to_order_id = Column(
        UUID(as_uuid=True), ForeignKey("orders.id"), nullable=True
    )
    conversion_date = Column(DateTime(timezone=True), nullable=True)

    # Agent info
    created_by_agent_id = Column(
        UUID(as_uuid=True), ForeignKey("agents.id"), nullable=True
    )

    # Timestamps
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())
    sent_at = Column(DateTime(timezone=True), nullable=True)
    accepted_at = Column(DateTime(timezone=True), nullable=True)

    # Relationships
    customer = relationship("Customer", back_populates="quotes")
    created_by_agent = relationship("Agent", backref="quotes")
    converted_to_order = relationship("Order", foreign_keys=[converted_to_order_id])
    products = relationship("Product", secondary="quote_items", back_populates="quotes")
    quote_items = relationship(
        "QuoteItem", back_populates="quote", cascade="all, delete-orphan"
    )

    def __repr__(self):
        return f"<Quote(number={self.quote_number}, customer={self.customer_id}, total={self.total_amount})>"


class QuoteItem(Base):
    """Items within a quote."""

    __tablename__ = "quote_items"
    __table_args__ = (
        Index("idx_quoteitem_quote", "quote_id"),
        Index("idx_quoteitem_product", "product_id"),
        UniqueConstraint("quote_id", "product_id", name="uq_quote_item"),
    )

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    quote_id = Column(
        UUID(as_uuid=True), ForeignKey("quotes.id", ondelete="CASCADE"), nullable=False
    )
    product_id = Column(UUID(as_uuid=True), ForeignKey("products.id"), nullable=False)

    # Item details
    quantity = Column(Integer, nullable=False, default=1)
    unit_price = Column(Numeric(10, 2), nullable=False)
    discount_percentage = Column(Numeric(5, 2), default=0)

    # Extended pricing
    line_total = Column(Numeric(12, 2), nullable=False)

    # Notes
    notes = Column(Text, nullable=True)

    # Relationships
    quote = relationship("Quote", back_populates="quote_items")
    product = relationship("Product")

    def __repr__(self):
        return f"<QuoteItem(quote={self.quote_id}, product={self.product_id}, quantity={self.quantity})>"


class Payment(Base):
    """Payment records."""

    __tablename__ = "payments"
    __table_args__ = (
        Index("idx_payment_order", "order_id"),
        Index("idx_payment_status", "status"),
        Index("idx_payment_date", "payment_date"),
        Index("idx_payment_transaction", "transaction_id"),
        UniqueConstraint("transaction_id", name="uq_payment_transaction"),
    )

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    order_id = Column(UUID(as_uuid=True), ForeignKey("orders.id"), nullable=False)

    # Payment details
    transaction_id = Column(String(100), unique=True, nullable=False)
    payment_method = Column(
        String(100), nullable=False
    )  # credit_card, bank_transfer, etc.
    gateway = Column(String(100), nullable=True)  # stripe, paypal, etc.

    # Amounts
    amount = Column(Numeric(12, 2), nullable=False)
    currency = Column(String(3), default="USD")
    fee_amount = Column(Numeric(10, 2), default=0)
    net_amount = Column(Numeric(12, 2), nullable=False)

    # Status
    status = Column(
        String(50), default="pending"
    )  # pending, processing, completed, failed, refunded
    failure_reason = Column(Text, nullable=True)

    # Card/Account info (stored encrypted in production)
    last_four = Column(String(4), nullable=True)
    card_type = Column(String(50), nullable=True)

    # Timestamps
    payment_date = Column(DateTime(timezone=True), server_default=func.now())
    processed_at = Column(DateTime(timezone=True), nullable=True)
    refunded_at = Column(DateTime(timezone=True), nullable=True)

    # Relationships
    order = relationship("Order", back_populates="payments")

    def __repr__(self):
        return f"<Payment(order={self.order_id}, amount={self.amount}, status={self.status})>"


class PaymentPlan(Base):
    """Payment plans for customers."""

    __tablename__ = "payment_plans"
    __table_args__ = (
        Index("idx_paymentplan_customer", "customer_id"),
        Index("idx_paymentplan_status", "status"),
        UniqueConstraint("plan_name", name="uq_paymentplan_name"),
    )

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    customer_id = Column(UUID(as_uuid=True), ForeignKey("customers.id"), nullable=False)

    # Plan details
    plan_name = Column(String(100), unique=True, nullable=False)
    description = Column(Text, nullable=True)
    amount = Column(Numeric(12, 2), nullable=False)
    currency = Column(String(3), default="USD")
    billing_cycle = Column(String(50), nullable=False)  # monthly, yearly, etc.

    # Status
    status = Column(String(50), default="active")  # active, paused, cancelled, expired

    # Timestamps
    start_date = Column(DateTime(timezone=True), server_default=func.now())
    end_date = Column(DateTime(timezone=True), nullable=True)

    # Audit fields
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())

    # Relationships
    customer = relationship("Customer", backref="payment_plans")

    def __repr__(self):
        return f"<PaymentPlan(customer={self.customer_id}, plan_name={self.plan_name}, amount={self.amount})>"


class Receipt(Base):
    """Payment receipts."""

    __tablename__ = "receipts"
    __table_args__ = (
        Index("idx_receipt_payment", "payment_id"),
        Index("idx_receipt_date", "issued_at"),
        UniqueConstraint("receipt_number", name="uq_receipt_number"),
    )

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    payment_id = Column(UUID(as_uuid=True), ForeignKey("payments.id"), nullable=False)

    # Receipt details
    receipt_number = Column(String(100), unique=True, nullable=False)
    issued_at = Column(DateTime(timezone=True), server_default=func.now())
    billing_info = Column(JSONB, nullable=True)

    # Amounts
    amount_paid = Column(Numeric(12, 2), nullable=False)
    currency = Column(String(3), default="USD")

    # Audit fields
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())

    # Relationships
    payment = relationship("Payment", backref="receipts")

    def __repr__(self):
        return f"<Receipt(payment={self.payment_id}, receipt_number={self.receipt_number}, amount_paid={self.amount_paid})>"


class Dispute(Base):
    """Shipment tracking."""

    __tablename__ = "disputes"
    __table_args__ = (
        Index("idx_dispute_order", "order_id"),
        Index("idx_dispute_status", "status"),
        Index("idx_dispute_created", "created_at"),
    )

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    order_id = Column(UUID(as_uuid=True), ForeignKey("orders.id"), nullable=False)

    # Dispute details
    reason = Column(String(200), nullable=False)
    description = Column(Text, nullable=True)

    # Status
    status = Column(String(50), default="open")  # open, under_review, resolved, closed
    resolution = Column(Text, nullable=True)

    # Timestamps
    opened_at = Column(DateTime(timezone=True), server_default=func.now())
    reviewed_at = Column(DateTime(timezone=True), nullable=True)
    resolved_at = Column(DateTime(timezone=True), nullable=True)

    # Audit fields
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())

    # Relationships
    order = relationship("Order", back_populates="disputes")

    def __repr__(self):
        return f"<Dispute(order={self.order_id}, reason={self.reason}, status={self.status})>"


class Shipment(Base):
    """Shipment tracking."""

    __tablename__ = "shipments"
    __table_args__ = (
        Index("idx_shipment_order", "order_id"),
        Index("idx_shipment_status", "status"),
        Index("idx_shipment_tracking", "tracking_number"),
        UniqueConstraint("tracking_number", name="uq_shipment_tracking"),
    )

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    order_id = Column(UUID(as_uuid=True), ForeignKey("orders.id"), nullable=False)

    # Shipment details
    tracking_number = Column(String(100), unique=True, nullable=False)
    carrier = Column(String(100), nullable=False)
    service = Column(String(100), nullable=True)

    # Status
    status = Column(
        String(50), default="created"
    )  # created, picked_up, in_transit, delivered, etc.
    current_location = Column(String(200), nullable=True)

    # Address
    from_address = Column(JSONB, nullable=False)
    to_address = Column(JSONB, nullable=False)

    # Package info
    package_count = Column(Integer, default=1)
    total_weight = Column(Float, nullable=True)  # in kg
    dimensions = Column(JSONB, nullable=True)  # {length, width, height}

    # Timestamps
    shipped_date = Column(DateTime(timezone=True), nullable=True)
    estimated_delivery = Column(DateTime(timezone=True), nullable=True)
    actual_delivery = Column(DateTime(timezone=True), nullable=True)

    # Audit fields
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())

    # Relationships
    order = relationship("Order", back_populates="shipments")

    def __repr__(self):
        return f"<Shipment(order={self.order_id}, tracking={self.tracking_number}, status={self.status})>"


class Workflow(Base):
    """Orchestration workflows."""

    __tablename__ = "workflows"
    __table_args__ = (
        Index("idx_workflow_status", "status"),
        Index("idx_workflow_type", "workflow_type"),
        Index("idx_workflow_created", "created_at"),
    )

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    workflow_id = Column(String(100), unique=True, nullable=False, index=True)

    # Workflow details
    name = Column(String(200), nullable=False)
    description = Column(Text, nullable=True)
    workflow_type = Column(
        String(100), nullable=False
    )  # sales, support, fulfillment, etc.

    # Orchestration
    orchestrating_agent_id = Column(
        UUID(as_uuid=True), ForeignKey("agents.id"), nullable=True
    )
    pattern = Column(
        String(50), default="sequential"
    )  # sequential, parallel, conditional, composite

    # State
    status = Column(
        String(50), default="created"
    )  # created, running, completed, failed, paused
    current_step = Column(Integer, default=0)
    total_steps = Column(Integer, default=0)

    # Input/Output
    input_data = deferred(Column(JSONB, default=dict))
    output_data = deferred(Column(JSONB, default=dict))
    context = Column(JSONB, default=dict)

    # Metrics
    start_time = Column(DateTime(timezone=True), nullable=True)
    end_time = Column(DateTime(timezone=True), nullable=True)
    duration_seconds = Column(Float, nullable=True)

    # Error handling
    error_count = Column(Integer, default=0)
    last_error = Column(Text, nullable=True)
    retry_count = Column(Integer, default=0)

    # Audit fields
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())

    # Relationships
    orchestrating_agent = relationship("Agent", back_populates="workflows")
    tasks = relationship(
        "WorkflowTask", back_populates="workflow", cascade="all, delete-orphan"
    )

    def __repr__(self):
        return (
            f"<Workflow(id={self.workflow_id}, name={self.name}, status={self.status})>"
        )


class WorkflowTask(Base):
    """Tasks within a workflow."""

    __tablename__ = "workflow_tasks"
    __table_args__ = (
        Index("idx_workflowtask_workflow", "workflow_id"),
        Index("idx_workflowtask_status", "status"),
        Index("idx_workflowtask_agent", "assigned_agent_id"),
        Index("idx_workflowtask_sequence", "workflow_id", "sequence_number"),
    )

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    workflow_id = Column(
        UUID(as_uuid=True),
        ForeignKey("workflows.id", ondelete="CASCADE"),
        nullable=False,
    )
    task_id = Column(String(100), nullable=False)

    # Task details
    name = Column(String(200), nullable=False)
    description = Column(Text, nullable=True)
    sequence_number = Column(Integer, nullable=False)

    # Assignment
    assigned_agent_id = Column(
        UUID(as_uuid=True), ForeignKey("agents.id"), nullable=True
    )
    agent_role = Column(String(100), nullable=True)  # sales, inventory, etc.

    # State
    status = Column(
        String(50), default="pending"
    )  # pending, running, completed, failed, skipped
    # List of task_ids this task depends on
    dependencies = Column(JSONB, default=list)

    # Input/Output
    input_data = Column(JSONB, default=dict)
    output_data = Column(JSONB, default=dict)
    result = Column(Text, nullable=True)

    # Timings
    started_at = Column(DateTime(timezone=True), nullable=True)
    completed_at = Column(DateTime(timezone=True), nullable=True)
    duration_seconds = Column(Float, nullable=True)

    # Error handling
    error_message = Column(Text, nullable=True)
    retry_count = Column(Integer, default=0)
    max_retries = Column(Integer, default=3)

    # Relationships
    workflow = relationship("Workflow", back_populates="tasks")
    assigned_agent = relationship("Agent", backref="tasks")

    def __repr__(self):
        return f"<WorkflowTask(task={self.task_id}, name={self.name}, status={self.status})>"


class KnowledgeDocument(Base):
    """Documents for RAG knowledge base."""

    __tablename__ = "knowledge_documents"
    __table_args__ = (
        Index("idx_knowledge_category", "category"),
        Index("idx_knowledge_tags", "tags"),
        Index("idx_knowledge_created", "created_at"),
        Index("idx_knowledge_vector", "embedding_vector"),  # For vector search
    )

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    document_id = Column(String(100), unique=True, nullable=False, index=True)

    # Document metadata
    title = Column(String(500), nullable=False)
    description = Column(Text, nullable=True)
    # product, policy, procedure, etc.
    category = Column(String(100), nullable=False)
    subcategory = Column(String(100), nullable=True)
    # pdf, html, markdown, etc.
    document_type = Column(String(50), nullable=False)

    # Content
    content = deferred(Column(Text, nullable=False))
    summary = Column(Text, nullable=True)
    keywords = Column(JSONB, default=list)
    tags = Column(JSONB, default=list)

    # Source
    source_url = Column(String(500), nullable=True)
    # website, manual, email, etc.
    source_type = Column(String(100), nullable=True)
    author = Column(String(200), nullable=True)

    # Vector embeddings
    embedding_model = Column(String(100), nullable=True)
    embedding_version = Column(String(50), nullable=True)
    embedding_vector = deferred(
        Column(JSONB, nullable=True)
    )  # Store as JSON for flexibility

    # Versioning
    version = Column(String(50), default="1.0")
    is_current = Column(Boolean, default=True)
    previous_version_id = Column(UUID(as_uuid=True), nullable=True)

    # Status
    # active, archived, deprecated
    status = Column(String(50), default="active")
    review_date = Column(DateTime(timezone=True), nullable=True)

    # Access control
    # public, internal, restricted
    access_level = Column(String(50), default="public")
    departments = Column(JSONB, default=list)  # Which departments can access

    # Audit fields
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())
    indexed_at = Column(DateTime(timezone=True), nullable=True)

    def __repr__(self):
        return f"<KnowledgeDocument(id={self.document_id}, title={self.title}, category={self.category})>"


class SystemLog(Base):
    """System logs for monitoring and debugging."""

    __tablename__ = "system_logs"
    __table_args__ = (
        Index("idx_log_level", "level"),
        Index("idx_log_timestamp", "timestamp"),
        Index("idx_log_component", "component"),
        Index("idx_log_correlation", "correlation_id"),
    )

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)

    # Log metadata
    # DEBUG, INFO, WARNING, ERROR, CRITICAL
    level = Column(String(20), nullable=False)
    component = Column(
        String(100), nullable=False
    )  # agent, orchestration, routing, etc.
    logger_name = Column(String(200), nullable=False)

    # Message
    message = Column(Text, nullable=False)
    exception = Column(Text, nullable=True)
    stack_trace = Column(Text, nullable=True)

    # Context
    correlation_id = Column(String(100), nullable=True)
    session_id = Column(String(100), nullable=True)
    agent_id = Column(String(100), nullable=True)
    user_id = Column(String(100), nullable=True)

    # Additional data
    extra_data = Column(JSONB, default=dict)

    # Timestamps
    timestamp = Column(DateTime(timezone=True), server_default=func.now())

    # Performance
    duration_ms = Column(Float, nullable=True)

    def __repr__(self):
        return f"<SystemLog(level={self.level}, component={self.component}, message={self.message[:100]}...)>"


# Association tables for many-to-many relationships
class QuoteProductAssociation(Base):
    """Association table for quotes and products."""

    __tablename__ = "quote_product_association"

    quote_id = Column(UUID(as_uuid=True), ForeignKey("quotes.id"), primary_key=True)
    product_id = Column(UUID(as_uuid=True), ForeignKey("products.id"), primary_key=True)
    added_at = Column(DateTime(timezone=True), server_default=func.now())


# Event listeners for automatic updates
@event.listens_for(Order, "before_insert")
def set_order_number(mapper, connection, target):
    """Generate order number before insert."""
    if not target.order_number:
        # Generate order number: BCP-YYYYMMDD-XXXXX
        from datetime import datetime

        date_part = datetime.now().strftime("%Y%m%d")
        random_part = uuid.uuid4().hex[:5].upper()
        target.order_number = f"BCP-{date_part}-{random_part}"


@event.listens_for(Quote, "before_insert")
def set_quote_number(mapper, connection, target):
    """Generate quote number before insert."""
    if not target.quote_number:
        # Generate quote number: Q-BCP-YYYYMMDD-XXXXX
        from datetime import datetime

        date_part = datetime.now().strftime("%Y%m%d")
        random_part = uuid.uuid4().hex[:5].upper()
        target.quote_number = f"Q-BCP-{date_part}-{random_part}"


@event.listens_for(Conversation, "before_insert")
def set_session_id(mapper, connection, target):
    """Generate session ID before insert."""
    if not target.session_id:
        target.session_id = f"conv-{uuid.uuid4().hex[:16]}"


# You may want to move this to your config or a separate db.py file
DATABASE_URL = "postgresql+asyncpg://user:password@localhost:5432/beavers_choice"
engine = create_async_engine(DATABASE_URL, echo=True)

# Database initialization function


async def init_db():
    """Initialize database tables."""
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    logger.info("Database tables created successfully")


class Subscription(Base):
    """Customer subscriptions."""

    __tablename__ = "subscriptions"
    __table_args__ = (
        Index("idx_subscription_customer", "customer_id"),
        Index("idx_subscription_status", "status"),
        Index("idx_subscription_start_date", "start_date"),
        UniqueConstraint("subscription_id", name="uq_subscription_id"),
    )

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    subscription_id = Column(String(100), unique=True, nullable=False)

    # Customer info
    customer_id = Column(UUID(as_uuid=True), ForeignKey("customers.id"), nullable=False)

    # Subscription details
    plan_name = Column(String(200), nullable=False)
    plan_type = Column(String(100), nullable=True)  # monthly, annual, etc.
    status = Column(String(50), default="active")  # active, paused, cancelled, expired

    # Billing cycle
    start_date = Column(DateTime(timezone=True), nullable=False)
    end_date = Column(DateTime(timezone=True), nullable=True)
    renewal_date = Column(DateTime(timezone=True), nullable=True)

    # Pricing
    recurring_amount = Column(Numeric(12, 2), nullable=False)
    currency = Column(String(3), default="USD")
    billing_cycle = Column(String(50), default="monthly")  # monthly, annual

    # Metrics
    total_billed = Column(Numeric(12, 2), default=0)
    last_billed_date = Column(DateTime(timezone=True), nullable=True)

    # Audit fields
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())

    # Relationships
    customer = relationship("Customer", backref="subscriptions")

    def __repr__(self):
        return f"<Subscription(id={self.subscription_id}, customer={self.customer_id}, status={self.status})>"


class CreditAssessment(Base):
    """Customer credit assessments."""

    __tablename__ = "credit_assessments"
    __table_args__ = (
        Index("idx_credit_customer", "customer_id"),
        Index("idx_credit_status", "status"),
        Index("idx_credit_date", "assessment_date"),
        UniqueConstraint("assessment_id", name="uq_assessment_id"),
    )

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    assessment_id = Column(String(100), unique=True, nullable=False)

    # Customer info
    customer_id = Column(UUID(as_uuid=True), ForeignKey("customers.id"), nullable=False)

    # Assessment details
    assessment_date = Column(DateTime(timezone=True), nullable=False)
    assessed_by_agent_id = Column(
        UUID(as_uuid=True), ForeignKey("agents.id"), nullable=True
    )
    status = Column(
        String(50),
        default="pending"
        # pending, completed, failed, etc.
    )
    credit_score = Column(Integer, nullable=True)
    credit_limit = Column(Numeric(12, 2), nullable=True)

    # Audit fields
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())

    # Relationships
    customer = relationship("Customer", backref="credit_assessments")
    agent = relationship("Agent", backref="credit_assessments")

    def __repr__(self):
        return f"<CreditAssessment(id={self.assessment_id}, customer={self.customer_id}, status={self.status})>"


class CreditLimitReview(Base):
    """Customer credit limit reviews."""

    __tablename__ = "credit_limit_reviews"
    __table_args__ = (
        Index("idx_creditlimit_customer", "customer_id"),
        Index("idx_creditlimit_status", "status"),
        Index("idx_creditlimit_date", "review_date"),
        UniqueConstraint("review_id", name="uq_review_id"),
    )

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    review_id = Column(String(100), unique=True, nullable=False)

    # Customer info
    customer_id = Column(UUID(as_uuid=True), ForeignKey("customers.id"), nullable=False)

    # Review details
    review_date = Column(DateTime(timezone=True), nullable=False)
    reviewed_by_agent_id = Column(
        UUID(as_uuid=True), ForeignKey("agents.id"), nullable=True
    )
    status = Column(
        String(50),
        default="pending"
        # pending, approved, denied, etc.
    )
    previous_credit_limit = Column(Numeric(12, 2), nullable=True)
    proposed_credit_limit = Column(Numeric(12, 2), nullable=True)
    final_credit_limit = Column(Numeric(12, 2), nullable=True)

    # Audit fields
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())

    # Relationships
    customer = relationship("Customer", backref="credit_limit_reviews")
    agent = relationship("Agent", backref="credit_limit_reviews")

    def __repr__(self):
        return f"<CreditLimitReview(id={self.review_id}, customer={self.customer_id}, status={self.status})>"


class CollectionRecord(Base):
    """Customer collection records."""

    __tablename__ = "collection_records"
    __table_args__ = (
        Index("idx_collection_customer", "customer_id"),
        Index("idx_collection_status", "status"),
        Index("idx_collection_date", "collection_date"),
        UniqueConstraint("record_id", name="uq_record_id"),
    )

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    record_id = Column(String(100), unique=True, nullable=False)

    # Customer info
    customer_id = Column(UUID(as_uuid=True), ForeignKey("customers.id"), nullable=False)

    # Collection details
    collection_date = Column(DateTime(timezone=True), nullable=False)
    collected_by_agent_id = Column(
        UUID(as_uuid=True), ForeignKey("agents.id"), nullable=True
    )
    amount_collected = Column(Numeric(12, 2), nullable=False)
    status = Column(
        String(50),
        default="pending"
        # pending, completed, failed, etc.
    )
    notes = Column(Text, nullable=True)

    # Audit fields
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())

    # Relationships
    customer = relationship("Customer", backref="collection_records")
    agent = relationship("Agent", backref="collection_records")

    def __repr__(self):
        return f"<CollectionRecord(id={self.record_id}, customer={self.customer_id}, amount={self.amount_collected})>"


class RiskReport(Base):
    """Customer risk reports."""

    __tablename__ = "risk_reports"
    __table_args__ = (
        Index("idx_riskreport_customer", "customer_id"),
        Index("idx_riskreport_status", "status"),
        Index("idx_riskreport_date", "report_date"),
        UniqueConstraint("report_id", name="uq_report_id"),
    )

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    report_id = Column(String(100), unique=True, nullable=False)

    # Customer info
    customer_id = Column(UUID(as_uuid=True), ForeignKey("customers.id"), nullable=False)

    # Report details
    report_date = Column(DateTime(timezone=True), nullable=False)
    generated_by_agent_id = Column(
        UUID(as_uuid=True), ForeignKey("agents.id"), nullable=True
    )
    risk_level = Column(String(50), nullable=True)  # low, medium, high
    findings = Column(Text, nullable=True)
    recommendations = Column(Text, nullable=True)
    status = Column(
        String(50),
        default="draft"
        # draft, finalized, reviewed, etc.
    )

    # Audit fields
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())

    # Relationships
    customer = relationship("Customer", backref="risk_reports")
    agent = relationship("Agent", backref="risk_reports")

    def __repr__(self):
        return f"<RiskReport(id={self.report_id}, customer={self.customer_id}, risk_level={self.risk_level})>"


# Compliance Models


class ComplianceRule(Base):
    """Compliance rules and regulations"""

    __tablename__ = "compliance_rules"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    rule_code = Column(String(100), unique=True, nullable=False, index=True)
    name = Column(String(200), nullable=False)
    description = Column(Text)

    # Rule details
    compliance_type = Column(SQLEnum(ComplianceType), nullable=False)
    region = Column(SQLEnum(Region), nullable=False)
    country = Column(String(100))

    # Requirements
    requirements = Column(JSON, nullable=False)  # Structured requirements
    # ["product", "customer", "order", "shipment"]
    applies_to = Column(JSON, nullable=False)

    # Severity and enforcement
    severity = Column(SQLEnum(SeverityLevel), default=SeverityLevel.MEDIUM)
    is_mandatory = Column(Boolean, default=True)
    penalty_amount = Column(Numeric(12, 2))
    penalty_description = Column(Text)

    # Validity
    effective_date = Column(DateTime, nullable=False)
    expiry_date = Column(DateTime)
    is_active = Column(Boolean, default=True)

    # Metadata
    source = Column(String(200))  # e.g., "EU Regulation 2023/1234"
    reference_url = Column(String(500))
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))
    updated_at = Column(
        DateTime,
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
    )

    # Relationships
    compliance_records = relationship("ComplianceRecord", back_populates="rule")

    __table_args__ = (
        Index("idx_compliance_rule_type", "compliance_type"),
        Index("idx_compliance_rule_region", "region"),
        Index("idx_compliance_rule_active", "is_active"),
        Index("idx_compliance_rule_applies", "applies_to", postgresql_using="gin"),
    )


class ComplianceRecord(Base):
    """Records of compliance checks and results"""

    __tablename__ = "compliance_records"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    record_number = Column(String(50), unique=True, nullable=False, index=True)

    # What is being checked
    # "product", "customer", "order", "shipment"
    entity_type = Column(String(50), nullable=False)
    entity_id = Column(UUID(as_uuid=True), nullable=False, index=True)

    # Rule being checked
    rule_id = Column(
        UUID(as_uuid=True), ForeignKey("compliance_rules.id"), nullable=False
    )

    # Check details
    check_date = Column(
        DateTime, default=lambda: datetime.now(timezone.utc), nullable=False
    )
    performed_by = Column(String(100))  # Agent ID or system
    status = Column(SQLEnum(ComplianceStatus), default=ComplianceStatus.PENDING)

    # Results
    is_compliant = Column(Boolean)
    violations_found = Column(JSON, default=list)
    evidence_documents = Column(JSON, default=list)  # List of document IDs
    notes = Column(Text)

    # Remediation
    remediation_required = Column(Boolean, default=False)
    remediation_plan = Column(Text)
    remediation_deadline = Column(DateTime)
    remediation_completed = Column(Boolean, default=False)

    # Metadata
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))
    updated_at = Column(
        DateTime,
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
    )

    # Relationships
    rule = relationship("ComplianceRule", back_populates="compliance_records")

    __table_args__ = (
        UniqueConstraint(
            "entity_type", "entity_id", "rule_id", name="uq_compliance_check"
        ),
        Index("idx_compliance_record_entity", "entity_type", "entity_id"),
        Index("idx_compliance_record_status", "status"),
        Index("idx_compliance_record_compliant", "is_compliant"),
        Index("idx_compliance_record_date", "check_date"),
    )


class ProductCompliance(Base):
    """Product-specific compliance information"""

    __tablename__ = "product_compliance"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    product_id = Column(UUID(as_uuid=True), ForeignKey("products.id"), nullable=False)

    # Certifications
    certifications = Column(JSON, default=list)
    certification_expiry_dates = Column(JSON, default=dict)  # {cert_id: expiry_date}

    # Testing
    last_test_date = Column(DateTime)
    test_results = Column(JSON, default=dict)
    next_test_date = Column(DateTime)

    # Quality standards
    meets_iso_standards = Column(Boolean, default=False)
    iso_certifications = Column(JSON, default=list)

    # Environmental compliance
    recycled_content_percentage = Column(Numeric(5, 2))
    is_biodegradable = Column(Boolean)
    carbon_footprint_kg = Column(Numeric(10, 2))

    # Safety compliance
    safety_data_sheet_url = Column(String(500))
    hazard_classifications = Column(JSON, default=list)

    # Metadata
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))
    updated_at = Column(
        DateTime,
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
    )

    # Relationships
    product = relationship("Product", back_populates="compliance_records")

    __table_args__ = (
        UniqueConstraint("product_id", name="uq_product_compliance"),
        Index("idx_product_compliance_product", "product_id"),
    )


class CustomerCompliance(Base):
    """Customer-specific compliance information"""

    __tablename__ = "customer_compliance"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    customer_id = Column(UUID(as_uuid=True), ForeignKey("customers.id"), nullable=False)

    # Verification
    identity_verified = Column(Boolean, default=False)
    business_verified = Column(Boolean, default=False)
    verification_date = Column(DateTime)
    verification_method = Column(String(100))

    # Legal compliance
    has_pending_litigation = Column(Boolean, default=False)
    litigation_details = Column(Text)
    is_sanctioned = Column(Boolean, default=False)
    sanction_details = Column(Text)

    # Trade compliance
    export_license_valid = Column(Boolean, default=False)
    export_license_expiry = Column(DateTime)
    restricted_trade_countries = Column(JSON, default=list)

    # Data privacy
    gdpr_compliant = Column(Boolean, default=False)
    data_processing_agreement = Column(Boolean, default=False)

    # Payment compliance
    credit_check_passed = Column(Boolean, default=False)
    credit_check_date = Column(DateTime)
    payment_terms_compliance = Column(JSON, default=dict)

    # Metadata
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))
    updated_at = Column(
        DateTime,
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
    )

    # Relationships
    customer = relationship("Customer", back_populates="compliance_records")

    __table_args__ = (
        UniqueConstraint("customer_id", name="uq_customer_compliance"),
        Index("idx_customer_compliance_customer", "customer_id"),
        Index(
            "idx_customer_compliance_verified", "identity_verified", "business_verified"
        ),
    )


class OrderCompliance(Base):
    """Order-specific compliance information"""

    __tablename__ = "order_compliance"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    order_id = Column(UUID(as_uuid=True), ForeignKey("orders.id"), nullable=False)

    # Export compliance
    export_declaration_completed = Column(Boolean, default=False)
    export_declaration_number = Column(String(100))
    customs_code = Column(String(50))
    harmonized_system_code = Column(String(20))

    # Documentation
    commercial_invoice_generated = Column(Boolean, default=False)
    packing_list_generated = Column(Boolean, default=False)
    certificate_of_origin = Column(Boolean, default=False)
    insurance_certificate = Column(Boolean, default=False)

    # Regulatory checks
    embargo_check_passed = Column(Boolean, default=False)
    denied_party_check_passed = Column(Boolean, default=False)
    anti_money_laundering_check = Column(Boolean, default=False)

    # Shipping compliance
    dangerous_goods_declaration = Column(Boolean, default=False)
    weight_verification = Column(Boolean, default=False)
    dimension_verification = Column(Boolean, default=False)

    # Metadata
    compliance_officer = Column(String(100))
    reviewed_at = Column(DateTime)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))
    updated_at = Column(
        DateTime,
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
    )

    # Relationships
    order = relationship("Order", back_populates="compliance_records")

    __table_args__ = (
        UniqueConstraint("order_id", name="uq_order_compliance"),
        Index("idx_order_compliance_order", "order_id"),
        Index("idx_order_compliance_export", "export_declaration_completed"),
    )


class ComplianceAuditLog(Base):
    """Audit log for compliance actions"""

    __tablename__ = "compliance_audit_log"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)

    # Action details
    # check, approve, reject, escalate, etc.
    action_type = Column(String(100), nullable=False)
    entity_type = Column(String(50), nullable=False)
    entity_id = Column(UUID(as_uuid=True), nullable=False)

    # Who performed the action
    performed_by = Column(String(100), nullable=False)  # Agent ID or system
    performed_by_role = Column(String(100))

    # Details
    description = Column(Text, nullable=False)
    previous_state = Column(JSON)
    new_state = Column(JSON)
    changes = Column(JSON)

    # Metadata
    ip_address = Column(String(50))
    user_agent = Column(String(500))
    timestamp = Column(
        DateTime, default=lambda: datetime.now(timezone.utc), nullable=False
    )

    __table_args__ = (
        Index("idx_audit_entity", "entity_type", "entity_id"),
        Index("idx_audit_action", "action_type"),
        Index("idx_audit_performer", "performed_by"),
        Index("idx_audit_timestamp", "timestamp"),
    )


class ComplianceDocument(Base):
    """Compliance-related documents"""

    __tablename__ = "compliance_documents"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    document_number = Column(String(100), unique=True, nullable=False, index=True)

    # Document details
    name = Column(String(200), nullable=False)
    # certificate, license, declaration, etc.
    document_type = Column(String(100), nullable=False)
    description = Column(Text)

    # What this document is for
    entity_type = Column(String(50))
    entity_id = Column(UUID(as_uuid=True))

    # File information
    file_path = Column(String(500))
    file_url = Column(String(500))
    file_size_bytes = Column(Integer)
    mime_type = Column(String(100))

    # Validity
    issue_date = Column(DateTime)
    expiry_date = Column(DateTime)
    is_valid = Column(Boolean, default=True)

    # Verification
    verified_by = Column(String(100))
    verification_date = Column(DateTime)
    verification_status = Column(String(50), default="pending")

    # Metadata
    tags = Column(JSON, default=list)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))
    updated_at = Column(
        DateTime,
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
    )

    __table_args__ = (
        Index("idx_document_entity", "entity_type", "entity_id"),
        Index("idx_document_type", "document_type"),
        Index("idx_document_valid", "is_valid"),
        Index("idx_document_expiry", "expiry_date"),
    )


class ComplianceReport(Base):
    """Compliance reports"""

    __tablename__ = "compliance_reports"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    report_number = Column(String(100), unique=True, nullable=False, index=True)

    # Report details
    title = Column(String(200), nullable=False)
    description = Column(Text)
    generated_by = Column(String(100))  # Agent ID or system
    generation_date = Column(
        DateTime, default=lambda: datetime.now(timezone.utc), nullable=False
    )

    # Scope
    entity_type = Column(String(50))
    entity_id = Column(UUID(as_uuid=True))

    # Findings
    summary = Column(Text)
    findings = Column(JSON, default=list)
    recommendations = Column(JSON, default=list)

    # Metadata
    status = Column(String(50), default="draft")  # draft, finalized, reviewed
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))
    updated_at = Column(
        DateTime,
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
    )

    __table_args__ = (
        Index("idx_report_entity", "entity_type", "entity_id"),
        Index("idx_report_status", "status"),
        Index("idx_report_generation_date", "generation_date"),
    )


class Fulfillment(Base):
    """
    Fulfillment order tracking.
    Represents the physical fulfillment of sales orders.
    """

    __tablename__ = "fulfillments"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    order_id = Column(
        UUID(as_uuid=True), ForeignKey("orders.id"), nullable=False, index=True
    )
    sales_agent_id = Column(String(100), nullable=True, index=True)
    customer_id = Column(
        UUID(as_uuid=True), ForeignKey("customers.id"), nullable=False, index=True
    )

    # Status tracking
    status = Column(
        SQLEnum(FulfillmentStatus), default=FulfillmentStatus.PENDING, nullable=False
    )
    previous_status = Column(SQLEnum(FulfillmentStatus), nullable=True)
    status_changed_at = Column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc)
    )

    # Shipping details
    shipping_method = Column(SQLEnum(ShippingMethod), nullable=False)
    shipping_address = Column(JSON, nullable=False)  # Store as JSON
    shipping_carrier = Column(String(100))
    tracking_number = Column(String(100), index=True)
    estimated_delivery = Column(DateTime)
    actual_delivery = Column(DateTime)

    # Warehouse details
    warehouse_id = Column(String(50), nullable=False, index=True)
    warehouse_location = Column(String(100))
    picker_id = Column(String(100))
    packer_id = Column(String(100))

    # Timing
    created_at = Column(
        DateTime, default=lambda: datetime.now(timezone.utc), nullable=False
    )
    processing_started_at = Column(DateTime)
    picking_started_at = Column(DateTime)
    packing_started_at = Column(DateTime)
    shipped_at = Column(DateTime)
    completed_at = Column(DateTime)

    # Financial
    shipping_cost = Column(Numeric(10, 2))
    handling_cost = Column(Numeric(10, 2))
    insurance_cost = Column(Numeric(10, 2))
    total_fulfillment_cost = Column(Numeric(10, 2))

    # Additional info
    notes = Column(Text)
    special_instructions = Column(Text)
    priority = Column(Integer, default=1)  # 1-5, 5 being highest
    is_rush_order = Column(Boolean, default=False)
    requires_signature = Column(Boolean, default=False)

    # Relationships
    order = relationship("Order", back_populates="fulfillment")
    customer = relationship("Customer")
    items = relationship(
        "FulfillmentItem", back_populates="fulfillment", cascade="all, delete-orphan"
    )
    events = relationship(
        "FulfillmentEvent", back_populates="fulfillment", cascade="all, delete-orphan"
    )

    # Indexes
    __table_args__ = (
        Index("idx_fulfillment_status", "status"),
        Index("idx_fulfillment_created", "created_at"),
        Index("idx_fulfillment_warehouse_status", "warehouse_id", "status"),
        Index("idx_fulfillment_customer_status", "customer_id", "status"),
        CheckConstraint("priority BETWEEN 1 AND 5", name="check_priority_range"),
    )

    def __repr__(self):
        return f"<Fulfillment(id={self.id}, order_id={self.order_id}, status={self.status})>"


class FulfillmentItem(Base):
    """
    Individual items within a fulfillment.
    """

    __tablename__ = "fulfillment_items"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    fulfillment_id = Column(
        UUID(as_uuid=True), ForeignKey("fulfillments.id"), nullable=False, index=True
    )
    product_id = Column(
        UUID(as_uuid=True), ForeignKey("products.id"), nullable=False, index=True
    )
    order_item_id = Column(
        UUID(as_uuid=True), ForeignKey("order_items.id"), nullable=True
    )

    # Quantity tracking
    quantity_ordered = Column(Integer, nullable=False)
    quantity_shipped = Column(Integer, default=0)
    quantity_backordered = Column(Integer, default=0)

    # Product details snapshot
    product_name = Column(String(200), nullable=False)
    product_sku = Column(String(100), nullable=False)
    unit_price = Column(Numeric(10, 2), nullable=False)

    # Warehouse details
    warehouse_location = Column(String(100))
    bin_location = Column(String(50))
    is_picked = Column(Boolean, default=False)
    picked_at = Column(DateTime)
    picker_id = Column(String(100))

    # Packing details
    package_id = Column(String(100))
    weight = Column(Numeric(10, 3))  # in kg
    dimensions = Column(JSON)  # {length, width, height, unit}

    # Relationships
    fulfillment = relationship("Fulfillment", back_populates="items")
    product = relationship("Product")

    # Indexes
    __table_args__ = (
        Index("idx_fulfillment_item_product", "fulfillment_id", "product_id"),
        Index("idx_fulfillment_item_picked", "fulfillment_id", "is_picked"),
        UniqueConstraint("fulfillment_id", "product_id", name="uq_fulfillment_product"),
        CheckConstraint(
            "quantity_shipped <= quantity_ordered", name="check_quantity_shipped"
        ),
        CheckConstraint("quantity_backordered >= 0", name="check_quantity_backordered"),
    )

    def __repr__(self):
        return f"<FulfillmentItem(id={self.id}, product={self.product_sku}, quantity={self.quantity_ordered})>"


class FulfillmentEvent(Base):
    """
    Audit trail for fulfillment status changes and events.
    """

    __tablename__ = "fulfillment_events"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    fulfillment_id = Column(
        UUID(as_uuid=True), ForeignKey("fulfillments.id"), nullable=False, index=True
    )

    # Event details
    event_type = Column(
        String(100), nullable=False
    )  # status_change, note, exception, etc.
    event_subtype = Column(String(100))

    # Status change tracking
    from_status = Column(SQLEnum(FulfillmentStatus))
    to_status = Column(SQLEnum(FulfillmentStatus))

    # Event data
    description = Column(Text, nullable=False)
    event_metadata = Column(JSON)  # Additional event data

    # Actor tracking
    actor_type = Column(String(50))  # system, agent, customer, admin
    actor_id = Column(String(100))

    # Timing
    created_at = Column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )

    # Relationships
    fulfillment = relationship("Fulfillment", back_populates="events")

    # Indexes
    __table_args__ = (
        Index("idx_fulfillment_event_fulfillment", "fulfillment_id", "created_at"),
        Index("idx_fulfillment_event_type", "event_type", "created_at"),
        Index("idx_fulfillment_event_actor", "actor_type", "actor_id"),
    )

    def __repr__(self):
        return f"<FulfillmentEvent(id={self.id}, fulfillment={self.fulfillment_id}, type={self.event_type})>"


class Warehouse(Base):
    """
    Warehouse locations and capacities.
    """

    __tablename__ = "warehouses"

    id = Column(String(50), primary_key=True)
    name = Column(String(200), nullable=False)
    location = Column(String(200))

    # Contact info
    manager = Column(String(200))
    phone = Column(String(50))
    email = Column(String(200))

    # Capacity
    total_capacity = Column(Numeric(12, 2))  # in cubic meters
    used_capacity = Column(Numeric(12, 2))

    # Operational info
    operating_hours = Column(JSON)
    is_active = Column(Boolean, default=True)

    # Relationships
    fulfillments = relationship("Fulfillment", backref="warehouse_ref")
    outgoing_shipments = relationship(
        "LogisticsShipment", back_populates="origin_warehouse"
    )
    inventory_locations = relationship("InventoryLocation", back_populates="warehouse")

    def __repr__(self):
        return f"<Warehouse(id={self.id}, name={self.name})>"


class InventoryTransaction(Base):
    """
    Inventory movement tracking.
    """

    __tablename__ = "inventory_transactions"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    product_id = Column(
        UUID(as_uuid=True), ForeignKey("products.id"), nullable=False, index=True
    )
    warehouse_id = Column(
        String(50), ForeignKey("warehouses.id"), nullable=False, index=True
    )

    # Transaction details
    transaction_type = Column(
        String(50), nullable=False
    )  # receipt, shipment, adjustment, etc.
    quantity = Column(Integer, nullable=False)

    # Reference to related documents
    reference_type = Column(String(50))  # fulfillment, purchase_order, adjustment, etc.
    reference_id = Column(UUID(as_uuid=True))

    # Timing
    transaction_date = Column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )

    # Actor
    actor_id = Column(String(100))

    # Relationships
    product = relationship("Product")
    warehouse = relationship("Warehouse")

    def __repr__(self):
        return f"<InventoryTransaction(id={self.id}, product={self.product_id}, type={self.transaction_type})>"


class LogisticsShipment(Base):
    """Logistics Shipment Model"""

    __tablename__ = "logistics_shipments"

    shipment_id = Column(String(50), primary_key=True, index=True)
    tracking_number = Column(String(100), unique=True, index=True, nullable=False)
    order_id = Column(
        String(50), ForeignKey("orders.order_id"), index=True, nullable=False
    )
    origin_warehouse_id = Column(
        String(50), ForeignKey("warehouses.warehouse_id"), nullable=False
    )
    destination_address = Column(
        JSON, nullable=False
    )  # {street, city, state, postal_code, country}
    carrier_id = Column(
        String(50), ForeignKey("logistics_carriers.carrier_id"), nullable=False
    )
    schedule_id = Column(
        String(50), ForeignKey("delivery_schedules.schedule_id"), nullable=True
    )
    shipment_date = Column(DateTime, nullable=False)
    estimated_delivery = Column(DateTime, nullable=False)
    actual_delivery = Column(DateTime, nullable=True)
    status = Column(String(50), nullable=False, default="processing")
    priority = Column(String(20), nullable=False, default="standard")
    package_details = Column(
        JSON, nullable=False
    )  # {weight_kg, length_cm, width_cm, height_cm, items}
    insurance_amount = Column(Numeric(10, 2), nullable=True)
    special_instructions = Column(Text, nullable=True)
    created_at = Column(DateTime, server_default=func.now(), nullable=False)
    updated_at = Column(
        DateTime, server_default=func.now(), onupdate=func.now(), nullable=False
    )

    # Relationships
    carrier = relationship("LogisticsCarrier", back_populates="shipments")
    tracking_history = relationship(
        "ShipmentTracking", back_populates="shipment", cascade="all, delete-orphan"
    )
    order = relationship("Order", back_populates="shipments")
    origin_warehouse = relationship("Warehouse", back_populates="outgoing_shipments")
    schedule = relationship("DeliverySchedule", back_populates="shipments")
    costs = relationship(
        "TransportationCost", back_populates="shipment", cascade="all, delete-orphan"
    )


class LogisticsCarrier(Base):
    """Logistics Carrier Model"""

    __tablename__ = "logistics_carriers"

    carrier_id = Column(String(50), primary_key=True, index=True)
    name = Column(String(200), nullable=False, index=True)
    carrier_type = Column(
        String(50), nullable=False
    )  # ground, air, sea, rail, express, local
    contact_info = Column(
        JSON, nullable=False
    )  # {phone, email, address, contact_person}
    service_levels = Column(
        JSON, nullable=False
    )  # ["standard", "expedited", "overnight"]
    coverage_areas = Column(JSON, nullable=False)  # ["US", "Canada", "Europe"]
    pricing_model = Column(
        JSON, nullable=False
    )  # {base_rate, per_kg_rate, fuel_surcharge_percent}
    reliability_score = Column(Float, nullable=True)  # 0-1 scale
    is_active = Column(Boolean, default=True, nullable=False)
    contract_expiry = Column(DateTime, nullable=True)
    created_at = Column(DateTime, server_default=func.now(), nullable=False)
    updated_at = Column(
        DateTime, server_default=func.now(), onupdate=func.now(), nullable=False
    )

    # Relationships
    shipments = relationship("LogisticsShipment", back_populates="carrier")
    routes = relationship("DeliveryRoute", back_populates="primary_carrier")
    schedules = relationship("DeliverySchedule", back_populates="carrier")
    costs = relationship(
        "TransportationCost", back_populates="carrier", cascade="all, delete-orphan"
    )


class DeliveryRoute(Base):
    """Delivery Route Model"""

    __tablename__ = "delivery_routes"

    route_id = Column(String(50), primary_key=True, index=True)
    route_name = Column(String(200), nullable=False, index=True)
    origin_warehouse_id = Column(
        String(50), ForeignKey("warehouses.warehouse_id"), nullable=False
    )
    destination_region = Column(String(200), nullable=False)
    distance_km = Column(Float, nullable=False)
    estimated_duration_hours = Column(Float, nullable=False)
    primary_carrier_id = Column(
        String(50), ForeignKey("logistics_carriers.carrier_id"), nullable=False
    )
    alternate_carrier_ids = Column(JSON, nullable=True)  # List of carrier IDs
    is_active = Column(Boolean, default=True, nullable=False)
    route_details = Column(JSON, nullable=True)  # {waypoints, restrictions, notes}
    created_at = Column(DateTime, server_default=func.now(), nullable=False)
    updated_at = Column(
        DateTime, server_default=func.now(), onupdate=func.now(), nullable=False
    )

    # Relationships
    primary_carrier = relationship("LogisticsCarrier", back_populates="routes")
    schedules = relationship(
        "DeliverySchedule", back_populates="route", cascade="all, delete-orphan"
    )


class DeliverySchedule(Base):
    """Delivery Schedule Model"""

    __tablename__ = "delivery_schedules"

    schedule_id = Column(String(50), primary_key=True, index=True)
    route_id = Column(
        String(50), ForeignKey("delivery_routes.route_id"), nullable=False
    )
    departure_time = Column(DateTime, nullable=False)
    estimated_arrival = Column(DateTime, nullable=False)
    actual_arrival = Column(DateTime, nullable=True)
    carrier_id = Column(
        String(50), ForeignKey("logistics_carriers.carrier_id"), nullable=False
    )
    capacity_kg = Column(Float, nullable=False)
    available_space_kg = Column(Float, nullable=False)
    vehicle_details = Column(
        JSON, nullable=True
    )  # {vehicle_type, license_plate, driver_info}
    status = Column(
        String(50), nullable=False, default="scheduled"
    )  # scheduled, departed, arrived, cancelled
    created_at = Column(DateTime, server_default=func.now(), nullable=False)
    updated_at = Column(
        DateTime, server_default=func.now(), onupdate=func.now(), nullable=False
    )

    # Relationships
    route = relationship("DeliveryRoute", back_populates="schedules")
    carrier = relationship("LogisticsCarrier", back_populates="schedules")
    shipments = relationship("LogisticsShipment", back_populates="schedule")


class TransportationCost(Base):
    """Transportation Cost Model"""

    __tablename__ = "transportation_costs"

    cost_id = Column(String(50), primary_key=True, index=True)
    shipment_id = Column(
        String(50), ForeignKey("logistics_shipments.shipment_id"), nullable=False
    )
    carrier_id = Column(
        String(50), ForeignKey("logistics_carriers.carrier_id"), nullable=False
    )
    base_cost = Column(Numeric(10, 2), nullable=False)
    fuel_surcharge = Column(Numeric(10, 2), nullable=False)
    accessorial_charges = Column(Numeric(10, 2), nullable=False)  # Additional charges
    total_cost = Column(Numeric(10, 2), nullable=False)
    invoice_number = Column(String(100), nullable=True)
    payment_status = Column(
        String(50), nullable=False, default="pending"
    )  # pending, paid, disputed
    recorded_at = Column(DateTime, server_default=func.now(), nullable=False)
    updated_at = Column(
        DateTime, server_default=func.now(), onupdate=func.now(), nullable=False
    )

    # Relationships
    shipment = relationship("LogisticsShipment", back_populates="costs")
    carrier = relationship("LogisticsCarrier", back_populates="costs")


class ShipmentTracking(Base):
    """Shipment Tracking History Model"""

    __tablename__ = "shipment_tracking"

    tracking_id = Column(String(50), primary_key=True, index=True)
    shipment_id = Column(
        String(50), ForeignKey("logistics_shipments.shipment_id"), nullable=False
    )
    status = Column(String(50), nullable=False)
    location = Column(String(200), nullable=True)
    description = Column(Text, nullable=True)
    timestamp = Column(DateTime, server_default=func.now(), nullable=False)
    created_at = Column(DateTime, server_default=func.now(), nullable=False)

    # Relationships
    shipment = relationship("LogisticsShipment", back_populates="tracking_history")


class MarketResearchEntry(Base):
    """Market research database model"""

    __tablename__ = "market_research_entries"

    id = Column(Integer, primary_key=True, index=True)
    title = Column(String(500), nullable=False)
    content = Column(Text, nullable=False)
    category = Column(String(100), nullable=False, index=True)  # ResearchCategory enum
    source = Column(String(100), nullable=False, index=True)  # ResearchSource enum
    tags = Column(JSON, default=list)  # List of tags
    event_metadata = Column(JSON, default=dict)  # Additional metadata
    confidence_score = Column(Float, default=1.0)  # 0.0 to 1.0
    valid_until = Column(DateTime, nullable=True)  # When this research expires
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))
    last_updated = Column(
        DateTime,
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
    )
    deleted_at = Column(DateTime, nullable=True)  # Soft delete

    def __repr__(self):
        return f"<MarketResearchEntry(id={self.id}, title='{self.title}', category='{self.category}')>"


class PricingRule(Base):
    """Pricing rules for products"""

    __tablename__ = "pricing_rules"

    id = Column(String, primary_key=True)
    name = Column(String, nullable=False)
    rule_type = Column(
        String, nullable=False
    )  # volume, customer_tier, seasonal, promotional
    product_id = Column(String, ForeignKey("products.id"))
    customer_tier_id = Column(String, ForeignKey("customer_tiers.id"))
    min_quantity = Column(Integer)
    max_quantity = Column(Integer)
    discount_percentage = Column(Numeric(5, 2))  # 0-100%
    discount_amount = Column(Numeric(10, 2))
    valid_from = Column(Date)
    valid_to = Column(Date)
    priority = Column(Integer, default=1)  # Higher = applied later
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))
    updated_at = Column(
        DateTime,
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
    )

    # Relationships
    product = relationship("Product", back_populates="pricing_rules")
    customer_tier = relationship("CustomerTierTable", back_populates="pricing_rules")


class CustomerTierTable(Base):
    """Customer tier definitions"""

    __tablename__ = "customer_tiers"

    id = Column(String, primary_key=True)
    name = Column(String, nullable=False)
    description = Column(Text)
    min_annual_spend = Column(Numeric(12, 2))
    discount_rate = Column(Numeric(5, 2))  # Base discount for tier
    benefits = Column(JSON)  # JSON list of benefits
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))

    # Relationships
    pricing_rules = relationship("PricingRule", back_populates="customer_tier")
    customers = relationship("Customer", back_populates="tier")


# Discount models
class Discount(Base):
    """Discount codes and promotions"""

    __tablename__ = "discounts"

    id = Column(String, primary_key=True)
    code = Column(String, unique=True, nullable=False)
    discount_type = Column(
        String, nullable=False
    )  # percentage, fixed_amount, free_shipping
    discount_value = Column(Numeric(10, 2), nullable=False)
    valid_from = Column(Date, nullable=False)
    valid_to = Column(Date, nullable=False)
    max_uses = Column(Integer)
    current_uses = Column(Integer, default=0)
    min_purchase_amount = Column(Numeric(10, 2))
    applicable_product_ids = Column(JSON)  # List of product IDs
    applicable_customer_tiers = Column(JSON)  # List of customer tier IDs
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))
    updated_at = Column(
        DateTime,
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
    )


# Models
class Employee(Base):
    """
    Employee model representing company staff who interact with or manage agents.
    """

    __tablename__ = "employees"

    id = Column(Integer, primary_key=True, autoincrement=True)
    employee_id = Column(String(50), unique=True, nullable=False, index=True)
    first_name = Column(String(100), nullable=False)
    last_name = Column(String(100), nullable=False)
    email = Column(String(255), unique=True, nullable=False)
    phone = Column(String(20))
    department = Column(SQLEnum(Department), nullable=False)
    role = Column(SQLEnum(EmployeeRole), nullable=False)
    hire_date = Column(DateTime, nullable=False)
    termination_date = Column(DateTime, nullable=True)
    is_active = Column(Boolean, default=True, nullable=False)

    # Manager relationship
    manager_id = Column(Integer, ForeignKey("employees.id"), nullable=True)
    manager = relationship("Employee", remote_side=[id], backref="subordinates")

    # Agent assignments
    assigned_agents = relationship("AgentAssignment", back_populates="employee")

    # Performance metrics
    performance_score = Column(Float, default=0.0)
    customer_satisfaction_score = Column(Float, default=0.0)

    # System access
    system_access_level = Column(Integer, default=1)  # 1-5, 5 being highest
    api_key = Column(String(255), unique=True, nullable=True)

    # Metadata
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    def full_name(self) -> str:
        return f"{self.first_name} {self.last_name}"

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "employee_id": self.employee_id,
            "first_name": self.first_name,
            "last_name": self.last_name,
            "email": self.email,
            "phone": self.phone,
            "department": self.department.value if self.department else None,
            "role": self.role.value if self.role else None,
            "hire_date": self.hire_date.isoformat() if self.hire_date else None,
            "termination_date": self.termination_date.isoformat()
            if self.termination_date
            else None,
            "is_active": self.is_active,
            "manager_id": self.manager_id,
            "performance_score": self.performance_score,
            "customer_satisfaction_score": self.customer_satisfaction_score,
            "system_access_level": self.system_access_level,
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "updated_at": self.updated_at.isoformat() if self.updated_at else None,
        }


# Note: Agent class already defined earlier in this file (line 256)
# Duplicate class definition removed to avoid SQLAlchemy conflicts


class AgentAssignment(Base):
    """
    Assignment of agents to employees for monitoring and management.
    """

    __tablename__ = "agent_assignments"

    id = Column(Integer, primary_key=True, autoincrement=True)
    employee_id = Column(Integer, ForeignKey("employees.id"), nullable=False)
    agent_id = Column(Integer, ForeignKey("agents.id"), nullable=False)

    # Assignment details
    assignment_type = Column(
        String(50), default="primary"
    )  # primary, backup, oversight
    start_date = Column(
        DateTime, default=lambda: datetime.now(timezone.utc), nullable=False
    )
    end_date = Column(DateTime, nullable=True)
    is_active = Column(Boolean, default=True)

    # Responsibilities
    responsibilities = Column(JSON, default=list)  # List of responsibilities
    access_level = Column(Integer, default=1)  # 1-3: monitor, configure, control

    # Relationships
    employee = relationship("Employee", back_populates="assigned_agents")
    agent = relationship("Agent", back_populates="assignments")

    # Timestamps
    created_at = Column(
        DateTime, default=lambda: datetime.now(timezone.utc), nullable=False
    )
    updated_at = Column(
        DateTime,
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
    )

    __table_args__ = (
        UniqueConstraint("employee_id", "agent_id", name="unique_employee_agent"),
    )

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "employee_id": self.employee_id,
            "agent_id": self.agent_id,
            "assignment_type": self.assignment_type,
            "start_date": self.start_date.isoformat() if self.start_date else None,
            "end_date": self.end_date.isoformat() if self.end_date else None,
            "is_active": self.is_active,
            "responsibilities": self.responsibilities,
            "access_level": self.access_level,
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "updated_at": self.updated_at.isoformat() if self.updated_at else None,
        }


class AgentInteraction(Base):
    """
    Log of interactions between employees and agents.
    """

    __tablename__ = "agent_interactions"

    id = Column(Integer, primary_key=True, autoincrement=True)
    interaction_id = Column(String(100), unique=True, nullable=False, index=True)

    # Participants
    employee_id = Column(Integer, ForeignKey("employees.id"), nullable=False)
    agent_id = Column(Integer, ForeignKey("agents.id"), nullable=False)

    # Interaction details
    interaction_type = Column(
        String(50), nullable=False
    )  # command, query, configuration, override
    command = Column(Text, nullable=False)
    response = Column(Text)

    # Status and metrics
    status = Column(String(50), default="completed")  # completed, failed, pending
    response_time_ms = Column(Integer, nullable=True)
    success = Column(Boolean, default=True)

    # Context
    context_data = Column(JSON, default=dict)
    session_id = Column(String(100), nullable=True)

    # Timestamps
    started_at = Column(
        DateTime, default=lambda: datetime.now(timezone.utc), nullable=False
    )
    completed_at = Column(DateTime, nullable=True)

    # Relationships
    employee = relationship("Employee")
    agent = relationship("Agent", back_populates="interactions")

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "interaction_id": self.interaction_id,
            "employee_id": self.employee_id,
            "agent_id": self.agent_id,
            "interaction_type": self.interaction_type,
            "command": self.command,
            "response": self.response,
            "status": self.status,
            "response_time_ms": self.response_time_ms,
            "success": self.success,
            "context_data": self.context_data,
            "session_id": self.session_id,
            "started_at": self.started_at.isoformat() if self.started_at else None,
            "completed_at": self.completed_at.isoformat()
            if self.completed_at
            else None,
        }


class AgentPerformanceLog(Base):
    """
    Detailed performance logs for agents.
    """

    __tablename__ = "agent_performance_logs"

    id = Column(Integer, primary_key=True, autoincrement=True)
    agent_id = Column(Integer, ForeignKey("agents.id"), nullable=False)

    # Performance metrics
    timestamp = Column(
        DateTime, default=lambda: datetime.now(timezone.utc), nullable=False
    )
    tasks_processed = Column(Integer, default=0)
    tasks_succeeded = Column(Integer, default=0)
    tasks_failed = Column(Integer, default=0)

    # Response times
    avg_response_time_ms = Column(Float, default=0.0)
    p95_response_time_ms = Column(Float, default=0.0)
    p99_response_time_ms = Column(Float, default=0.0)

    # Resource usage
    memory_usage_mb = Column(Float, default=0.0)
    cpu_usage_percent = Column(Float, default=0.0)

    # Error rates
    error_rate = Column(Float, default=0.0)
    error_types = Column(JSON, default=dict)  # {"type": count}

    # Business metrics
    sales_generated = Column(Float, default=0.0)
    customers_assisted = Column(Integer, default=0)
    issues_resolved = Column(Integer, default=0)

    # Relationships
    agent = relationship("Agent")

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "agent_id": self.agent_id,
            "timestamp": self.timestamp.isoformat() if self.timestamp else None,
            "tasks_processed": self.tasks_processed,
            "tasks_succeeded": self.tasks_succeeded,
            "tasks_failed": self.tasks_failed,
            "avg_response_time_ms": self.avg_response_time_ms,
            "p95_response_time_ms": self.p95_response_time_ms,
            "p99_response_time_ms": self.p99_response_time_ms,
            "memory_usage_mb": self.memory_usage_mb,
            "cpu_usage_percent": self.cpu_usage_percent,
            "error_rate": self.error_rate,
            "error_types": self.error_types,
            "sales_generated": self.sales_generated,
            "customers_assisted": self.customers_assisted,
            "issues_resolved": self.issues_resolved,
        }


class SystemAuditLog(Base):
    """
    System-wide audit log for tracking all changes.
    """

    __tablename__ = "system_audit_logs"

    id = Column(Integer, primary_key=True, autoincrement=True)

    # Who performed the action
    employee_id = Column(Integer, ForeignKey("employees.id"), nullable=True)
    agent_id = Column(Integer, ForeignKey("agents.id"), nullable=True)
    system_user = Column(String(100), nullable=True)  # For system-initiated actions

    # Action details
    action_type = Column(
        String(100), nullable=False
    )  # create, update, delete, login, etc.
    resource_type = Column(
        String(100), nullable=False
    )  # employee, agent, assignment, etc.
    resource_id = Column(String(100), nullable=True)

    # Changes
    old_values = Column(JSON, nullable=True)
    new_values = Column(JSON, nullable=True)

    # Context
    ip_address = Column(String(50), nullable=True)
    user_agent = Column(String(500), nullable=True)
    session_id = Column(String(100), nullable=True)

    # Status
    status = Column(String(50), default="success")  # success, failure
    error_message = Column(Text, nullable=True)

    # Timestamp
    timestamp = Column(
        DateTime, default=lambda: datetime.now(timezone.utc), nullable=False, index=True
    )

    # Relationships
    employee = relationship("Employee")
    agent = relationship("Agent")

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "employee_id": self.employee_id,
            "agent_id": self.agent_id,
            "system_user": self.system_user,
            "action_type": self.action_type,
            "resource_type": self.resource_type,
            "resource_id": self.resource_id,
            "old_values": self.old_values,
            "new_values": self.new_values,
            "ip_address": self.ip_address,
            "user_agent": self.user_agent,
            "session_id": self.session_id,
            "status": self.status,
            "error_message": self.error_message,
            "timestamp": self.timestamp.isoformat() if self.timestamp else None,
        }


class User(Base):
    """System users including agents, managers, and customers"""

    __tablename__ = "users"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    email = Column(String(255), unique=True, nullable=False, index=True)
    username = Column(String(100), unique=True, nullable=False, index=True)
    password_hash = Column(String(255), nullable=False)
    first_name = Column(String(100))
    last_name = Column(String(100))
    role = Column(SQLEnum(UserRole), nullable=False, default=UserRole.CUSTOMER)

    # Profile information
    company = Column(String(255))
    department = Column(String(100))
    job_title = Column(String(100))
    phone = Column(String(50))
    avatar_url = Column(String(500))

    # Preferences
    preferences = Column(JSON, default=dict)
    settings = Column(JSON, default=dict)

    # Security
    is_active = Column(Boolean, default=True)
    is_verified = Column(Boolean, default=False)
    last_login = Column(DateTime)
    failed_login_attempts = Column(Integer, default=0)

    # Timestamps
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))
    updated_at = Column(
        DateTime,
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
    )

    # Relationships
    agents = relationship("Agent", back_populates="user", cascade="all, delete-orphan")
    customers = relationship("Customer", back_populates="user", uselist=False)
    orders = relationship(
        "Order", back_populates="customer_user", foreign_keys="[Order.customer_id]"
    )

    # Indexes
    __table_args__ = (
        Index("idx_user_email", "email"),
        Index("idx_user_role", "role"),
        Index("idx_user_company", "company"),
        Index("idx_user_created", "created_at"),
    )

    def __repr__(self):
        return f"<User(id={self.id}, email={self.email}, role={self.role})>"


class AuditLog(Base):
    """Audit log entity for tracking system activities"""

    __tablename__ = "audit_logs"

    id = Column(BigInteger, primary_key=True, autoincrement=True, index=True)
    timestamp = Column(DateTime(timezone=True), server_default=func.now(), index=True)
    action = Column(SQLEnum(AuditAction), nullable=False)
    resource_type = Column(String(100), nullable=False)
    resource_id = Column(String(255), nullable=False)
    user_id = Column(String(64), ForeignKey("users.id"), nullable=True)
    agent_id = Column(String(64), ForeignKey("agents.id"), nullable=True)
    session_id = Column(String(64), ForeignKey("sessions.id"), nullable=True)
    conversation_id = Column(String(64), ForeignKey("conversations.id"), nullable=True)
    details = Column(JSON, default=dict)
    ip_address = Column(String(45), nullable=True)
    user_agent = Column(String(500), nullable=True)
    status = Column(String(50), nullable=False)  # success, failure, error
    error_message = Column(Text, nullable=True)

    # Relationships
    user = relationship("User", back_populates="audit_logs")
    agent = relationship("Agent", back_populates="audit_logs")
    session = relationship("Session", back_populates="audit_logs")
    conversation = relationship("Conversation", back_populates="audit_logs")


class Invoice(Base):
    """Invoice model for billing."""

    __tablename__ = "invoices"
    __table_args__ = (
        Index("idx_invoice_number", "invoice_number"),
        Index("idx_invoice_customer", "customer_id"),
        Index("idx_invoice_status", "status"),
        Index("idx_invoice_due_date", "due_date"),
        UniqueConstraint("invoice_number", name="uq_invoice_number"),
    )

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    invoice_number = Column(String(50), nullable=False, unique=True)

    # Customer info
    customer_id = Column(UUID(as_uuid=True), ForeignKey("customers.id"), nullable=False)

    # Invoice details
    order_id = Column(UUID(as_uuid=True), ForeignKey("orders.id"), nullable=True)
    quote_id = Column(UUID(as_uuid=True), ForeignKey("quotes.id"), nullable=True)

    # Amounts
    subtotal = Column(Numeric(12, 2), nullable=False)
    tax_amount = Column(Numeric(12, 2), nullable=False)
    total_amount = Column(Numeric(12, 2), nullable=False)
    amount_paid = Column(Numeric(12, 2), default=0)
    balance_due = Column(Numeric(12, 2), nullable=False)
    currency = Column(String(3), default="USD")

    # Status
    status = Column(
        String(50), default="draft"
    )  # draft, sent, viewed, paid, overdue, cancelled
    # unpaid, partial, paid
    payment_status = Column(String(50), default="unpaid")

    # Dates
    invoice_date = Column(DateTime(timezone=True), server_default=func.now())
    due_date = Column(DateTime(timezone=True), nullable=False)
    paid_date = Column(DateTime(timezone=True), nullable=True)

    # Terms
    payment_terms = Column(String(100), default="Net 30")
    late_fee_percentage = Column(Numeric(5, 2), default=1.5)

    # Notes
    notes = Column(Text, nullable=True)
    terms_and_conditions = Column(Text, nullable=True)

    # Audit fields
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())

    # Relationships
    customer = relationship("Customer", back_populates="invoices")
    order = relationship("Order", back_populates="invoice")
    payments = relationship("Payment", back_populates="invoice")
    credit_notes = relationship("CreditNote", back_populates="invoice")

    def __repr__(self):
        return f"<Invoice(number={self.invoice_number}, total={self.total_amount}, status={self.status})>"


class CreditNote(Base):
    """Credit notes for refunds and adjustments."""

    __tablename__ = "credit_notes"
    __table_args__ = (
        Index("idx_creditnote_number", "credit_note_number"),
        Index("idx_creditnote_customer", "customer_id"),
        Index("idx_creditnote_status", "status"),
        UniqueConstraint("credit_note_number", name="uq_credit_note_number"),
    )

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    credit_note_number = Column(String(50), nullable=False, unique=True)

    # References
    customer_id = Column(UUID(as_uuid=True), ForeignKey("customers.id"), nullable=False)
    invoice_id = Column(UUID(as_uuid=True), ForeignKey("invoices.id"), nullable=True)
    order_id = Column(UUID(as_uuid=True), ForeignKey("orders.id"), nullable=True)

    # Credit details
    # return, discount, adjustment, error
    reason = Column(String(200), nullable=False)
    description = Column(Text, nullable=True)

    # Amounts
    credit_amount = Column(Numeric(12, 2), nullable=False)
    tax_amount = Column(Numeric(12, 2), default=0)
    total_amount = Column(Numeric(12, 2), nullable=False)
    currency = Column(String(3), default="USD")

    # Status
    # issued, applied, expired, cancelled
    status = Column(String(50), default="issued")
    applied_amount = Column(Numeric(12, 2), default=0)

    # Validity
    issue_date = Column(DateTime(timezone=True), server_default=func.now())
    expiry_date = Column(DateTime(timezone=True), nullable=True)
    applied_date = Column(DateTime(timezone=True), nullable=True)

    # Audit fields
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())
    created_by = Column(String(100), nullable=True)

    # Relationships
    customer = relationship("Customer", back_populates="credit_notes")
    invoice = relationship("Invoice", back_populates="credit_notes")
    order = relationship("Order", backref="credit_notes")

    def __repr__(self):
        return f"<CreditNote(number={self.credit_note_number}, amount={self.total_amount}, reason={self.reason})>"


class Competitor(Base):
    """
    Competitor company information for market analysis.
    """

    __tablename__ = "competitors"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    website: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    industry: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    market_segment: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    country: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    updated_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)

    # Relationships
    pricing_data: Mapped[list["CompetitorPricing"]] = relationship(
        "CompetitorPricing", back_populates="competitor", cascade="all, delete-orphan"
    )

    def __repr__(self) -> str:
        return f"<Competitor(id={self.id}, name={self.name})>"


class CompetitorPricing(Base):
    """
    Competitor pricing data for product comparison and market analysis.
    """

    __tablename__ = "competitor_pricing"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    competitor_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("competitors.id"), nullable=False
    )
    product_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("products.id"), nullable=False
    )
    price: Mapped[Decimal] = mapped_column(
        Numeric(precision=10, scale=2), nullable=False
    )
    currency: Mapped[str] = mapped_column(String(3), default="USD", nullable=False)
    source_url: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    availability: Mapped[Optional[str]] = mapped_column(
        String(50), nullable=True
    )  # e.g., "in_stock", "out_of_stock", "pre_order"
    scraped_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    updated_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)

    # Relationships
    competitor: Mapped["Competitor"] = relationship(
        "Competitor", back_populates="pricing_data"
    )
    product: Mapped["Product"] = relationship("Product")

    def __repr__(self) -> str:
        return f"<CompetitorPricing(id={self.id}, competitor_id={self.competitor_id}, product_id={self.product_id}, price={self.price})>"


# Add relationships to existing models
Customer.invoices = relationship("Invoice", back_populates="customer")
Customer.credit_notes = relationship("CreditNote", back_populates="customer")
Order.invoice = relationship("Invoice", back_populates="order", uselist=False)
