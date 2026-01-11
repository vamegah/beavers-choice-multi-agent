"""
System-level API Routes
"""

import platform
from typing import Any, Dict, Optional

import psutil
from fastapi import APIRouter, Depends, HTTPException, Query, status

from src.api.core.authentication import (
    get_current_user,
    get_optional_user,
    require_permission,
)
from src.api.core.rate_limiter import rate_limit_dependency
from src.api.schemas.response_schemas import (
    HealthCheckResponse,
    ServiceStatusResponse,
    SystemInfoResponse,
)
from src.config.logging import get_logger
from src.config.settings import settings
from src.utils.helpers.datetime_helpers import DateTimeHelper

router = APIRouter()
logger = get_logger(__name__)


@router.get("/health", response_model=HealthCheckResponse)
async def health_check(
    detailed: bool = Query(False, description="Return detailed health information"),
    _: None = Depends(rate_limit_dependency),
):
    """
    System health check endpoint
    """
    try:
        from src.observability.monitoring.health_check import HealthChecker

        health_checker = HealthChecker()
        health_status = await health_checker.check_agent_health(detailed=detailed)

        return HealthCheckResponse(
            status=health_status.get("status", "unknown"),
            timestamp=DateTimeHelper.get_current_time(),
            uptime=health_status.get("uptime", 0),
            version=settings.API_VERSION,
            services=health_status.get("services", {}),
            system_metrics=health_status.get("system_metrics", {}),
            detailed_status=health_status if detailed else None,
        )

    except Exception as e:
        logger.error(f"Health check error: {e}", exc_info=True)
        return HealthCheckResponse(
            status="unhealthy",
            timestamp=DateTimeHelper.get_current_time(),
            version=settings.API_VERSION,
            error_message=str(e),
        )


@router.get("/info", response_model=SystemInfoResponse)
async def get_system_info(
    current_user: Optional[Dict[str, Any]] = Depends(get_optional_user),
):
    """
    Get system information and configuration
    """
    try:
        import os
        import sys

        from src.config.agent_registry import AgentRegistry

        agent_registry = AgentRegistry()

        # Collect system information
        system_info = {
            "platform": platform.system(),
            "platform_release": platform.release(),
            "platform_version": platform.version(),
            "architecture": platform.machine(),
            "processor": platform.processor(),
            "python_version": platform.python_version(),
            "python_implementation": platform.python_implementation(),
        }

        # Collect application information
        app_info = {
            "name": settings.APP_NAME,
            "version": settings.API_VERSION,
            "environment": settings.ENVIRONMENT,
            "debug_mode": settings.DEBUG,
            "host": settings.HOST,
            "port": settings.PORT,
            "database_url": "***REDACTED***" if settings.DATABASE_URL else None,
            "redis_url": "***REDACTED***" if settings.REDIS_URL else None,
        }

        # Collect agent information
        agents = agent_registry.get_all_agents()
        agent_info = {
            "total_agents": len(agents),
            "active_agents": sum(1 for a in agents if a.state.status == "active"),
            "agent_roles": [agent.role.value for agent in agents],
        }

        return SystemInfoResponse(
            success=True,
            system_info=system_info,
            application_info=app_info,
            agent_info=agent_info,
            timestamp=DateTimeHelper.get_current_time(),
            user_access=current_user is not None,
        )

    except Exception as e:
        logger.error(f"Get system info error: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to get system information: {str(e)}",
        )


@router.get("/services", response_model=Dict[str, ServiceStatusResponse])
async def get_service_status(
    current_user: Dict[str, Any] = Depends(get_current_user),
    _: None = Depends(rate_limit_dependency),
):
    """
    Get status of all system services
    """
    try:
        from src.observability.monitoring.health_check import HealthChecker

        health_checker = HealthChecker()
        services_status = await health_checker.check_all_services()

        service_responses = {}
        for service_name, status_info in services_status.items():
            service_responses[service_name] = ServiceStatusResponse(
                service=service_name,
                status=status_info.get("status", "unknown"),
                response_time=status_info.get("response_time"),
                last_check=status_info.get("last_check"),
                details=status_info.get("details", {}),
                error_message=status_info.get("error_message"),
            )

        return service_responses

    except Exception as e:
        logger.error(f"Get service status error: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to get service status: {str(e)}",
        )


@router.get("/metrics", response_model=Dict[str, Any])
async def get_system_metrics(
    current_user: Dict[str, Any] = Depends(get_current_user),
    _: None = Depends(rate_limit_dependency),
):
    """
    Get real-time system metrics
    """
    try:
        import time

        from src.observability.monitoring.metrics import (
            MetricsCollector as SystemMetricsCollector,
        )

        collector = SystemMetricsCollector()
        metrics = await collector.collect_real_time_metrics()

        return {
            "success": True,
            "timestamp": DateTimeHelper.get_current_time(),
            "system": {
                "cpu_percent": psutil.cpu_percent(interval=1),
                "memory_percent": psutil.virtual_memory().percent,
                "disk_usage": psutil.disk_usage("/").percent,
                "boot_time": psutil.boot_time(),
                "uptime": time.time() - psutil.boot_time(),
            },
            "application": {
                "api_requests": metrics.get("api_requests", 0),
                "active_sessions": metrics.get("active_sessions", 0),
                "agent_messages": metrics.get("agent_messages", 0),
                "error_rate": metrics.get("error_rate", 0),
            },
            "network": {
                "bytes_sent": psutil.net_io_counters().bytes_sent,
                "bytes_recv": psutil.net_io_counters().bytes_recv,
                "connections": len(psutil.net_connections()),
            },
        }

    except Exception as e:
        logger.error(f"Get system metrics error: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to get system metrics: {str(e)}",
        )


@router.get("/logs/recent")
async def get_recent_logs(
    log_type: str = Query("application", pattern="^(application|agent|audit|error)$"),
    lines: int = Query(50, ge=1, le=1000),
    current_user: Dict[str, Any] = Depends(require_permission("admin:system")),
    _: None = Depends(rate_limit_dependency),
):
    """
    Get recent system logs
    """
    try:
        import os
        from pathlib import Path

        # Determine log file based on type
        log_files = {
            "application": "app.log",
            "agent": "agent.log",
            "audit": "audit.log",
            "error": "error.log",
        }

        log_file = log_files.get(log_type, "app.log")
        log_path = Path(f"logs/{log_file}")

        if not log_path.exists():
            return {
                "success": True,
                "log_type": log_type,
                "message": f"No log file found for {log_type}",
                "logs": [],
            }

        # Read last N lines
        with open(log_path, "r") as f:
            lines_content = f.readlines()[-lines:]

        # Parse log entries
        logs = []
        for line in lines_content:
            logs.append(line.strip())

        return {
            "success": True,
            "log_type": log_type,
            "total_lines": len(lines_content),
            "file_path": str(log_path),
            "logs": logs,
            "timestamp": DateTimeHelper.get_current_time(),
        }

    except Exception as e:
        logger.error(f"Get recent logs error: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to get recent logs: {str(e)}",
        )


@router.post("/cache/clear")
async def clear_system_cache(
    cache_type: str = Query("all", pattern="^(all|redis|memory|agent)$"),
    current_user: Dict[str, Any] = Depends(require_permission("admin:system")),
    _: None = Depends(rate_limit_dependency),
):
    """
    Clear system cache
    """
    try:
        from src.state_management.store.redis_store import RedisStateStore as RedisStore

        redis_store = RedisStore()

        if cache_type in ["all", "redis"]:
            await redis_store.clear_cache()

        if cache_type in ["all", "memory"]:
            # Clear in-memory caches
            import gc

            gc.collect()

        if cache_type in ["all", "agent"]:
            # Clear agent caches
            from src.config.agent_registry import AgentRegistry

            agent_registry = AgentRegistry()
            agent_registry.clear_agent_caches()

        return {
            "success": True,
            "message": f"Cache cleared: {cache_type}",
            "cache_type": cache_type,
            "cleared_by": current_user.get("id"),
            "timestamp": DateTimeHelper.get_current_time(),
        }

    except Exception as e:
        logger.error(f"Clear cache error: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to clear cache: {str(e)}",
        )


@router.get("/diagnostics")
async def run_diagnostics(
    component: Optional[str] = Query(
        None, description="Specific component to diagnose"
    ),
    current_user: Dict[str, Any] = Depends(require_permission("admin:system")),
    _: None = Depends(rate_limit_dependency),
):
    """
    Run system diagnostics
    """
    try:
        diagnostics = {
            "timestamp": DateTimeHelper.get_current_time(),
            "initiated_by": current_user.get("id"),
            "component": component or "all",
            "results": {},
        }

        # Database diagnostics
        if not component or component == "database":
            try:
                from src.database.core.database import get_session

                async with get_session() as session:
                    # Check connection
                    result = await session.execute("SELECT 1")
                    diagnostics["results"]["database"] = {
                        "status": "healthy" if result else "unhealthy",
                        "connection": "ok",
                        "test_query": "successful",
                    }
            except Exception as e:
                diagnostics["results"]["database"] = {
                    "status": "unhealthy",
                    "error": str(e),
                }

        # Redis diagnostics
        if not component or component == "redis":
            try:
                from src.state_management.store.redis_store import (
                    RedisStateStore as RedisStore,
                )

                redis_store = RedisStore()
                pong = await redis_store.ping()
                diagnostics["results"]["redis"] = {
                    "status": "healthy" if pong else "unhealthy",
                    "connection": "ok" if pong else "failed",
                }
            except Exception as e:
                diagnostics["results"]["redis"] = {
                    "status": "unhealthy",
                    "error": str(e),
                }

        # Agent diagnostics
        if not component or component == "agents":
            try:
                from src.config.agent_registry import AgentRegistry

                agent_registry = AgentRegistry()
                agents = agent_registry.get_all_agents()

                agent_status = []
                for agent in agents:
                    agent_status.append(
                        {
                            "agent_id": agent.agent_id,
                            "name": agent.name,
                            "role": agent.role.value,
                            "status": agent.state.status,
                            "last_activity": agent.state.last_activity,
                        }
                    )

                diagnostics["results"]["agents"] = {
                    "status": "healthy",
                    "total_agents": len(agents),
                    "agent_details": agent_status,
                }
            except Exception as e:
                diagnostics["results"]["agents"] = {
                    "status": "unhealthy",
                    "error": str(e),
                }

        # File system diagnostics
        if not component or component == "filesystem":
            try:
                import os
                import shutil

                # Check log directory
                log_dir = "logs"
                log_dir_exists = os.path.exists(log_dir)
                log_dir_writable = (
                    os.access(log_dir, os.W_OK) if log_dir_exists else False
                )

                # Check data directory
                data_dir = "data"
                data_dir_exists = os.path.exists(data_dir)
                data_dir_writable = (
                    os.access(data_dir, os.W_OK) if data_dir_exists else False
                )

                # Check disk space
                total, used, free = shutil.disk_usage("/")

                diagnostics["results"]["filesystem"] = {
                    "status": "healthy",
                    "log_directory": {
                        "exists": log_dir_exists,
                        "writable": log_dir_writable,
                    },
                    "data_directory": {
                        "exists": data_dir_exists,
                        "writable": data_dir_writable,
                    },
                    "disk_space": {
                        "total_gb": total // (2**30),
                        "used_gb": used // (2**30),
                        "free_gb": free // (2**30),
                        "free_percent": (free / total) * 100,
                    },
                }
            except Exception as e:
                diagnostics["results"]["filesystem"] = {
                    "status": "unhealthy",
                    "error": str(e),
                }

        # Overall status
        all_healthy = all(
            result.get("status") == "healthy"
            for result in diagnostics["results"].values()
        )

        diagnostics["overall_status"] = "healthy" if all_healthy else "unhealthy"
        diagnostics["success"] = True

        return diagnostics

    except Exception as e:
        logger.error(f"Diagnostics error: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to run diagnostics: {str(e)}",
        )


@router.get("/version")
async def get_version_info():
    """
    Get API version information
    """
    return {
        "application": settings.APP_NAME,
        "version": settings.API_VERSION,
        "environment": settings.ENVIRONMENT,
        "build_date": settings.BUILD_DATE,
        "api_base_path": "/api/v1",
        "documentation": "/docs" if settings.ENABLE_DOCS else None,
        "timestamp": DateTimeHelper.get_current_time(),
    }
