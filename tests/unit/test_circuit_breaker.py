import asyncio
import time
from unittest.mock import Mock, patch
import pytest
from src.core.exceptions import CircuitBreakerOpenError
import threading

# src/utils/resilience/test_circuit_breaker.py
"""
Tests for circuit breaker implementation
"""


from src.utils.resilience.circuit_breaker import (
    CircuitBreaker,
    CircuitBreakerConfig,
    CircuitBreakerRegistry,
    CircuitBreakerState,
    async_circuit_breaker_decorator,
    circuit_breaker_decorator,
)


class TestCircuitBreakerConfig:
    """Tests for CircuitBreakerConfig"""

    def test_default_config(self):
        """Test default configuration values"""
        config = CircuitBreakerConfig()

        assert config.failure_threshold == 5
        assert config.reset_timeout == 60.0
        assert config.half_open_max_attempts == 3
        assert config.half_open_timeout == 30.0
        assert config.sliding_window_size == 100
        assert config.failure_exceptions == (Exception,)
        assert config.name == "default"

    def test_custom_config(self):
        """Test custom configuration"""
        config = CircuitBreakerConfig(
            failure_threshold=3,
            reset_timeout=30.0,
            half_open_max_attempts=2,
            name="custom_breaker",
        )

        assert config.failure_threshold == 3
        assert config.reset_timeout == 30.0
        assert config.half_open_max_attempts == 2
        assert config.name == "custom_breaker"


class TestCircuitBreaker:
    """Tests for CircuitBreaker"""

    def test_initialization(self):
        """Test circuit breaker initialization"""
        config = CircuitBreakerConfig(name="test_breaker")
        cb = CircuitBreaker(config)

        assert cb.state == CircuitBreakerState.CLOSED
        assert cb.failure_count == 0
        assert cb.success_count == 0
        assert cb.last_failure_time is None
        assert len(cb.call_history) == 0

    def test_successful_call(self):
        """Test successful function call"""
        config = CircuitBreakerConfig(name="test_breaker")
        cb = CircuitBreaker(config)

        def successful_func():
            return "success"

        result = cb.call(successful_func)

        assert result == "success"
        assert cb.state == CircuitBreakerState.CLOSED
        assert cb.failure_count == 0
        assert len(cb.call_history) == 1
        assert cb.call_history[0].success is True

    def test_failed_call(self):
        """Test failed function call"""
        config = CircuitBreakerConfig(name="test_breaker", failure_threshold=3)
        cb = CircuitBreaker(config)

        def failing_func():
            raise ValueError("Test error")

        # First failure - should remain closed
        with pytest.raises(ValueError):
            cb.call(failing_func)

        assert cb.state == CircuitBreakerState.CLOSED
        assert cb.failure_count == 1

    def test_circuit_opens_after_threshold(self):
        """Test circuit opens after exceeding failure threshold"""
        config = CircuitBreakerConfig(name="test_breaker", failure_threshold=3)
        cb = CircuitBreaker(config)

        def failing_func():
            raise ValueError("Test error")

        # Trigger failures to reach threshold
        for _ in range(3):
            with pytest.raises(ValueError):
                cb.call(failing_func)

        assert cb.state == CircuitBreakerState.OPEN
        assert cb.failure_count == 3

    def test_circuit_breaker_open_error(self):
        """Test CircuitBreakerOpenError is raised when circuit is open"""
        config = CircuitBreakerConfig(name="test_breaker", failure_threshold=2)
        cb = CircuitBreaker(config)

        def failing_func():
            raise ValueError("Test error")

        # Open the circuit
        for _ in range(2):
            with pytest.raises(ValueError):
                cb.call(failing_func)

        # Try to call when open
        with pytest.raises(CircuitBreakerOpenError) as exc_info:
            cb.call(failing_func)

        assert "is OPEN" in str(exc_info.value)

    def test_half_open_state_transition(self):
        """Test transition to half-open state after reset timeout"""
        config = CircuitBreakerConfig(
            name="test_breaker",
            failure_threshold=2,
            reset_timeout=0.1,  # Short timeout for testing
        )
        cb = CircuitBreaker(config)

        def failing_func():
            raise ValueError("Test error")

        def successful_func():
            return "success"

        # Open the circuit
        for _ in range(2):
            with pytest.raises(ValueError):
                cb.call(failing_func)

        assert cb.state == CircuitBreakerState.OPEN

        # Wait for reset timeout
        time.sleep(0.2)

        # Next call should move to half-open
        result = cb.call(successful_func)
        assert result == "success"
        assert cb.state == CircuitBreakerState.HALF_OPEN

    def test_circuit_closes_after_successful_half_open_attempts(self):
        """Test circuit closes after enough successful attempts in half-open"""
        config = CircuitBreakerConfig(
            name="test_breaker",
            failure_threshold=2,
            reset_timeout=0.1,
            half_open_max_attempts=2,
        )
        cb = CircuitBreaker(config)

        def failing_func():
            raise ValueError("Test error")

        def successful_func():
            return "success"

        # Open the circuit
        for _ in range(2):
            with pytest.raises(ValueError):
                cb.call(failing_func)

        # Wait and transition to half-open
        time.sleep(0.2)

        # Make successful attempts
        for _ in range(2):
            cb.call(successful_func)

        assert cb.state == CircuitBreakerState.CLOSED
        assert cb.failure_count == 0

    def test_half_open_failure_reopens_circuit(self):
        """Test that failure in half-open state reopens the circuit"""
        config = CircuitBreakerConfig(
            name="test_breaker", failure_threshold=2, reset_timeout=0.1
        )
        cb = CircuitBreaker(config)

        def failing_func():
            raise ValueError("Test error")

        def successful_func():
            return "success"

        # Open the circuit
        for _ in range(2):
            with pytest.raises(ValueError):
                cb.call(failing_func)

        # Wait and transition to half-open
        time.sleep(0.2)
        cb.call(successful_func)  # Move to half-open

        # Fail in half-open state
        with pytest.raises(ValueError):
            cb.call(failing_func)

        assert cb.state == CircuitBreakerState.OPEN

    @pytest.mark.asyncio
    async def test_async_call_successful(self):
        """Test successful async function call"""
        config = CircuitBreakerConfig(name="test_breaker")
        cb = CircuitBreaker(config)

        async def async_successful_func():
            return "async_success"

        result = await cb.call_async(async_successful_func)

        assert result == "async_success"
        assert cb.state == CircuitBreakerState.CLOSED
        assert len(cb.call_history) == 1

    @pytest.mark.asyncio
    async def test_async_call_failure(self):
        """Test failed async function call"""
        config = CircuitBreakerConfig(name="test_breaker", failure_threshold=2)
        cb = CircuitBreaker(config)

        async def async_failing_func():
            raise ValueError("Async test error")

        # Trigger failures
        for _ in range(2):
            with pytest.raises(ValueError):
                await cb.call_async(async_failing_func)

        assert cb.state == CircuitBreakerState.OPEN

    def test_get_stats(self):
        """Test circuit breaker statistics"""
        config = CircuitBreakerConfig(name="test_breaker")
        cb = CircuitBreaker(config)

        def successful_func():
            return "success"

        def failing_func():
            raise ValueError("Test error")

        # Make some calls
        cb.call(successful_func)
        cb.call(successful_func)

        with pytest.raises(ValueError):
            cb.call(failing_func)

        stats = cb.get_stats()

        assert stats["name"] == "test_breaker"
        assert stats["state"] == CircuitBreakerState.CLOSED.value
        assert stats["total_calls"] == 3
        assert stats["successful_calls"] == 2
        assert stats["failure_rate"] == pytest.approx(33.33, rel=0.1)
        assert "average_duration" in stats

    def test_sliding_window_size(self):
        """Test sliding window maintains maximum size"""
        config = CircuitBreakerConfig(name="test_breaker", sliding_window_size=5)
        cb = CircuitBreaker(config)

        def successful_func():
            return "success"

        # Make more calls than window size
        for _ in range(10):
            cb.call(successful_func)

        assert len(cb.call_history) == 5  # Only keeps last 5

    def test_force_open(self):
        """Test forcing circuit breaker to open state"""
        config = CircuitBreakerConfig(name="test_breaker")
        cb = CircuitBreaker(config)

        assert cb.state == CircuitBreakerState.CLOSED

        cb.force_open()

        assert cb.state == CircuitBreakerState.OPEN

    def test_force_close(self):
        """Test forcing circuit breaker to closed state"""
        config = CircuitBreakerConfig(name="test_breaker", failure_threshold=2)
        cb = CircuitBreaker(config)

        def failing_func():
            raise ValueError("Test error")

        # Open the circuit
        for _ in range(2):
            with pytest.raises(ValueError):
                cb.call(failing_func)

        assert cb.state == CircuitBreakerState.OPEN

        cb.force_close()

        assert cb.state == CircuitBreakerState.CLOSED
        assert cb.failure_count == 0

    def test_allow_request_closed(self):
        """Test allow_request returns True when closed"""
        config = CircuitBreakerConfig(name="test_breaker")
        cb = CircuitBreaker(config)

        assert cb.allow_request() is True

    def test_allow_request_open(self):
        """Test allow_request returns False when open (before timeout)"""
        config = CircuitBreakerConfig(name="test_breaker", failure_threshold=2)
        cb = CircuitBreaker(config)

        def failing_func():
            raise ValueError("Test error")

        # Open the circuit
        for _ in range(2):
            with pytest.raises(ValueError):
                cb.call(failing_func)

        assert cb.allow_request() is False

    def test_record_failure_without_function_call(self):
        """Test recording failure without executing function"""
        config = CircuitBreakerConfig(name="test_breaker", failure_threshold=2)
        cb = CircuitBreaker(config)

        cb.record_failure()
        assert cb.failure_count == 1

        cb.record_failure()
        assert cb.state == CircuitBreakerState.OPEN

    def test_record_success_without_function_call(self):
        """Test recording success without executing function"""
        config = CircuitBreakerConfig(name="test_breaker")
        cb = CircuitBreaker(config)

        cb.record_success()

        assert len(cb.call_history) == 1
        assert cb.call_history[0].success is True


class TestCircuitBreakerDecorators:
    """Tests for circuit breaker decorators"""

    def test_sync_decorator(self):
        """Test synchronous circuit breaker decorator"""
        config = CircuitBreakerConfig(name="test_decorator", failure_threshold=2)

        @circuit_breaker_decorator(config=config)
        def decorated_func(value):
            if value == "fail":
                raise ValueError("Test error")
            return value

        # Successful calls
        assert decorated_func("success") == "success"

        # Failed calls
        with pytest.raises(ValueError):
            decorated_func("fail")

        with pytest.raises(ValueError):
            decorated_func("fail")

        # Circuit should be open
        with pytest.raises(CircuitBreakerOpenError):
            decorated_func("success")

    @pytest.mark.asyncio
    async def test_async_decorator(self):
        """Test asynchronous circuit breaker decorator"""
        config = CircuitBreakerConfig(name="async_decorator", failure_threshold=2)

        @async_circuit_breaker_decorator(config=config)
        async def async_decorated_func(value):
            if value == "fail":
                raise ValueError("Async test error")
            return value

        # Successful call
        result = await async_decorated_func("success")
        assert result == "success"

        # Failed calls
        with pytest.raises(ValueError):
            await async_decorated_func("fail")

        with pytest.raises(ValueError):
            await async_decorated_func("fail")

        # Circuit should be open
        with pytest.raises(CircuitBreakerOpenError):
            await async_decorated_func("success")

    def test_decorator_exposes_circuit_breaker(self):
        """Test that decorator exposes the circuit breaker instance"""

        @circuit_breaker_decorator()
        def decorated_func():
            return "success"

        assert hasattr(decorated_func, "circuit_breaker")
        assert isinstance(decorated_func.circuit_breaker, CircuitBreaker)


class TestCircuitBreakerRegistry:
    """Tests for CircuitBreakerRegistry"""

    def test_singleton_pattern(self):
        """Test that registry is a singleton"""
        registry1 = CircuitBreakerRegistry()
        registry2 = CircuitBreakerRegistry()

        assert registry1 is registry2

    def test_get_or_create(self):
        """Test getting or creating circuit breaker"""
        registry = CircuitBreakerRegistry()

        config = CircuitBreakerConfig(failure_threshold=3)
        cb1 = registry.get_or_create("test_breaker", config)

        assert cb1 is not None
        assert cb1.config.name == "test_breaker"
        assert cb1.config.failure_threshold == 3

        # Get same circuit breaker
        cb2 = registry.get_or_create("test_breaker")
        assert cb1 is cb2

    def test_get_existing(self):
        """Test getting existing circuit breaker"""
        registry = CircuitBreakerRegistry()

        cb1 = registry.get_or_create("test_breaker")
        cb2 = registry.get("test_breaker")

        assert cb1 is cb2

    def test_get_nonexistent(self):
        """Test getting non-existent circuit breaker returns None"""
        registry = CircuitBreakerRegistry()

        cb = registry.get("nonexistent")
        assert cb is None

    def test_remove(self):
        """Test removing circuit breaker"""
        registry = CircuitBreakerRegistry()

        registry.get_or_create("test_breaker")
        assert registry.remove("test_breaker") is True
        assert registry.get("test_breaker") is None

    def test_remove_nonexistent(self):
        """Test removing non-existent circuit breaker returns False"""
        registry = CircuitBreakerRegistry()

        assert registry.remove("nonexistent") is False

    def test_get_all_stats(self):
        """Test getting statistics for all circuit breakers"""
        registry = CircuitBreakerRegistry()

        # Clear any existing breakers
        registry._breakers.clear()

        registry.get_or_create("breaker1")
        registry.get_or_create("breaker2")

        all_stats = registry.get_all_stats()

        assert len(all_stats) == 2
        assert "breaker1" in all_stats
        assert "breaker2" in all_stats

    def test_get_unhealthy(self):
        """Test getting unhealthy circuit breakers"""
        registry = CircuitBreakerRegistry()

        # Clear any existing breakers
        registry._breakers.clear()

        config = CircuitBreakerConfig(failure_threshold=1)
        cb = registry.get_or_create("unhealthy_breaker", config)

        def failing_func():
            raise ValueError("Test error")

        # Open the circuit
        with pytest.raises(ValueError):
            cb.call(failing_func)

        unhealthy = registry.get_unhealthy()
        assert "unhealthy_breaker" in unhealthy

    def test_reset_all(self):
        """Test resetting all circuit breakers"""
        registry = CircuitBreakerRegistry()

        # Clear any existing breakers
        registry._breakers.clear()

        config = CircuitBreakerConfig(failure_threshold=1)
        cb1 = registry.get_or_create("breaker1", config)
        cb2 = registry.get_or_create("breaker2", config)

        # Open both circuits
        cb1.force_open()
        cb2.force_open()

        assert cb1.state == CircuitBreakerState.OPEN
        assert cb2.state == CircuitBreakerState.OPEN

        # Reset all
        registry.reset_all()

        assert cb1.state == CircuitBreakerState.CLOSED
        assert cb2.state == CircuitBreakerState.CLOSED


class TestCircuitBreakerEdgeCases:
    """Tests for edge cases and error conditions"""

    def test_custom_failure_exceptions(self):
        """Test circuit breaker with custom failure exceptions"""
        config = CircuitBreakerConfig(
            name="test_breaker",
            failure_threshold=2,
            failure_exceptions=(ValueError, TypeError),
        )
        cb = CircuitBreaker(config)

        def failing_func(exception_type):
            raise exception_type("Test error")

        # ValueError should count as failure
        with pytest.raises(ValueError):
            cb.call(failing_func, ValueError)

        assert cb.failure_count == 1

        # TypeError should count as failure
        with pytest.raises(TypeError):
            cb.call(failing_func, TypeError)

        assert cb.state == CircuitBreakerState.OPEN

    def test_non_tracked_exceptions_pass_through(self):
        """Test that non-tracked exceptions don't affect circuit breaker"""
        config = CircuitBreakerConfig(
            name="test_breaker", failure_threshold=2, failure_exceptions=(ValueError,)
        )
        cb = CircuitBreaker(config)

        def failing_func():
            raise RuntimeError("Not tracked")

        # RuntimeError should not be caught by circuit breaker
        with pytest.raises(RuntimeError):
            cb.call(failing_func)

        assert cb.failure_count == 0
        assert cb.state == CircuitBreakerState.CLOSED

    def test_concurrent_access(self):
        """Test thread-safe concurrent access"""

        config = CircuitBreakerConfig(name="test_breaker")
        cb = CircuitBreaker(config)

        results = []

        def concurrent_call():
            def successful_func():
                time.sleep(0.01)
                return "success"

            try:
                result = cb.call(successful_func)
                results.append(result)
            except Exception as e:
                results.append(str(e))

        threads = [threading.Thread(target=concurrent_call) for _ in range(10)]

        for thread in threads:
            thread.start()

        for thread in threads:
            thread.join()

        assert len(results) == 10
        assert all(r == "success" for r in results)
