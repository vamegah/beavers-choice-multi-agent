# src/utils/__init__.py
"""
Utilities package for Beaver's Choice Paper Company Multi-Agent System
Provides LLM clients, validation, helpers, and resilience patterns.
"""

from .helpers import *
from .llm import *
from .resilience import *
from .validation import *

__version__ = "1.0.0"
__author__ = "Beaver's Choice Paper Company Engineering Team"
__description__ = "Enterprise-grade utilities for multi-agent system"

# Export commonly used utilities
__all__ = [
    # LLM Utilities
    "LLMClient",
    "OpenAIClient",
    "AnthropicClient",
    "PromptManager",
    "SalesTemplates",
    "ResponseParser",
    "JSONResponseParser",
    # Validation Utilities
    "Validator",
    "EmailValidator",
    "PhoneValidator",
    "OrderValidator",
    "SchemaValidator",
    "CustomerDataValidator",
    "OrderSchemaValidator",
    "BusinessRule",
    "PricingRules",
    "InventoryRules",
    "SalesRules",
    # Helper Utilities
    "FileHelper",
    "CSVHelper",
    "JSONHelper",
    "DateTimeHelper",
    "BusinessDayCalculator",
    "FormatHelper",
    "CurrencyFormatter",
    "PhoneFormatter",
    "AddressFormatter",
    # Resilience Utilities
    "retry_with_backoff",
    "async_retry_with_backoff",
    "CircuitBreaker",
    "CircuitBreakerRegistry",
    "FallbackStrategy",
    "DefaultValueFallback",
    "CacheFallback",
    "DegradedServiceFallback",
    "with_fallback",
    "with_async_fallback",
]
