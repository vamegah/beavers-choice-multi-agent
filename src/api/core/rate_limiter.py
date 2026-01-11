"""
Rate limiting implementation for API endpoints
"""

import time
from typing import Any, Dict, List, Optional, Tuple

from fastapi import HTTPException, status
from fastapi.params import Depends
from starlette.requests import Request

from src.api.core.authentication import get_optional_user
from src.config.logging import get_logger
from src.config.settings import settings
from src.core.exceptions import RateLimitException

logger = get_logger(__name__)


class RateLimiter:
    """
    Rate limiter with sliding window algorithm
    """

    def __init__(self):
        # Store rate limit data: {key: [(timestamp, count), ...]}
        self.requests: Dict[str, List[Tuple[float, int]]] = {}

        # Rate limit configurations
        self.default_limit = settings.RATE_LIMIT_DEFAULT
        self.window_seconds = settings.RATE_LIMIT_WINDOW

        # Endpoint-specific limits
        self.endpoint_limits = {
            "/api/v1/agents/chat": {"limit": 30, "window": 60},  # 30/min
            "/api/v1/sales/quotes": {"limit": 100, "window": 3600},  # 100/hour
            "/api/v1/admin/*": {"limit": 10, "window": 60},  # 10/min for admin
        }

        # User tier limits
        self.user_tier_limits = {
            "free": {"limit": 100, "window": 3600},
            "basic": {"limit": 1000, "window": 3600},
            "premium": {"limit": 10000, "window": 3600},
            "enterprise": {"limit": 100000, "window": 3600},
        }

    async def check_rate_limit(
        self,
        request: Request,
        user_id: Optional[str] = None,
        endpoint: Optional[str] = None,
    ) -> bool:
        """
        Check if request is within rate limits
        """
        # Get rate limit key
        key = self._get_rate_limit_key(request, user_id, endpoint)

        # Get limit configuration
        limit_config = self._get_limit_config(request, user_id, endpoint)
        limit = limit_config["limit"]
        window = limit_config["window"]

        # Clean old requests
        self._clean_old_requests(key, window)

        # Count requests in window
        current_count = self._count_requests_in_window(key, window)

        # Check if limit exceeded
        if current_count >= limit:
            # Calculate retry after
            retry_after = self._get_retry_after(key, window)

            # Log rate limit hit
            logger.warning(
                "Rate limit exceeded",
                key=key,
                limit=limit,
                window=window,
                current_count=current_count,
                retry_after=retry_after,
                client_ip=request.client.host if request.client else "unknown",
            )

            raise RateLimitException(
                message=f"Rate limit exceeded. Limit: {limit} per {window}s",
                retry_after=retry_after,
            )

        # Add request to counter
        self._add_request(key)

        # Add rate limit headers
        self._add_rate_limit_headers(request, current_count, limit, window)

        return True

    def _get_rate_limit_key(
        self, request: Request, user_id: Optional[str], endpoint: Optional[str]
    ) -> str:
        """
        Generate rate limit key
        """
        client_ip = request.client.host if request.client else "unknown"

        if user_id:
            # User-based rate limiting
            return f"user:{user_id}:{endpoint or request.url.path}"
        else:
            # IP-based rate limiting
            return f"ip:{client_ip}:{endpoint or request.url.path}"

    def _get_limit_config(
        self, request: Request, user_id: Optional[str], endpoint: Optional[str]
    ) -> Dict[str, int]:
        """
        Get rate limit configuration for the request
        """
        # Check endpoint-specific limits
        path = endpoint or request.url.path
        for endpoint_pattern, config in self.endpoint_limits.items():
            if self._match_endpoint_pattern(path, endpoint_pattern):
                return config

        # Check user tier if user is authenticated
        if user_id:
            # In real implementation, get user tier from database
            user_tier = "basic"  # Default
            if user_tier in self.user_tier_limits:
                return self.user_tier_limits[user_tier]

        # Return default
        return {"limit": self.default_limit, "window": self.window_seconds}

    def _match_endpoint_pattern(self, path: str, pattern: str) -> bool:
        """
        Match endpoint path against pattern
        """
        if pattern.endswith("/*"):
            return path.startswith(pattern[:-1])
        return path == pattern

    def _clean_old_requests(self, key: str, window: int) -> None:
        """
        Remove requests older than the window
        """
        if key not in self.requests:
            return

        current_time = time.time()
        cutoff_time = current_time - window

        # Keep only recent requests
        self.requests[key] = [req for req in self.requests[key] if req[0] > cutoff_time]

    def _count_requests_in_window(self, key: str, window: int) -> int:
        """
        Count requests in the sliding window
        """
        if key not in self.requests:
            return 0

        current_time = time.time()
        cutoff_time = current_time - window

        count = 0
        for timestamp, request_count in self.requests[key]:
            if timestamp > cutoff_time:
                count += request_count

        return count

    def _get_retry_after(self, key: str, window: int) -> int:
        """
        Calculate retry after time in seconds
        """
        if key not in self.requests or not self.requests[key]:
            return window

        # Get oldest request timestamp
        oldest_timestamp = min(req[0] for req in self.requests[key])
        current_time = time.time()

        # Calculate when the window will reset
        window_end = oldest_timestamp + window
        retry_after = max(0, int(window_end - current_time))

        return retry_after

    def _add_request(self, key: str) -> None:
        """
        Add a request to the counter
        """
        current_time = time.time()

        if key not in self.requests:
            self.requests[key] = []

        # Add request with current timestamp
        self.requests[key].append((current_time, 1))

    def _add_rate_limit_headers(
        self, request: Request, current_count: int, limit: int, window: int
    ) -> None:
        """
        Add rate limit headers to response
        """
        # Note: Headers need to be added to response
        # This is handled in the middleware

        remaining = max(0, limit - current_count - 1)
        reset_time = int(time.time() + window)

        # Store in request state for middleware to add to response
        request.state.rate_limit = {
            "limit": limit,
            "remaining": remaining,
            "reset": reset_time,
            "window": window,
        }

    def get_rate_limit_info(self, key: str) -> Dict[str, Any]:
        """
        Get current rate limit information for a key
        """
        if key not in self.requests:
            return {"current": 0, "limit": self.default_limit}

        # Count all requests (no window filtering)
        current_count = sum(req[1] for req in self.requests[key])

        return {
            "current": current_count,
            "limit": self.default_limit,
            "requests": self.requests[key],
        }

    async def reset_rate_limit(self, key: str) -> bool:
        """
        Reset rate limit for a specific key
        """
        if key in self.requests:
            del self.requests[key]
            logger.info(f"Rate limit reset for key: {key}")
            return True
        return False


# Dependency for rate limiting
async def rate_limit_dependency(
    request: Request,
    current_user: Optional[Dict[str, Any]] = Depends(get_optional_user),
) -> None:
    """
    Dependency to apply rate limiting
    """
    from src.api.core.app import rate_limiter

    if not rate_limiter:
        return

    user_id = current_user.get("id") if current_user else None

    try:
        await rate_limiter.check_rate_limit(
            request=request, user_id=user_id, endpoint=request.url.path
        )
    except RateLimitException as e:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=str(e),
            headers={"Retry-After": str(e.retry_after)},
        )
