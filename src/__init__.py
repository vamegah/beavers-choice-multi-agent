# src/__init__.py
"""
Beaver's Choice Paper Company - Multi-Agent Sales System
Enterprise-grade multi-agent system for paper company sales operations.
"""

__version__ = "1.0.0"
__author__ = "Beaver's Choice Paper Company AI Team"
__description__ = (
    "Multi-agent system for sales, inventory, and customer support operations"
)

from src.config.settings import settings
from src.core.exceptions import (
    AgentError,
    OrchestrationError,
    RAGError,
    RoutingError,
    StateError,
)

__all__ = [
    "settings",
    "AgentError",
    "OrchestrationError",
    "RoutingError",
    "StateError",
    "RAGError",
]
