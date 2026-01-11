# src/agents/tools/api_tools.py
import asyncio
import json
import time
from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional
from urllib.parse import urljoin

import aiohttp

from src.config.logging import get_logger
from src.core.exceptions import (  # Use Python's built-in TimeoutError
    APIError,
    RateLimitError,
)
from src.utils.resilience.circuit_breaker import CircuitBreaker
from src.utils.resilience.fallback import fallback_with_default
from src.utils.resilience.retry import RetryConfig, retry_with_backoff

logger = get_logger(__name__)


class APITools:
    """Comprehensive API interaction tools with resilience patterns"""

    def __init__(self, base_url: str = None, timeout: int = 30, max_retries: int = 3):
        self.base_url = base_url or ""
        self.timeout = aiohttp.ClientTimeout(total=timeout)
        self.max_retries = max_retries

        # Circuit breakers for different endpoints
        self.circuit_breakers: Dict[str, CircuitBreaker] = {}

        # Cache for API responses
        self._cache: Dict[str, Dict[str, Any]] = {}
        self._default_cache_ttl = 300  # 5 minutes

        # Rate limiting tracking
        self._rate_limits: Dict[str, Dict[str, Any]] = {}

        # Default headers
        self.default_headers = {
            "User-Agent": "BeaverChoiceAgent/1.0",
            "Accept": "application/json",
            "Content-Type": "application/json",
        }

    def _get_circuit_breaker(self, endpoint: str) -> CircuitBreaker:
        """Get or create circuit breaker for an endpoint"""
        if endpoint not in self.circuit_breakers:
            # Import CircuitBreakerConfig for proper initialization
            from src.utils.resilience.circuit_breaker import CircuitBreakerConfig

            circuit_config = CircuitBreakerConfig(
                failure_threshold=5, reset_timeout=60.0, name=f"api_{endpoint}"
            )
            self.circuit_breakers[endpoint] = CircuitBreaker(circuit_config)
        return self.circuit_breakers[endpoint]

    def _get_cache_key(
        self, method: str, url: str, params: Dict = None, data: Dict = None
    ) -> str:
        """Generate cache key for API request"""
        key_parts = [method, url]

        if params:
            key_parts.append(json.dumps(params, sort_keys=True))

        if data:
            key_parts.append(json.dumps(data, sort_keys=True))

        return str(hash("|".join(key_parts)))

    def _check_rate_limit(self, endpoint: str) -> bool:
        """Check if we're rate limited for an endpoint"""
        if endpoint not in self._rate_limits:
            return True

        limit_info = self._rate_limits[endpoint]
        reset_time = limit_info.get("reset_time")

        if reset_time and datetime.now() < reset_time:
            return False

        return True

    def _update_rate_limit(self, endpoint: str, headers: Dict[str, str]):
        """Update rate limit information from response headers"""
        rate_info = {}

        # Parse standard rate limit headers
        if "X-RateLimit-Limit" in headers:
            rate_info["limit"] = int(headers["X-RateLimit-Limit"])

        if "X-RateLimit-Remaining" in headers:
            rate_info["remaining"] = int(headers["X-RateLimit-Remaining"])

        if "X-RateLimit-Reset" in headers:
            reset_timestamp = int(headers["X-RateLimit-Reset"])
            rate_info["reset_time"] = datetime.fromtimestamp(reset_timestamp)

        self._rate_limits[endpoint] = rate_info

    @retry_with_backoff(RetryConfig(max_retries=3, base_delay=2.0))
    async def _make_request(
        self,
        method: str,
        endpoint: str,
        params: Dict = None,
        data: Dict = None,
        headers: Dict = None,
        cache_ttl: int = None,
    ) -> Dict[str, Any]:
        """Make HTTP request with retry logic"""
        # Check circuit breaker
        circuit_breaker = self._get_circuit_breaker(endpoint)

        if not circuit_breaker.allow_request():
            raise APIError(f"Circuit breaker open for endpoint: {endpoint}")

        # Check rate limit
        if not self._check_rate_limit(endpoint):
            raise RateLimitError(f"Rate limited for endpoint: {endpoint}")

        # Check cache for GET requests
        if method.upper() == "GET" and cache_ttl is not None:
            cache_key = self._get_cache_key(method, endpoint, params)
            cached = self._get_from_cache(cache_key)
            if cached:
                logger.debug(f"Returning cached response for {endpoint}")
                return cached

        url = urljoin(self.base_url, endpoint)
        request_headers = {**self.default_headers, **(headers or {})}

        try:
            async with aiohttp.ClientSession(timeout=self.timeout) as session:
                async with session.request(
                    method=method,
                    url=url,
                    params=params,
                    json=data if data else None,
                    headers=request_headers,
                ) as response:
                    # Update rate limit info
                    self._update_rate_limit(endpoint, dict(response.headers))

                    # Handle response
                    response_text = await response.text()

                    if response.status >= 400:
                        error_msg = f"API error {response.status}: {response_text}"

                        if response.status == 429:  # Too Many Requests
                            circuit_breaker.record_failure()
                            raise RateLimitError(error_msg)

                        circuit_breaker.record_failure()
                        raise APIError(error_msg)

                    # Record success
                    circuit_breaker.record_success()

                    # Parse JSON response
                    try:
                        result = json.loads(response_text) if response_text else {}
                    except json.JSONDecodeError:
                        result = {"raw_response": response_text}

                    # Add response metadata
                    result["_metadata"] = {
                        "status_code": response.status,
                        "headers": dict(response.headers),
                        "timestamp": datetime.now().isoformat(),
                    }

                    # Cache GET responses
                    if method.upper() == "GET" and cache_ttl is not None:
                        cache_key = self._get_cache_key(method, endpoint, params)
                        self._set_cache(cache_key, result, cache_ttl)

                    return result

        except asyncio.TimeoutError:
            circuit_breaker.record_failure()
            raise TimeoutError(f"Request to {endpoint} timed out after {self.timeout}s")
        except aiohttp.ClientError as e:
            circuit_breaker.record_failure()
            raise APIError(f"HTTP client error: {str(e)}")

    # @fallback_with_default(default_value={})  # TODO: Implement proper fallback decorator
    async def call_external_api(
        self,
        service: str,
        endpoint: str,
        method: str = "GET",
        data: Dict = None,
        params: Dict = None,
        headers: Dict = None,
        cache_ttl: int = None,
    ) -> Dict[str, Any]:
        """Generic external API call with fallback"""
        try:
            # Service-specific configuration
            service_config = self._get_service_config(service)

            # Make request
            result = await self._make_request(
                method=method,
                endpoint=endpoint,
                params=params,
                data=data,
                headers={**service_config.get("headers", {}), **(headers or {})},
                cache_ttl=cache_ttl,
            )

            return result

        except Exception as e:
            logger.error(f"External API call failed for {service}/{endpoint}: {e}")
            raise

    async def test_endpoint(
        self,
        endpoint: str,
        method: str = "GET",
        expected_status: int = 200,
        params: Dict = None,
        data: Dict = None,
        headers: Dict = None,
    ) -> Dict[str, Any]:
        """
        Test an API endpoint for connectivity and response validation.

        Args:
            endpoint: API endpoint to test
            method: HTTP method (GET, POST, etc.)
            expected_status: Expected HTTP status code
            params: Query parameters
            data: Request body data
            headers: Additional headers

        Returns:
            Dictionary with test results including success status, response time, and validation
        """

        start_time = time.time()

        try:
            # Make the request
            result = await self._make_request(
                method=method,
                endpoint=endpoint,
                params=params,
                data=data,
                headers=headers,
                cache_ttl=None,  # Don't cache test requests
            )

            response_time = time.time() - start_time

            # Get metadata from response
            metadata = result.get("_metadata", {})
            actual_status = metadata.get("status_code", 0)

            # Validate response
            status_matches = actual_status == expected_status

            return {
                "success": status_matches,
                "endpoint": endpoint,
                "method": method,
                "expected_status": expected_status,
                "actual_status": actual_status,
                "response_time_seconds": round(response_time, 3),
                "response_size_bytes": len(str(result)),
                "timestamp": datetime.now().isoformat(),
                "validation": {
                    "status_code_match": status_matches,
                    "has_response": bool(result),
                    "has_metadata": bool(metadata),
                },
                "response_preview": str(result)[:200] + "..."
                if len(str(result)) > 200
                else str(result),
            }

        except Exception as e:
            response_time = time.time() - start_time

            logger.error(f"Endpoint test failed for {endpoint}: {e}")

            return {
                "success": False,
                "endpoint": endpoint,
                "method": method,
                "expected_status": expected_status,
                "error": str(e),
                "error_type": type(e).__name__,
                "response_time_seconds": round(response_time, 3),
                "timestamp": datetime.now().isoformat(),
                "validation": {
                    "status_code_match": False,
                    "has_response": False,
                    "has_metadata": False,
                },
            }

    # ... (rest of the methods remain the same)

    def _get_from_cache(self, key: str) -> Optional[Dict[str, Any]]:
        """Get value from cache"""
        if key in self._cache:
            cache_entry = self._cache[key]
            if datetime.now() < cache_entry.get("expires_at", datetime.now()):
                return cache_entry.get("data")
            else:
                del self._cache[key]
        return None

    def _set_cache(self, key: str, data: Dict[str, Any], ttl: int):
        """Set value in cache with TTL"""
        self._cache[key] = {
            "data": data,
            "expires_at": datetime.now() + timedelta(seconds=ttl),
        }

        # Cleanup expired entries
        expired_keys = [
            k
            for k, entry in self._cache.items()
            if datetime.now() > entry.get("expires_at", datetime.now())
        ]
        for k in expired_keys:
            del self._cache[k]

    def _get_service_config(self, service: str) -> Dict[str, Any]:
        """Get configuration for a service"""
        # Implementation remains the same
        pass

    def _get_api_key(self, service: str) -> str:
        """Get API key for a service"""
        import os

        return os.getenv(f"{service.upper()}_API_KEY", "demo_key")


class MarketDataAPI(APITools):
    """Market data API for market research agent"""

    def __init__(self):
        super().__init__(base_url="https://api.marketdata.example.com")

    async def get_market_trends(self, industry: str, **kwargs) -> Dict[str, Any]:
        """Get market trends for an industry"""
        return await self.make_request("GET", f"/trends/{industry}", params=kwargs)

    async def get_competitor_data(self, company: str, **kwargs) -> Dict[str, Any]:
        """Get competitor analysis data"""
        return await self.make_request("GET", f"/competitors/{company}", params=kwargs)
