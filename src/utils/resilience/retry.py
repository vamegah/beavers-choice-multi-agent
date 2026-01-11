# src/utils/resilience/retry.py
"""
Retry utilities with various backoff strategies
"""
import asyncio
import logging
import time
from dataclasses import dataclass
from enum import Enum
from functools import wraps
from typing import Any, Callable, Dict, List, Optional, Tuple, Type

logger = logging.getLogger(__name__)


class BackoffStrategy(Enum):
    """Backoff strategy types"""

    EXPONENTIAL = "exponential"
    LINEAR = "linear"
    FIBONACCI = "fibonacci"
    CONSTANT = "constant"


@dataclass
class RetryConfig:
    """Configuration for retry behavior"""

    max_retries: int = 3
    base_delay: float = 1.0
    max_delay: float = 30.0
    backoff_strategy: BackoffStrategy = BackoffStrategy.EXPONENTIAL
    jitter: bool = True
    retry_on_exceptions: Tuple[Type[Exception], ...] = (Exception,)
    retry_on_result: Optional[Callable[[Any], bool]] = None

    def get_backoff_calculator(self):
        """Get backoff calculator based on strategy"""
        if self.backoff_strategy == BackoffStrategy.EXPONENTIAL:
            return ExponentialBackoff(self.base_delay, self.max_delay, self.jitter)
        elif self.backoff_strategy == BackoffStrategy.LINEAR:
            return LinearBackoff(self.base_delay, self.max_delay, self.jitter)
        elif self.backoff_strategy == BackoffStrategy.FIBONACCI:
            return FibonacciBackoff(self.base_delay, self.max_delay, self.jitter)
        else:  # CONSTANT
            return ConstantBackoff(self.base_delay, self.jitter)


class BackoffCalculator:
    """Base class for backoff calculators"""

    def __init__(self, base_delay: float, max_delay: float, jitter: bool = True):
        self.base_delay = base_delay
        self.max_delay = max_delay
        self.jitter = jitter

    def calculate(self, attempt: int) -> float:
        """Calculate delay for given attempt"""
        delay = self._calculate_delay(attempt)
        delay = min(delay, self.max_delay)

        if self.jitter:
            # Add ±10% jitter
            import random

            jitter = random.uniform(-0.1, 0.1)
            delay = delay * (1 + jitter)

        return max(0, delay)

    def _calculate_delay(self, attempt: int) -> float:
        """To be implemented by subclasses"""
        raise NotImplementedError


class ExponentialBackoff(BackoffCalculator):
    """Exponential backoff calculator"""

    def _calculate_delay(self, attempt: int) -> float:
        return self.base_delay * (2 ** (attempt - 1))


class LinearBackoff(BackoffCalculator):
    """Linear backoff calculator"""

    def _calculate_delay(self, attempt: int) -> float:
        return self.base_delay * attempt


class FibonacciBackoff(BackoffCalculator):
    """Fibonacci backoff calculator"""

    def __init__(self, base_delay: float, max_delay: float, jitter: bool = True):
        super().__init__(base_delay, max_delay, jitter)
        self._fib_cache = {0: 0, 1: 1}

    def _fib(self, n: int) -> int:
        """Calculate Fibonacci number"""
        if n in self._fib_cache:
            return self._fib_cache[n]

        result = self._fib(n - 1) + self._fib(n - 2)
        self._fib_cache[n] = result
        return result

    def _calculate_delay(self, attempt: int) -> float:
        return self.base_delay * self._fib(attempt)


class ConstantBackoff(BackoffCalculator):
    """Constant backoff calculator"""

    def _calculate_delay(self, attempt: int) -> float:
        return self.base_delay


def retry_with_backoff(config: Optional[RetryConfig] = None):
    """
    Decorator for retrying functions with configurable backoff
    """
    if config is None:
        config = RetryConfig()

    def decorator(func: Callable):
        @wraps(func)
        def wrapper(*args, **kwargs):
            backoff_calc = config.get_backoff_calculator()
            last_exception = None

            for attempt in range(1, config.max_retries + 1):
                try:
                    result = func(*args, **kwargs)

                    # Check if result should trigger retry
                    if config.retry_on_result and config.retry_on_result(result):
                        if attempt < config.max_retries:
                            delay = backoff_calc.calculate(attempt)
                            logger.warning(
                                f"Retry condition met for {func.__name__}, "
                                f"attempt {attempt}/{config.max_retries}, "
                                f"retrying in {delay:.2f}s"
                            )
                            time.sleep(delay)
                            continue
                        else:
                            logger.error(
                                f"Max retries exceeded for {func.__name__} "
                                f"due to result condition"
                            )
                            return result

                    # Success
                    if attempt > 1:
                        logger.info(
                            f"{func.__name__} succeeded after {attempt} attempts"
                        )
                    return result

                except config.retry_on_exceptions as e:
                    last_exception = e

                    if attempt < config.max_retries:
                        delay = backoff_calc.calculate(attempt)
                        logger.warning(
                            f"Exception in {func.__name__}: {e}, "
                            f"attempt {attempt}/{config.max_retries}, "
                            f"retrying in {delay:.2f}s"
                        )
                        time.sleep(delay)
                    else:
                        logger.error(f"Max retries exceeded for {func.__name__}: {e}")
                        raise

            # This should never be reached
            raise last_exception or RuntimeError(f"Failed to execute {func.__name__}")

        return wrapper

    return decorator


def async_retry_with_backoff(config: Optional[RetryConfig] = None):
    """
    Decorator for retrying async functions with configurable backoff
    """
    if config is None:
        config = RetryConfig()

    def decorator(func: Callable):
        @wraps(func)
        async def wrapper(*args, **kwargs):
            backoff_calc = config.get_backoff_calculator()
            last_exception = None

            for attempt in range(1, config.max_retries + 1):
                try:
                    result = await func(*args, **kwargs)

                    # Check if result should trigger retry
                    if config.retry_on_result and config.retry_on_result(result):
                        if attempt < config.max_retries:
                            delay = backoff_calc.calculate(attempt)
                            logger.warning(
                                f"Retry condition met for {func.__name__}, "
                                f"attempt {attempt}/{config.max_retries}, "
                                f"retrying in {delay:.2f}s"
                            )
                            await asyncio.sleep(delay)
                            continue
                        else:
                            logger.error(
                                f"Max retries exceeded for {func.__name__} "
                                f"due to result condition"
                            )
                            return result

                    # Success
                    if attempt > 1:
                        logger.info(
                            f"{func.__name__} succeeded after {attempt} attempts"
                        )
                    return result

                except config.retry_on_exceptions as e:
                    last_exception = e

                    if attempt < config.max_retries:
                        delay = backoff_calc.calculate(attempt)
                        logger.warning(
                            f"Exception in {func.__name__}: {e}, "
                            f"attempt {attempt}/{config.max_retries}, "
                            f"retrying in {delay:.2f}s"
                        )
                        await asyncio.sleep(delay)
                    else:
                        logger.error(f"Max retries exceeded for {func.__name__}: {e}")
                        raise

            # This should never be reached
            raise last_exception or RuntimeError(f"Failed to execute {func.__name__}")

        return wrapper

    return decorator


class RetryManager:
    """Manager for retry operations with statistics"""

    def __init__(self):
        self.stats: Dict[str, Dict[str, Any]] = {}

    def track_operation(self, operation_name: str):
        """Track statistics for an operation"""
        if operation_name not in self.stats:
            self.stats[operation_name] = {
                "total_calls": 0,
                "successful_calls": 0,
                "failed_calls": 0,
                "retried_calls": 0,
                "total_retries": 0,
                "total_latency": 0.0,
            }

        return self.stats[operation_name]

    def record_success(self, operation_name: str, attempts: int, latency: float):
        """Record successful operation"""
        stats = self.track_operation(operation_name)
        stats["total_calls"] += 1
        stats["successful_calls"] += 1
        stats["retried_calls"] += 1 if attempts > 1 else 0
        stats["total_retries"] += attempts - 1
        stats["total_latency"] += latency

    def record_failure(self, operation_name: str, attempts: int, latency: float):
        """Record failed operation"""
        stats = self.track_operation(operation_name)
        stats["total_calls"] += 1
        stats["failed_calls"] += 1
        stats["retried_calls"] += 1 if attempts > 1 else 0
        stats["total_retries"] += attempts - 1
        stats["total_latency"] += latency

    def get_stats(self, operation_name: Optional[str] = None) -> Dict[str, Any]:
        """Get statistics for operation or all operations"""
        if operation_name:
            return self.stats.get(operation_name, {})

        # Aggregate stats
        aggregated = {
            "total_calls": 0,
            "successful_calls": 0,
            "failed_calls": 0,
            "retried_calls": 0,
            "total_retries": 0,
            "total_latency": 0.0,
            "operations": {},
        }

        for op_name, stats in self.stats.items():
            aggregated["total_calls"] += stats["total_calls"]
            aggregated["successful_calls"] += stats["successful_calls"]
            aggregated["failed_calls"] += stats["failed_calls"]
            aggregated["retried_calls"] += stats["retried_calls"]
            aggregated["total_retries"] += stats["total_retries"]
            aggregated["total_latency"] += stats["total_latency"]
            aggregated["operations"][op_name] = stats

        if aggregated["total_calls"] > 0:
            aggregated["success_rate"] = (
                aggregated["successful_calls"] / aggregated["total_calls"] * 100
            )
            aggregated["average_retries"] = (
                aggregated["total_retries"] / aggregated["total_calls"]
            )
            aggregated["average_latency"] = (
                aggregated["total_latency"] / aggregated["total_calls"]
            )

        return aggregated
