# src/database/repositories/__init__.py
"""Repository module for data access."""

from src.database.repositories.agent_repository import AgentRepository
from src.database.repositories.compliance_repository import ComplianceRepository
from src.database.repositories.conversation_repository import ConversationRepository
from src.database.repositories.customer_repository import CustomerRepository
from src.database.repositories.fulfillment_repository import FulfillmentRepository
from src.database.repositories.inventory_repository import InventoryRepository
from src.database.repositories.order_repository import OrderRepository
from src.database.repositories.product_repository import ProductRepository
from src.database.repositories.sales_repository import SalesRepository
from src.database.repositories.workflow_repository import WorkflowRepository

from .assignment_repository import AgentAssignmentRepository
from .audit_repository import AuditRepository
from .employee_repository import EmployeeRepository
from .finance_repository import FinanceRepository
from .logistics_repository import LogisticsRepository
from .pricing_repository import PricingRepository
from .support_repository import SupportRepository
from .user_repository import UserRepository

__all__ = [
    "SalesRepository",
    "InventoryRepository",
    "CustomerRepository",
    "OrderRepository",
    "ProductRepository",
    "AgentRepository",
    "ConversationRepository",
    "WorkflowRepository",
    "ComplianceRepository",
    "FulfillmentRepository",
    "PricingRepository",
    "EmployeeRepository",
    "AuditRepository",
    "AgentAssignmentRepository",
    "SupportRepository",
    "FinanceRepository",
    "LogisticsRepository",
    "UserRepository",
]
