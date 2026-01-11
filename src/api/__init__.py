"""
Beaver's Choice Paper Company API
Multi-Agent System API for Sales Team Operations
"""

__version__ = "1.0.0"
__author__ = "Beaver's Choice Paper Company"
__description__ = "API for multi-agent sales team system"

from src.api.core.app import app
from src.api.core.authentication import AuthManager
from src.api.core.middleware import setup_middleware
from src.api.core.rate_limiter import RateLimiter

__all__ = ["app", "setup_middleware", "AuthManager", "RateLimiter"]
