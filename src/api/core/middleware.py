"""
Custom middleware for the API
"""

import json
import time
from typing import Any, Callable, Dict

from fastapi import Request, Response
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.types import ASGIApp

from src.config.logging import get_logger
from src.core.exceptions import APIException
from src.utils.helpers.datetime_helpers import DateTimeHelper

logger = get_logger(__name__)


class LoggingMiddleware(BaseHTTPMiddleware):
    """
    Middleware for structured request/response logging
    """

    async def dispatch(self, request: Request, call_next: Callable) -> Response:
        # Start timer
        start_time = time.time()

        # Log request
        request_body = await self._get_request_body(request)

        logger.info(
            "API Request",
            method=request.method,
            url=str(request.url),
            client_host=request.client.host if request.client else "unknown",
            user_agent=request.headers.get("user-agent", ""),
            request_body=request_body,
        )

        try:
            # Process request
            response = await call_next(request)

            # Calculate processing time
            process_time = time.time() - start_time

            # Log response
            logger.info(
                "API Response",
                method=request.method,
                url=str(request.url),
                status_code=response.status_code,
                process_time_ms=round(process_time * 1000, 2),
            )

            # Add timing header
            response.headers["X-Process-Time"] = str(process_time)

            return response

        except Exception as exc:
            # Log error
            process_time = time.time() - start_time
            logger.error(
                "API Error",
                method=request.method,
                url=str(request.url),
                error=str(exc),
                process_time_ms=round(process_time * 1000, 2),
                exc_info=True,
            )
            raise

    async def _get_request_body(self, request: Request) -> Dict[str, Any]:
        """
        Safely extract request body for logging
        """
        try:
            if request.method in ["POST", "PUT", "PATCH"]:
                body = await request.json()
                # Sanitize sensitive data
                return self._sanitize_body(body)
        except:
            pass
        return {}

    def _sanitize_body(self, body: Dict[str, Any]) -> Dict[str, Any]:
        """
        Remove sensitive information from request body
        """
        sensitive_fields = ["password", "token", "secret", "api_key", "credit_card"]
        sanitized = body.copy()

        for field in sensitive_fields:
            if field in sanitized:
                sanitized[field] = "***REDACTED***"

        return sanitized


class TimingMiddleware(BaseHTTPMiddleware):
    """
    Middleware for tracking request timing
    """

    async def dispatch(self, request: Request, call_next: Callable) -> Response:
        start_time = time.time()

        response = await call_next(request)

        # Add timing headers
        process_time = time.time() - start_time
        response.headers["X-Response-Time"] = str(process_time)
        response.headers["X-Request-Start"] = str(start_time)

        return response


class ErrorHandlingMiddleware(BaseHTTPMiddleware):
    """
    Middleware for consistent error handling
    """

    async def dispatch(self, request: Request, call_next: Callable) -> Response:
        try:
            response = await call_next(request)
            return response
        except APIException as exc:
            # Handle custom API exceptions
            from fastapi.responses import JSONResponse

            return JSONResponse(
                status_code=exc.status_code,
                content={
                    "error": exc.error_type,
                    "message": exc.message,
                    "details": exc.details,
                    "timestamp": DateTimeHelper.get_current_time(),
                },
            )
        except Exception as exc:
            # Handle unexpected errors
            logger.error(
                "Unexpected API Error",
                method=request.method,
                url=str(request.url),
                error=str(exc),
                exc_info=True,
            )

            from fastapi.responses import JSONResponse

            return JSONResponse(
                status_code=500,
                content={
                    "error": "Internal Server Error",
                    "message": "An unexpected error occurred",
                    "timestamp": DateTimeHelper.get_current_time(),
                    "request_id": request.state.get("request_id", "unknown"),
                },
            )


class RequestIDMiddleware(BaseHTTPMiddleware):
    """
    Middleware to add request ID to all requests
    """

    async def dispatch(self, request: Request, call_next: Callable) -> Response:
        import uuid

        # Generate or extract request ID
        request_id = request.headers.get("X-Request-ID", str(uuid.uuid4()))

        # Add to request state
        request.state.request_id = request_id

        # Process request
        response = await call_next(request)

        # Add request ID to response headers
        response.headers["X-Request-ID"] = request_id

        return response


# Export middleware setup function
def setup_middleware(app: ASGIApp) -> ASGIApp:
    """
    Apply all middleware to the application
    """
    # Note: In FastAPI, middleware is added via app.add_middleware()
    # This function is for alternative setups
    return app
