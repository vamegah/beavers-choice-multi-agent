# src/utils/resilience/__init__.py
"""
Resilience utilities for fault-tolerant multi-agent system
Provides retry mechanisms, circuit breakers, and fallback strategies.
"""

from .circuit_breaker import (
    CircuitBreaker,
    CircuitBreakerConfig,
    CircuitBreakerRegistry,
    CircuitBreakerState,
)
from .fallback import (
    CacheFallback,
    CompositeFallback,
    DefaultValueFallback,
    DegradedServiceFallback,
    FallbackStrategy,
)
from .retry import (
    ExponentialBackoff,
    FibonacciBackoff,
    LinearBackoff,
    RetryConfig,
    async_retry_with_backoff,
    retry_with_backoff,
)

__all__ = [
    "retry_with_backoff",
    "async_retry_with_backoff",
    "RetryConfig",
    "ExponentialBackoff",
    "LinearBackoff",
    "FibonacciBackoff",
    "CircuitBreaker",
    "CircuitBreakerState",
    "CircuitBreakerConfig",
    "CircuitBreakerRegistry",
    "FallbackStrategy",
    "DefaultValueFallback",
    "CacheFallback",
    "DegradedServiceFallback",
    "CompositeFallback",
]
