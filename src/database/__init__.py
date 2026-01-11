# src/database/__init__.py
"""
Database module for Beaver's Choice Paper Company multi-agent system.
Provides database connection, models, repositories, and CRUD operations.
"""

from src.database.core.models import (
    Agent,
    AgentState,
    Base,
    Conversation,
    Customer,
    Inventory,
    KnowledgeDocument,
    Message,
    Order,
    OrderItem,
    Payment,
    Product,
    Quote,
    Shipment,
    SystemLog,
    Workflow,
    WorkflowTask,
)

from .core.database import AsyncDatabase, get_database, get_session
from .core.models import Base
from .crud.base_crud import CRUDBase
from .crud.operations import DatabaseOperations
from .repositories.audit_repository import AuditRepository
from .repositories.compliance_repository import ComplianceRepository

__all__ = [
    "Database",
    "CRUDBase",
    "DatabaseOperations",
    "DatabaseSession",
    "get_db",
    "engine",
    "Base",
    "Agent",
    "AgentState",
    "Conversation",
    "Message",
    "Customer",
    "Product",
    "Inventory",
    "Order",
    "OrderItem",
    "Quote",
    "Payment",
    "Shipment",
    "KnowledgeDocument",
    "Workflow",
    "WorkflowTask",
    "SystemLog",
    "ComplianceRepository",
    "AuditRepository",
]
