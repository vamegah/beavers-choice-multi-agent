# src/utils/resilience/circuit_breaker.py
"""
Circuit Breaker pattern implementation for fault tolerance
"""
import logging
import threading
import time
from dataclasses import dataclass, field
from enum import Enum
from functools import wraps
from typing import Any, Callable, Dict, List, Optional

from src.core.exceptions import CircuitBreakerOpenError

logger = logging.getLogger(__name__)


class CircuitBreakerState(Enum):
    """Circuit breaker states"""

    CLOSED = "closed"  # Normal operation
    OPEN = "open"  # Fail fast, no calls
    HALF_OPEN = "half_open"  # Testing if service recovered


@dataclass
class CircuitBreakerConfig:
    """Configuration for circuit breaker"""

    failure_threshold: int = 5  # Failures before opening
    reset_timeout: float = 60.0  # Seconds before half-open
    half_open_max_attempts: int = 3  # Successful calls before closing
    half_open_timeout: float = 30.0  # Timeout for half-open calls
    sliding_window_size: int = 100  # Window for failure rate calculation
    # Exceptions that count as failures
    failure_exceptions: tuple = (Exception,)
    name: str = "default"


@dataclass
class CallResult:
    """Result of a circuit breaker call"""

    success: bool
    duration: float
    exception: Optional[Exception] = None
    timestamp: float = field(default_factory=time.time)


class CircuitBreaker:
    """
    Circuit breaker implementation with sliding window and state management
    """

    def __init__(self, config: Optional[CircuitBreakerConfig] = None):
        self.config = config or CircuitBreakerConfig()
        self.state = CircuitBreakerState.CLOSED
        self.failure_count = 0
        self.success_count = 0
        self.last_failure_time: Optional[float] = None
        self.last_state_change: float = time.time()
        self.call_history: List[CallResult] = []
        self._lock = threading.RLock()

        logger.info(f"Circuit breaker '{self.config.name}' initialized")

    def call(self, func: Callable, *args, **kwargs) -> Any:
        """Execute function with circuit breaker protection"""
        with self._lock:
            # Check if circuit is open
            if self.state == CircuitBreakerState.OPEN:
                if self._should_try_half_open():
                    self.state = CircuitBreakerState.HALF_OPEN
                    self.last_state_change = time.time()
                    logger.info(
                        f"Circuit breaker '{self.config.name}' moved to HALF_OPEN"
                    )
                else:
                    raise CircuitBreakerOpenError(
                        f"Circuit breaker '{self.config.name}' is OPEN"
                    )

            # Execute the call
            start_time = time.time()
            try:
                result = func(*args, **kwargs)
                duration = time.time() - start_time

                self._record_call(success=True, duration=duration)
                self._on_success()

                return result

            except self.config.failure_exceptions as e:
                duration = time.time() - start_time

                self._record_call(success=False, duration=duration, exception=e)
                self._on_failure()

                raise

    async def call_async(self, func: Callable, *args, **kwargs) -> Any:
        """Execute async function with circuit breaker protection"""
        with self._lock:
            # Check if circuit is open
            if self.state == CircuitBreakerState.OPEN:
                if self._should_try_half_open():
                    self.state = CircuitBreakerState.HALF_OPEN
                    self.last_state_change = time.time()
                    logger.info(
                        f"Circuit breaker '{self.config.name}' moved to HALF_OPEN"
                    )
                else:
                    raise CircuitBreakerOpenError(
                        f"Circuit breaker '{self.config.name}' is OPEN"
                    )

            # Execute the async call
            start_time = time.time()
            try:
                result = await func(*args, **kwargs)
                duration = time.time() - start_time

                self._record_call(success=True, duration=duration)
                self._on_success()

                return result

            except self.config.failure_exceptions as e:
                duration = time.time() - start_time

                self._record_call(success=False, duration=duration, exception=e)
                self._on_failure()

                raise

    def _should_try_half_open(self) -> bool:
        """Check if should try moving to half-open state"""
        if self.state != CircuitBreakerState.OPEN:
            return False

        time_since_open = time.time() - self.last_state_change
        return time_since_open >= self.config.reset_timeout

    def _on_success(self):
        """Handle successful call"""
        with self._lock:
            if self.state == CircuitBreakerState.HALF_OPEN:
                self.success_count += 1

                if self.success_count >= self.config.half_open_max_attempts:
                    self._reset()
                    logger.info(f"Circuit breaker '{self.config.name}' reset to CLOSED")
            else:
                # Reset failure count on success in closed state
                self.failure_count = 0

    def _on_failure(self):
        """Handle failed call"""
        with self._lock:
            self.failure_count += 1
            self.last_failure_time = time.time()

            if self.state == CircuitBreakerState.HALF_OPEN:
                # Failed in half-open state, go back to open
                self.state = CircuitBreakerState.OPEN
                self.last_state_change = time.time()
                self.success_count = 0
                logger.warning(
                    f"Circuit breaker '{self.config.name}' moved back to OPEN"
                )

            elif (
                self.state == CircuitBreakerState.CLOSED
                and self.failure_count >= self.config.failure_threshold
            ):
                # Too many failures, open the circuit
                self.state = CircuitBreakerState.OPEN
                self.last_state_change = time.time()
                logger.warning(f"Circuit breaker '{self.config.name}' moved to OPEN")

    def _reset(self):
        """Reset circuit breaker to closed state"""
        with self._lock:
            self.state = CircuitBreakerState.CLOSED
            self.failure_count = 0
            self.success_count = 0
            self.last_failure_time = None
            self.last_state_change = time.time()

    def _record_call(
        self, success: bool, duration: float, exception: Optional[Exception] = None
    ):
        """Record call result in sliding window"""
        with self._lock:
            result = CallResult(success=success, duration=duration, exception=exception)

            self.call_history.append(result)

            # Maintain sliding window size
            if len(self.call_history) > self.config.sliding_window_size:
                self.call_history.pop(0)

    def get_stats(self) -> Dict[str, Any]:
        """Get circuit breaker statistics"""
        with self._lock:
            total_calls = len(self.call_history)
            successful_calls = sum(1 for r in self.call_history if r.success)

            stats = {
                "name": self.config.name,
                "state": self.state.value,
                "failure_count": self.failure_count,
                "success_count": self.success_count,
                "total_calls": total_calls,
                "successful_calls": successful_calls,
                "failure_rate": (
                    (1 - successful_calls / total_calls) * 100 if total_calls > 0 else 0
                ),
                "last_failure_time": self.last_failure_time,
                "time_in_state": time.time() - self.last_state_change,
                "is_healthy": self.state != CircuitBreakerState.OPEN,
            }

            if self.call_history:
                stats["average_duration"] = (
                    sum(r.duration for r in self.call_history) / total_calls
                )
                stats["recent_failures"] = [
                    {"timestamp": r.timestamp, "exception": str(r.exception)}
                    for r in self.call_history[-10:]
                    if not r.success
                ]

            return stats

    def get_status(self) -> str:
        """Get human-readable status of circuit breaker"""
        with self._lock:
            status_parts = [
                f"Circuit Breaker '{self.config.name}'",
                f"State: {self.state.value.upper()}",
                f"Failures: {self.failure_count}/{self.config.failure_threshold}",
            ]

            if self.state == CircuitBreakerState.HALF_OPEN:
                status_parts.append(
                    f"Successes: {self.success_count}/{self.config.half_open_max_attempts}"
                )

            if self.last_failure_time:
                time_since_failure = time.time() - self.last_failure_time
                status_parts.append(f"Last failure: {time_since_failure:.1f}s ago")

            return " | ".join(status_parts)

    def force_open(self):
        """Force circuit breaker to open state"""
        with self._lock:
            self.state = CircuitBreakerState.OPEN
            self.last_state_change = time.time()
            logger.warning(f"Circuit breaker '{self.config.name}' forced to OPEN")

    def force_close(self):
        """Force circuit breaker to closed state"""
        with self._lock:
            self._reset()
            logger.info(f"Circuit breaker '{self.config.name}' forced to CLOSED")

    def allow_request(self) -> bool:
        """Check if a request is allowed based on circuit breaker state"""
        with self._lock:
            if self.state == CircuitBreakerState.CLOSED:
                return True
            elif self.state == CircuitBreakerState.HALF_OPEN:
                return True  # Allow requests in half-open to test recovery
            else:  # OPEN state
                return self._should_try_half_open()

    def record_failure(self):
        """Record a failure without executing a function"""
        with self._lock:
            self._record_call(success=False, duration=0.0)
            self._on_failure()

    def record_success(self):
        """Record a success without executing a function"""
        with self._lock:
            self._record_call(success=True, duration=0.0)
            self._on_success()


def circuit_breaker_decorator(
    config: Optional[CircuitBreakerConfig] = None,
    circuit_breaker: Optional[CircuitBreaker] = None,
):
    """
    Decorator for applying circuit breaker to functions
    """

    def decorator(func: Callable):
        cb = circuit_breaker or CircuitBreaker(config)

        @wraps(func)
        def wrapper(*args, **kwargs):
            return cb.call(func, *args, **kwargs)

        # Attach circuit breaker for monitoring
        wrapper.circuit_breaker = cb
        return wrapper

    return decorator


def async_circuit_breaker_decorator(
    config: Optional[CircuitBreakerConfig] = None,
    circuit_breaker: Optional[CircuitBreaker] = None,
):
    """
    Decorator for applying circuit breaker to async functions
    """

    def decorator(func: Callable):
        cb = circuit_breaker or CircuitBreaker(config)

        @wraps(func)
        async def wrapper(*args, **kwargs):
            return await cb.call_async(func, *args, **kwargs)

        # Attach circuit breaker for monitoring
        wrapper.circuit_breaker = cb
        return wrapper

    return decorator


class CircuitBreakerRegistry:
    """Registry for managing multiple circuit breakers"""

    _instance = None
    _lock = threading.RLock()

    def __new__(cls):
        if cls._instance is None:
            with cls._lock:
                if cls._instance is None:
                    cls._instance = super().__new__(cls)
                    # type: Dict[str, CircuitBreaker]
                    cls._instance._breakers = {}
        return cls._instance

    def get_or_create(
        self, name: str, config: Optional[CircuitBreakerConfig] = None
    ) -> CircuitBreaker:
        """Get existing circuit breaker or create new one"""
        with self._lock:
            if name not in self._breakers:
                if config:
                    config.name = name
                else:
                    config = CircuitBreakerConfig(name=name)

                self._breakers[name] = CircuitBreaker(config)
                logger.info(f"Created circuit breaker '{name}'")

            return self._breakers[name]

    def get(self, name: str) -> Optional[CircuitBreaker]:
        """Get circuit breaker by name"""
        with self._lock:
            return self._breakers.get(name)

    def remove(self, name: str) -> bool:
        """Remove circuit breaker by name"""
        with self._lock:
            if name in self._breakers:
                del self._breakers[name]
                logger.info(f"Removed circuit breaker '{name}'")
                return True
            return False

    def get_all_stats(self) -> Dict[str, Dict[str, Any]]:
        """Get statistics for all circuit breakers"""
        with self._lock:
            return {
                name: breaker.get_stats() for name, breaker in self._breakers.items()
            }

    def get_unhealthy(self) -> List[str]:
        """Get names of unhealthy (open) circuit breakers"""
        with self._lock:
            return [
                name
                for name, breaker in self._breakers.items()
                if breaker.state == CircuitBreakerState.OPEN
            ]

    def reset_all(self):
        """Reset all circuit breakers to closed state"""
        with self._lock:
            for name, breaker in self._breakers.items():
                breaker.force_close()
            logger.info("Reset all circuit breakers")
