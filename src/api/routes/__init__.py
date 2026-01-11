"""
API Routes Package
"""

from .agent_routes import router as agent_router
from .sales_routes import router as sales_router
from .support_routes import router as support_router
from .admin_routes import router as admin_router
from .system_routes import router as system_router

__all__ = [
    "agent_router",
    "sales_router",
    "support_router",
    "admin_router",
    "system_router",
]
