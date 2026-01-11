# src/orchestration/__init__.py
"""
Orchestration module for coordinating multi-agent workflows.
Provides workflow management, pattern execution, and coordination services.
"""

from .manager.coordinator import Coordinator
from .manager.orchestrator import Orchestrator
from .manager.workflow_manager import WorkflowManager
from .patterns.composite import CompositePattern
from .patterns.conditional import ConditionalPattern
from .patterns.parallel import ParallelPattern
from .patterns.sequential import SequentialPattern
from .workflows.emergency_workflow import EmergencyWorkflow
from .workflows.fulfillment_workflow import FulfillmentWorkflow
from .workflows.sales_workflow import SalesWorkflow
from .workflows.support_workflow import SupportWorkflow

__all__ = [
    "Orchestrator",
    "WorkflowManager",
    "Coordinator",
    "SequentialPattern",
    "ParallelPattern",
    "ConditionalPattern",
    "CompositePattern",
    "SalesWorkflow",
    "SupportWorkflow",
    "FulfillmentWorkflow",
    "EmergencyWorkflow",
]
