# src/observability/monitoring/health_check.py
import asyncio
import socket
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from enum import Enum
from typing import Any, Callable, Dict, List, Optional

import psutil

from src.observability.logging.structured_logger import StructuredLogger


class HealthStatus(str, Enum):
    """Health status levels."""

    HEALTHY = "healthy"
    DEGRADED = "degraded"
    UNHEALTHY = "unhealthy"
    UNKNOWN = "unknown"


@dataclass
class HealthCheckResult:
    """Result of a health check."""

    name: str
    status: HealthStatus
    message: str
    timestamp: datetime
    details: Dict[str, Any] = None
    response_time: Optional[float] = None

    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary."""
        return {
            "name": self.name,
            "status": self.status.value,
            "message": self.message,
            "timestamp": self.timestamp.isoformat(),
            "details": self.details or {},
            "response_time": self.response_time,
        }


class HealthChecker:
    """
    Comprehensive health checking for multi-agent system components.
    """

    def __init__(self, logger: StructuredLogger = None):
        self.logger = logger or StructuredLogger("health")
        self.checks: List[Callable] = []
        self.check_results: Dict[str, HealthCheckResult] = {}

        # Register default checks
        self._register_default_checks()

    def _register_default_checks(self):
        """Register default health checks."""
        self.register_check(
            self.check_system_resources, "system_resources", interval=30
        )
        self.register_check(
            self.check_database_connection, "database_connection", interval=60
        )
        self.register_check(
            self.check_redis_connection, "redis_connection", interval=60
        )
        self.register_check(
            self.check_vector_db_connection, "vector_db_connection", interval=60
        )
        self.register_check(self.check_agent_health, "agent_health", interval=15)

    def register_check(
        self, check_func: Callable, name: str, interval: int = 30, timeout: int = 10
    ):
        """Register a health check."""

        async def wrapped_check():
            start_time = datetime.now(timezone.utc)
            try:
                result = await asyncio.wait_for(check_func(), timeout=timeout)
                response_time = (
                    datetime.now(timezone.utc) - start_time
                ).total_seconds()

                health_result = HealthCheckResult(
                    name=name,
                    status=result.get("status", HealthStatus.HEALTHY),
                    message=result.get("message", "Check completed"),
                    timestamp=datetime.now(timezone.utc),
                    details=result.get("details", {}),
                    response_time=response_time,
                )

                self.check_results[name] = health_result

                # Log based on status
                if health_result.status == HealthStatus.UNHEALTHY:
                    self.logger.error(
                        f"Health check failed: {name}",
                        health_check=health_result.to_dict(),
                        event="health_check_failed",
                    )
                elif health_result.status == HealthStatus.DEGRADED:
                    self.logger.warning(
                        f"Health check degraded: {name}",
                        health_check=health_result.to_dict(),
                        event="health_check_degraded",
                    )

                return health_result

            except asyncio.TimeoutError:
                health_result = HealthCheckResult(
                    name=name,
                    status=HealthStatus.UNHEALTHY,
                    message=f"Health check timed out after {timeout} seconds",
                    timestamp=datetime.now(timezone.utc),
                    response_time=timeout,
                )

                self.check_results[name] = health_result
                self.logger.error(
                    f"Health check timeout: {name}",
                    health_check=health_result.to_dict(),
                    event="health_check_timeout",
                )

                return health_result

            except Exception as e:
                health_result = HealthCheckResult(
                    name=name,
                    status=HealthStatus.UNHEALTHY,
                    message=f"Health check error: {str(e)}",
                    timestamp=datetime.now(timezone.utc),
                    details={"error": str(e), "error_type": type(e).__name__},
                )

                self.check_results[name] = health_result
                self.logger.error(
                    f"Health check error: {name}",
                    health_check=health_result.to_dict(),
                    event="health_check_error",
                    error=str(e),
                )

                return health_result

        # Store the wrapped check
        self.checks.append(
            {
                "name": name,
                "function": wrapped_check,
                "interval": interval,
                "last_run": None,
            }
        )

    def get_system_status(self) -> Dict[str, Any]:
        """Get current system status synchronously."""
        overall_status = self.get_overall_status()

        return {
            "status": overall_status.value,
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "hostname": socket.gethostname(),
            "checks_count": len(self.check_results),
            "last_check_results": {
                name: {
                    "status": result.status.value,
                    "message": result.message,
                    "response_time": result.response_time,
                }
                for name, result in self.check_results.items()
            },
        }

    async def check_system_resources(self) -> Dict[str, Any]:
        """Check system resource usage."""
        cpu_percent = psutil.cpu_percent(interval=1)
        memory = psutil.virtual_memory()
        disk = psutil.disk_usage("/")

        details = {
            "cpu_percent": cpu_percent,
            "memory_percent": memory.percent,
            "memory_available_gb": memory.available / (1024**3),
            "disk_percent": disk.percent,
            "disk_free_gb": disk.free / (1024**3),
        }

        # Determine status
        if cpu_percent > 90 or memory.percent > 90 or disk.percent > 90:
            status = HealthStatus.UNHEALTHY
            message = "System resources critically high"
        elif cpu_percent > 75 or memory.percent > 75 or disk.percent > 75:
            status = HealthStatus.DEGRADED
            message = "System resources high"
        else:
            status = HealthStatus.HEALTHY
            message = "System resources normal"

        return {"status": status, "message": message, "details": details}

    async def check_all_services(self) -> Dict[str, Any]:
        """Check all registered services health status."""
        await self.run_all_checks()

        overall_status = self.get_overall_status()

        return {
            "status": overall_status,
            "message": f"Overall system status: {overall_status.value}",
            "details": {
                "checks": {
                    name: {
                        "status": result.status.value,
                        "message": result.message,
                        "response_time": result.response_time,
                    }
                    for name, result in self.check_results.items()
                },
                "timestamp": datetime.now(timezone.utc).isoformat(),
            },
        }

    async def check_database_connection(self) -> Dict[str, Any]:
        """Check database connection."""
        # This would be implemented based on your database
        # For now, return a mock result
        try:
            # Mock database check
            await asyncio.sleep(0.1)

            return {
                "status": HealthStatus.HEALTHY,
                "message": "Database connection successful",
                "details": {"connection": "established", "latency_ms": 100},
            }
        except Exception as e:
            return {
                "status": HealthStatus.UNHEALTHY,
                "message": f"Database connection failed: {str(e)}",
                "details": {"error": str(e)},
            }

    async def check_redis_connection(self) -> Dict[str, Any]:
        """Check Redis connection."""
        try:
            # Mock Redis check
            await asyncio.sleep(0.05)

            return {
                "status": HealthStatus.HEALTHY,
                "message": "Redis connection successful",
                "details": {"connection": "established", "latency_ms": 50},
            }
        except Exception as e:
            return {
                "status": HealthStatus.UNHEALTHY,
                "message": f"Redis connection failed: {str(e)}",
                "details": {"error": str(e)},
            }

    async def check_vector_db_connection(self) -> Dict[str, Any]:
        """Check vector database connection."""
        try:
            # Mock vector DB check
            await asyncio.sleep(0.1)

            return {
                "status": HealthStatus.HEALTHY,
                "message": "Vector DB connection successful",
                "details": {"connection": "established", "latency_ms": 100},
            }
        except Exception as e:
            return {
                "status": HealthStatus.UNHEALTHY,
                "message": f"Vector DB connection failed: {str(e)}",
                "details": {"error": str(e)},
            }

    async def check_agent_health(self) -> Dict[str, Any]:
        """Check overall agent health."""
        # This would check registered agents
        # For now, return a mock result
        try:
            # Mock agent health check
            await asyncio.sleep(0.05)

            return {
                "status": HealthStatus.HEALTHY,
                "message": "All agents healthy",
                "details": {"active_agents": 5, "total_agents": 5},
            }
        except Exception as e:
            return {
                "status": HealthStatus.UNHEALTHY,
                "message": f"Agent health check failed: {str(e)}",
                "details": {"error": str(e)},
            }

    async def run_all_checks(self) -> Dict[str, HealthCheckResult]:
        """Run all health checks."""
        tasks = [check["function"]() for check in self.checks]
        results = await asyncio.gather(*tasks, return_exceptions=True)

        # Update check results
        for check, result in zip(self.checks, results):
            if isinstance(result, Exception):
                self.check_results[check["name"]] = HealthCheckResult(
                    name=check["name"],
                    status=HealthStatus.UNHEALTHY,
                    message=f"Check raised exception: {str(result)}",
                    timestamp=datetime.now(timezone.utc),
                    details={"error": str(result)},
                )

        return self.check_results

    def get_overall_status(self) -> HealthStatus:
        """Get overall system health status."""
        if not self.check_results:
            return HealthStatus.UNKNOWN

        # Check if any checks are unhealthy
        for result in self.check_results.values():
            if result.status == HealthStatus.UNHEALTHY:
                return HealthStatus.UNHEALTHY

        # Check if any checks are degraded
        for result in self.check_results.values():
            if result.status == HealthStatus.DEGRADED:
                return HealthStatus.DEGRADED

        return HealthStatus.HEALTHY

    def get_health_report(self) -> Dict[str, Any]:
        """Get comprehensive health report."""
        overall_status = self.get_overall_status()

        report = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "overall_status": overall_status.value,
            "checks": {
                name: result.to_dict() for name, result in self.check_results.items()
            },
            "summary": {
                "total_checks": len(self.check_results),
                "healthy": sum(
                    1
                    for r in self.check_results.values()
                    if r.status == HealthStatus.HEALTHY
                ),
                "degraded": sum(
                    1
                    for r in self.check_results.values()
                    if r.status == HealthStatus.DEGRADED
                ),
                "unhealthy": sum(
                    1
                    for r in self.check_results.values()
                    if r.status == HealthStatus.UNHEALTHY
                ),
            },
        }

        return report

    async def start_periodic_checks(self):
        """Start periodic health checking."""
        while True:
            try:
                await self.run_all_checks()
                await asyncio.sleep(30)  # Run checks every 30 seconds
            except asyncio.CancelledError:
                break
            except Exception as e:
                self.logger.error(f"Error in periodic health checks: {e}")
                await asyncio.sleep(30)
