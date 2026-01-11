# src/utils/resilience/fallback.py
"""
Fallback strategies for graceful degradation
"""
import asyncio
import logging
from abc import ABC, abstractmethod
from datetime import time
from functools import wraps
from typing import Any, Callable, Dict, List, Optional, Union

logger = logging.getLogger(__name__)


class FallbackStrategy(ABC):
    """Abstract base class for fallback strategies"""

    @abstractmethod
    def execute(self, func: Callable, *args, **kwargs) -> Any:
        """Execute function with fallback strategy"""
        pass

    @abstractmethod
    async def execute_async(self, func: Callable, *args, **kwargs) -> Any:
        """Execute async function with fallback strategy"""
        pass


class DefaultValueFallback(FallbackStrategy):
    """Fallback to default value on failure"""

    def __init__(self, default_value: Any, log_warning: bool = True):
        self.default_value = default_value
        self.log_warning = log_warning

    def execute(self, func: Callable, *args, **kwargs) -> Any:
        try:
            return func(*args, **kwargs)
        except Exception as e:
            if self.log_warning:
                logger.warning(
                    f"Function {func.__name__} failed, using default value: {e}"
                )
            return self.default_value

    async def execute_async(self, func: Callable, *args, **kwargs) -> Any:
        try:
            return await func(*args, **kwargs)
        except Exception as e:
            if self.log_warning:
                logger.warning(
                    f"Async function {func.__name__} failed, using default value: {e}"
                )
            return self.default_value


class CacheFallback(FallbackStrategy):
    """Fallback to cached value on failure"""

    def __init__(
        self, cache_provider: Callable[[], Any], refresh_on_failure: bool = False
    ):
        self.cache_provider = cache_provider
        self.refresh_on_failure = refresh_on_failure
        self._cached_value: Optional[Any] = None

    def _get_cached_value(self) -> Any:
        """Get cached value, calling provider if needed"""
        if self._cached_value is None or self.refresh_on_failure:
            self._cached_value = self.cache_provider()
        return self._cached_value

    def execute(self, func: Callable, *args, **kwargs) -> Any:
        try:
            result = func(*args, **kwargs)
            # Update cache with successful result if refresh_on_failure is True
            if self.refresh_on_failure:
                self._cached_value = result
            return result
        except Exception as e:
            logger.warning(f"Function {func.__name__} failed, using cached value: {e}")
            return self._get_cached_value()

    async def execute_async(self, func: Callable, *args, **kwargs) -> Any:
        try:
            result = await func(*args, **kwargs)
            # Update cache with successful result if refresh_on_failure is True
            if self.refresh_on_failure:
                self._cached_value = result
            return result
        except Exception as e:
            logger.warning(
                f"Async function {func.__name__} failed, using cached value: {e}"
            )
            return self._get_cached_value()


class DegradedServiceFallback(FallbackStrategy):
    """Fallback to degraded service mode"""

    def __init__(self, degraded_func: Callable, timeout: float = 5.0):
        self.degraded_func = degraded_func
        self.timeout = timeout

    def execute(self, func: Callable, *args, **kwargs) -> Any:
        try:
            return func(*args, **kwargs)
        except Exception as e:
            logger.warning(
                f"Function {func.__name__} failed, using degraded service: {e}"
            )
            return self.degraded_func(*args, **kwargs)

    async def execute_async(self, func: Callable, *args, **kwargs) -> Any:
        try:
            return await func(*args, **kwargs)
        except Exception as e:
            logger.warning(
                f"Async function {func.__name__} failed, using degraded service: {e}"
            )
            return await self.degraded_func(*args, **kwargs)


class CompositeFallback(FallbackStrategy):
    """Composite fallback with multiple strategies in sequence"""

    def __init__(self, strategies: List[FallbackStrategy]):
        self.strategies = strategies

    def execute(self, func: Callable, *args, **kwargs) -> Any:
        # Try primary function
        try:
            return func(*args, **kwargs)
        except Exception as primary_error:
            logger.warning(f"Primary function {func.__name__} failed: {primary_error}")

            # Try each fallback strategy in order
            for i, strategy in enumerate(self.strategies):
                try:
                    result = strategy.execute(func, *args, **kwargs)
                    logger.info(
                        f"Fallback strategy {i+1} succeeded for {func.__name__}"
                    )
                    return result
                except Exception as fallback_error:
                    logger.warning(
                        f"Fallback strategy {i+1} failed for {func.__name__}: {fallback_error}"
                    )
                    continue

            # All fallbacks failed
            raise RuntimeError(f"All fallback strategies failed for {func.__name__}")

    async def execute_async(self, func: Callable, *args, **kwargs) -> Any:
        # Try primary function
        try:
            return await func(*args, **kwargs)
        except Exception as primary_error:
            logger.warning(
                f"Async primary function {func.__name__} failed: {primary_error}"
            )

            # Try each fallback strategy in order
            for i, strategy in enumerate(self.strategies):
                try:
                    result = await strategy.execute_async(func, *args, **kwargs)
                    logger.info(
                        f"Fallback strategy {i+1} succeeded for {func.__name__}"
                    )
                    return result
                except Exception as fallback_error:
                    logger.warning(
                        f"Fallback strategy {i+1} failed for {func.__name__}: {fallback_error}"
                    )
                    continue

            # All fallbacks failed
            raise RuntimeError(f"All fallback strategies failed for {func.__name__}")


class TimeoutFallback(FallbackStrategy):
    """Fallback on timeout"""

    def __init__(self, fallback_value: Any, timeout: float = 5.0):
        self.fallback_value = fallback_value
        self.timeout = timeout

    def execute(self, func: Callable, *args, **kwargs) -> Any:
        import threading
        from queue import Queue

        result_queue = Queue()
        exception_queue = Queue()

        def worker():
            try:
                result = func(*args, **kwargs)
                result_queue.put(result)
            except Exception as e:
                exception_queue.put(e)

        thread = threading.Thread(target=worker)
        thread.daemon = True
        thread.start()
        thread.join(self.timeout)

        if thread.is_alive():
            logger.warning(f"Function {func.__name__} timed out after {self.timeout}s")
            return self.fallback_value

        if not result_queue.empty():
            return result_queue.get()

        if not exception_queue.empty():
            raise exception_queue.get()

        return self.fallback_value

    async def execute_async(self, func: Callable, *args, **kwargs) -> Any:
        try:
            return await asyncio.wait_for(func(*args, **kwargs), timeout=self.timeout)
        except asyncio.TimeoutError:
            logger.warning(
                f"Async function {func.__name__} timed out after {self.timeout}s"
            )
            return self.fallback_value
        except Exception as e:
            raise e


def with_fallback(
    fallback_strategy: FallbackStrategy, catch_exceptions: tuple = (Exception,)
):
    """
    Decorator for applying fallback strategy to functions
    """

    def decorator(func: Callable):
        @wraps(func)
        def wrapper(*args, **kwargs):
            try:
                return func(*args, **kwargs)
            except catch_exceptions as e:
                logger.warning(f"Function {func.__name__} failed: {e}")
                return fallback_strategy.execute(func, *args, **kwargs)

        return wrapper

    return decorator


def with_async_fallback(
    fallback_strategy: FallbackStrategy, catch_exceptions: tuple = (Exception,)
):
    """
    Decorator for applying fallback strategy to async functions
    """

    def decorator(func: Callable):
        @wraps(func)
        async def wrapper(*args, **kwargs):
            try:
                return await func(*args, **kwargs)
            except catch_exceptions as e:
                logger.warning(f"Async function {func.__name__} failed: {e}")
                return await fallback_strategy.execute_async(func, *args, **kwargs)

        return wrapper

    return decorator


def fallback_with_default(
    default_value: Any, log_warning: bool = True
) -> FallbackStrategy:
    """Helper to create DefaultValueFallback strategy"""
    return DefaultValueFallback(default_value, log_warning)


class FallbackManager:
    """Manager for fallback strategies with monitoring"""

    def __init__(self):
        self.operations: Dict[str, Dict[str, Any]] = {}
        self.fallback_history: List[Dict[str, Any]] = []

    def execute_with_fallback(
        self,
        operation_name: str,
        func: Callable,
        fallback_strategy: FallbackStrategy,
        *args,
        **kwargs,
    ) -> Any:
        """Execute function with fallback and track statistics"""
        start_time = time.time()

        try:
            result = func(*args, **kwargs)
            duration = time.time() - start_time

            self._record_success(operation_name, duration, False)
            return result

        except Exception as e:
            logger.warning(f"Operation '{operation_name}' failed: {e}")

            # Execute fallback
            fallback_start = time.time()
            try:
                result = fallback_strategy.execute(func, *args, **kwargs)
                fallback_duration = time.time() - fallback_start
                total_duration = time.time() - start_time

                self._record_success(operation_name, total_duration, True)
                self._record_fallback(operation_name, str(e), fallback_duration, True)

                return result

            except Exception as fallback_error:
                fallback_duration = time.time() - fallback_start
                total_duration = time.time() - start_time

                self._record_failure(operation_name, total_duration)
                self._record_fallback(operation_name, str(e), fallback_duration, False)

                raise fallback_error

    async def execute_with_fallback_async(
        self,
        operation_name: str,
        func: Callable,
        fallback_strategy: FallbackStrategy,
        *args,
        **kwargs,
    ) -> Any:
        """Execute async function with fallback and track statistics"""
        start_time = time.time()

        try:
            result = await func(*args, **kwargs)
            duration = time.time() - start_time

            self._record_success(operation_name, duration, False)
            return result

        except Exception as e:
            logger.warning(f"Async operation '{operation_name}' failed: {e}")

            # Execute fallback
            fallback_start = time.time()
            try:
                result = await fallback_strategy.execute_async(func, *args, **kwargs)
                fallback_duration = time.time() - fallback_start
                total_duration = time.time() - start_time

                self._record_success(operation_name, total_duration, True)
                self._record_fallback(operation_name, str(e), fallback_duration, True)

                return result

            except Exception as fallback_error:
                fallback_duration = time.time() - fallback_start
                total_duration = time.time() - start_time

                self._record_failure(operation_name, total_duration)
                self._record_fallback(operation_name, str(e), fallback_duration, False)

                raise fallback_error

    def _record_success(
        self, operation_name: str, duration: float, used_fallback: bool
    ):
        """Record successful operation"""
        if operation_name not in self.operations:
            self.operations[operation_name] = {
                "total_calls": 0,
                "successful_calls": 0,
                "failed_calls": 0,
                "fallback_calls": 0,
                "total_duration": 0.0,
            }

        ops = self.operations[operation_name]
        ops["total_calls"] += 1
        ops["successful_calls"] += 1
        ops["total_duration"] += duration

        if used_fallback:
            ops["fallback_calls"] += 1

    def _record_failure(self, operation_name: str, duration: float):
        """Record failed operation"""
        if operation_name not in self.operations:
            self.operations[operation_name] = {
                "total_calls": 0,
                "successful_calls": 0,
                "failed_calls": 0,
                "fallback_calls": 0,
                "total_duration": 0.0,
            }

        ops = self.operations[operation_name]
        ops["total_calls"] += 1
        ops["failed_calls"] += 1
        ops["total_duration"] += duration

    def _record_fallback(
        self, operation_name: str, error: str, duration: float, success: bool
    ):
        """Record fallback execution"""
        self.fallback_history.append(
            {
                "timestamp": time.time(),
                "operation": operation_name,
                "error": error,
                "duration": duration,
                "success": success,
            }
        )

        # Keep only last 1000 entries
        if len(self.fallback_history) > 1000:
            self.fallback_history.pop(0)

    def get_stats(self, operation_name: Optional[str] = None) -> Dict[str, Any]:
        """Get statistics for operation or all operations"""
        if operation_name:
            return self.operations.get(operation_name, {})

        # Aggregate stats
        aggregated = {
            "total_calls": 0,
            "successful_calls": 0,
            "failed_calls": 0,
            "fallback_calls": 0,
            "total_duration": 0.0,
            "operations": {},
        }

        for op_name, stats in self.operations.items():
            aggregated["total_calls"] += stats["total_calls"]
            aggregated["successful_calls"] += stats["successful_calls"]
            aggregated["failed_calls"] += stats["failed_calls"]
            aggregated["fallback_calls"] += stats["fallback_calls"]
            aggregated["total_duration"] += stats["total_duration"]
            aggregated["operations"][op_name] = stats

        if aggregated["total_calls"] > 0:
            aggregated["success_rate"] = (
                aggregated["successful_calls"] / aggregated["total_calls"] * 100
            )
            aggregated["fallback_rate"] = (
                aggregated["fallback_calls"] / aggregated["total_calls"] * 100
            )
            aggregated["average_duration"] = (
                aggregated["total_duration"] / aggregated["total_calls"]
            )

        return aggregated

    def get_recent_fallbacks(self, limit: int = 100) -> List[Dict[str, Any]]:
        """Get recent fallback executions"""
        return self.fallback_history[-limit:] if self.fallback_history else []
