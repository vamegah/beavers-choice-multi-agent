"""
FastAPI application setup and configuration
"""

from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from fastapi.middleware.gzip import GZipMiddleware
import uvicorn
from typing import Dict, Any, Optional

from src.config.settings import settings
from src.api.core.middleware import (
    LoggingMiddleware,
    TimingMiddleware,
    ErrorHandlingMiddleware,
)
from src.api.core.authentication import AuthManager
from src.api.core.rate_limiter import RateLimiter
from src.api.routes import (
    agent_routes,
    sales_routes,
    support_routes,
    admin_routes,
    system_routes,
)
from src.observability.monitoring.health_check import HealthChecker
from src.utils.helpers.datetime_helpers import DateTimeHelper

# Global instances
auth_manager: Optional[AuthManager] = None
rate_limiter: Optional[RateLimiter] = None
health_checker: Optional[HealthChecker] = None


@asynccontextmanager
async def lifespan(app: FastAPI):
    """
    Lifespan context manager for startup/shutdown events
    """
    # Startup
    global auth_manager, rate_limiter, health_checker

    print(f"🚀 Starting {settings.APP_NAME} API v{settings.API_VERSION}")
    print(f"📅 Started at: {DateTimeHelper.get_current_time()}")

    # Initialize core components
    auth_manager = AuthManager()
    rate_limiter = RateLimiter()
    health_checker = HealthChecker()

    # Start health checker
    await health_checker.start()

    # Load routes
    await load_routes(app)

    yield

    # Shutdown
    print("🛑 Shutting down API...")
    if health_checker:
        await health_checker.stop()

    print("✅ API shutdown complete")


def create_app() -> FastAPI:
    """
    Create and configure FastAPI application
    """
    app = FastAPI(
        title=settings.APP_NAME,
        version=settings.APP_VERSION,
        description="Multi-Agent System API for Paper Company Sales Team",
        docs_url="/docs" if settings.DEBUG else None,
        redoc_url="/redoc" if settings.DEBUG else None,
        openapi_url="/openapi.json" if settings.DEBUG else None,
        lifespan=lifespan,
        debug=settings.DEBUG,
    )

    # Configure CORS
    if settings.DEBUG:  # Allow CORS in debug mode
        app.add_middleware(
            CORSMiddleware,
            allow_origins=["http://localhost:3000", "http://127.0.0.1:3000"],
            allow_credentials=True,
            allow_methods=["*"],
            allow_headers=["*"],
        )

    # Add security middleware
    if hasattr(settings, "ALLOWED_HOSTS"):
        app.add_middleware(TrustedHostMiddleware, allowed_hosts=settings.ALLOWED_HOSTS)
    else:
        app.add_middleware(
            TrustedHostMiddleware, allowed_hosts=["*"]
        )  # Allow all in dev

    # Add compression middleware
    app.add_middleware(GZipMiddleware, minimum_size=1000)

    # Add custom middleware
    app.add_middleware(LoggingMiddleware)
    app.add_middleware(TimingMiddleware)
    app.add_middleware(ErrorHandlingMiddleware)

    # Include routers
    setup_routers(app)

    # Add exception handlers
    setup_exception_handlers(app)

    return app


def setup_routers(app: FastAPI) -> None:
    """
    Set up all API routers
    """
    # Agent endpoints
    app.include_router(agent_routes.router, prefix="/api/v1/agents", tags=["Agents"])

    # Sales endpoints
    app.include_router(sales_routes.router, prefix="/api/v1/sales", tags=["Sales"])

    # Support endpoints
    app.include_router(
        support_routes.router, prefix="/api/v1/support", tags=["Support"]
    )

    # Admin endpoints
    app.include_router(
        admin_routes.router, prefix="/api/v1/admin", tags=["Administration"]
    )

    # System endpoints
    app.include_router(system_routes.router, prefix="/api/v1/system", tags=["System"])


def setup_exception_handlers(app: FastAPI) -> None:
    """
    Set up custom exception handlers
    """
    from src.core.exceptions import (
        AgentException,
        AuthenticationException,
        RateLimitException,
        ValidationException,
        NotFoundException,
    )

    from fastapi import Request
    from fastapi.responses import JSONResponse

    @app.exception_handler(AgentException)
    async def agent_exception_handler(request: Request, exc: AgentException):
        return JSONResponse(
            status_code=500,
            content={
                "error": "Agent Error",
                "message": str(exc),
                "agent_id": exc.agent_id,
                "timestamp": DateTimeHelper.get_current_time(),
            },
        )

    @app.exception_handler(AuthenticationException)
    async def auth_exception_handler(request: Request, exc: AuthenticationException):
        return JSONResponse(
            status_code=401,
            content={
                "error": "Authentication Error",
                "message": str(exc),
                "timestamp": DateTimeHelper.get_current_time(),
            },
        )

    @app.exception_handler(RateLimitException)
    async def rate_limit_handler(request: Request, exc: RateLimitException):
        return JSONResponse(
            status_code=429,
            content={
                "error": "Rate Limit Exceeded",
                "message": str(exc),
                "retry_after": exc.retry_after,
                "timestamp": DateTimeHelper.get_current_time(),
            },
        )

    @app.exception_handler(ValidationException)
    async def validation_handler(request: Request, exc: ValidationException):
        return JSONResponse(
            status_code=422,
            content={
                "error": "Validation Error",
                "message": str(exc),
                "details": exc.details,
                "timestamp": DateTimeHelper.get_current_time(),
            },
        )

    @app.exception_handler(NotFoundException)
    async def not_found_handler(request: Request, exc: NotFoundException):
        return JSONResponse(
            status_code=404,
            content={
                "error": "Not Found",
                "message": str(exc),
                "resource": exc.resource,
                "timestamp": DateTimeHelper.get_current_time(),
            },
        )


async def load_routes(app: FastAPI) -> None:
    """
    Load and initialize route dependencies
    """
    # This would initialize route-specific dependencies
    pass


# Create the main app instance
app = create_app()

if __name__ == "__main__":
    uvicorn.run(
        "src.api.core.app:app",
        host=settings.HOST,
        port=settings.PORT,
        reload=settings.DEBUG,
        log_level=settings.LOG_LEVEL.lower(),
        workers=settings.WORKERS,
    )
