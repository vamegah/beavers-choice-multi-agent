# src/orchestration/workflows/__init__.py
"""
Predefined workflows for common business scenarios.
"""

from .emergency_workflow import EmergencyWorkflow
from .fulfillment_workflow import FulfillmentWorkflow
from .sales_workflow import SalesWorkflow
from .support_workflow import SupportWorkflow

__all__ = [
    "SalesWorkflow",
    "SupportWorkflow",
    "FulfillmentWorkflow",
    "EmergencyWorkflow",
]
