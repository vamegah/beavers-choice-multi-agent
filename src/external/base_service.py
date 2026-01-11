# src/external/base_service.py
"""
Base class for all external service integrations.
Provides common functionality like retries, circuit breaking, and logging.
"""

import asyncio
import json
import logging
import time
from abc import ABC, abstractmethod
from datetime import datetime, timedelta
from enum import Enum
from functools import wraps
from typing import Any, Dict, Generic, List, Optional, TypeVar

import aiohttp
from pydantic import BaseModel, Field

from ..utils.helpers.datetime_helpers import DateTimeHelper
from ..utils.resilience.circuit_breaker import CircuitBreaker
from ..utils.resilience.retry import RetryConfig
from ..utils.resilience.retry import async_retry_with_backoff as async_retry

logger = logging.getLogger(__name__)

T = TypeVar("T", bound=BaseModel)


class ServiceStatus(str, Enum):
    """Status of external service"""

    HEALTHY = "healthy"
    DEGRADED = "degraded"
    UNHEALTHY = "unhealthy"
    OFFLINE = "offline"


class ServiceConfig(BaseModel):
    """Configuration for external services"""

    base_url: str
    api_key: Optional[str] = None
    api_secret: Optional[str] = None
    timeout: int = 30
    max_retries: int = 3
    retry_delay: float = 1.0
    circuit_breaker_threshold: int = 5
    circuit_breaker_timeout: int = 60


class ExternalServiceError(Exception):
    """Base exception for external service errors"""

    def __init__(
        self, service_name: str, message: str, status_code: Optional[int] = None
    ):
        self.service_name = service_name
        self.status_code = status_code
        self.message = message
        super().__init__(f"{service_name} error: {message}")


class RateLimitError(ExternalServiceError):
    """Rate limit exceeded error"""

    pass


class AuthenticationError(ExternalServiceError):
    """Authentication failed error"""

    pass


class ServiceUnavailableError(ExternalServiceError):
    """Service unavailable error"""

    pass


class BaseExternalService(ABC, Generic[T]):
    """
    Base class for external service integrations.
    Implements retry logic, circuit breaking, and common HTTP operations.
    """

    def __init__(self, config: ServiceConfig, service_name: str):
        self.config = config
        self.service_name = service_name

        # Import CircuitBreakerConfig for proper initialization
        from ..utils.resilience.circuit_breaker import CircuitBreakerConfig

        circuit_config = CircuitBreakerConfig(
            failure_threshold=config.circuit_breaker_threshold,
            reset_timeout=config.circuit_breaker_timeout,
            name=service_name,
        )
        self.circuit_breaker = CircuitBreaker(circuit_config)
        self.session: Optional[aiohttp.ClientSession] = None
        self.status: ServiceStatus = ServiceStatus.HEALTHY
        self.last_health_check: Optional[datetime] = None
        self.error_count = 0
        self.success_count = 0

    async def initialize(self):
        """Initialize the service (create session, test connection)"""
        try:
            self.session = aiohttp.ClientSession(
                timeout=aiohttp.ClientTimeout(total=self.config.timeout),
                headers=self._get_default_headers(),
            )

            # Test connection
            await self.health_check()
            logger.info(f"{self.service_name} initialized successfully")

        except Exception as e:
            logger.error(f"Failed to initialize {self.service_name}: {e}")
            raise

    async def cleanup(self):
        """Clean up resources"""
        if self.session:
            await self.session.close()
            self.session = None

    async def health_check(self) -> bool:
        """Perform health check on the service"""
        try:
            if not self.session:
                return False

            start_time = time.time()
            response = await self.session.get(
                f"{self.config.base_url}/health", ssl=False
            )
            response_time = time.time() - start_time

            if response.status == 200:
                self.status = ServiceStatus.HEALTHY
                self.last_health_check = DateTimeHelper.utc_now()
                logger.debug(
                    f"{self.service_name} health check passed in {response_time:.2f}s"
                )
                return True
            else:
                self.status = ServiceStatus.UNHEALTHY
                logger.warning(
                    f"{self.service_name} health check failed: {response.status}"
                )
                return False

        except Exception as e:
            self.status = ServiceStatus.OFFLINE
            logger.error(f"{self.service_name} health check error: {e}")
            return False

    def get_status(self) -> Dict[str, Any]:
        """Get service status"""
        return {
            "service": self.service_name,
            "status": self.status.value,
            "last_health_check": (
                self.last_health_check.isoformat() if self.last_health_check else None
            ),
            "success_count": self.success_count,
            "error_count": self.error_count,
            "success_rate": self.success_count
            / max(self.success_count + self.error_count, 1),
        }

    @async_retry(
        RetryConfig(
            max_retries=3,
            base_delay=1.0,
            retry_on_exceptions=(aiohttp.ClientError, asyncio.TimeoutError),
        )
    )
    async def _make_request(
        self,
        method: str,
        endpoint: str,
        data: Optional[Dict[str, Any]] = None,
        params: Optional[Dict[str, Any]] = None,
        headers: Optional[Dict[str, str]] = None,
    ) -> Dict[str, Any]:
        """Make HTTP request with retry logic and circuit breaking"""

        # Check circuit breaker
        if not self.circuit_breaker.allow_request():
            raise ServiceUnavailableError(self.service_name, "Circuit breaker is open")

        if not self.session:
            raise RuntimeError(f"{self.service_name} not initialized")

        url = f"{self.config.base_url}{endpoint}"
        request_headers = self._get_default_headers()
        if headers:
            request_headers.update(headers)

        try:
            logger.debug(f"{self.service_name} {method} {url}")

            async with self.session.request(
                method=method,
                url=url,
                json=data,
                params=params,
                headers=request_headers,
                ssl=False,
            ) as response:
                response_data = await self._handle_response(response)
                self.circuit_breaker.record_success()
                self.success_count += 1

                return response_data

        except Exception as e:
            self.circuit_breaker.record_failure()
            self.error_count += 1
            logger.error(f"{self.service_name} request failed: {e}")
            raise

    async def _handle_response(
        self, response: aiohttp.ClientResponse
    ) -> Dict[str, Any]:
        """Handle HTTP response"""
        if response.status == 200:
            return await response.json()
        elif response.status == 401:
            raise AuthenticationError(
                self.service_name, "Authentication failed", response.status
            )
        elif response.status == 429:
            raise RateLimitError(
                self.service_name, "Rate limit exceeded", response.status
            )
        elif response.status >= 500:
            raise ServiceUnavailableError(
                self.service_name,
                f"Service unavailable: {response.status}",
                response.status,
            )
        else:
            error_text = await response.text()
            raise ExternalServiceError(
                self.service_name,
                f"Request failed: {response.status} - {error_text}",
                response.status,
            )

    def _get_default_headers(self) -> Dict[str, str]:
        """Get default headers for requests"""
        headers = {
            "Content-Type": "application/json",
            "User-Agent": f"BeaversChoice/{self.service_name}",
        }

        if self.config.api_key:
            headers["Authorization"] = f"Bearer {self.config.api_key}"

        return headers

    @abstractmethod
    async def send_email(self, *args, **kwargs) -> Any:
        """Send method to be implemented by specific services"""
        pass

    async def __aenter__(self):
        await self.initialize()
        return self

    async def __aexit__(self, exc_type, exc_val, exc_tb):
        await self.cleanup()
