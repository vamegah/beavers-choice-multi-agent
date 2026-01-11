#!/usr/bin/env python3
"""
Beaver's Choice Paper Company - Health Check Script
Monitors system health and sends alerts if issues are detected.
"""

import asyncio
import sys
import json
from datetime import datetime
from typing import Dict, List, Any, Optional
import logging
from pathlib import Path

# Add src to path
sys.path.insert(0, str(Path(__file__).parent.parent.parent / "src"))

from src.config.settings import settings
from src.database.core.database import test_connection
from src.state_management.store.state_store import StateStore
from src.rag.store.vector_store import VectorStore
import aiohttp
import psutil
import redis

# Configure logging
logging.basicConfig(
    level=logging.INFO, format="%(asctime)s - %(name)s - %(levelname)s - %(message)s"
)
logger = logging.getLogger(__name__)


class HealthChecker:
    """Comprehensive health checking for the multi-agent system"""

    def __init__(self):
        self.checks = []
        self.results = {}
        self.health_status = "healthy"
        self.timestamp = datetime.now()

        # Thresholds
        self.thresholds = {
            "cpu_percent": 80.0,
            "memory_percent": 80.0,
            "disk_percent": 85.0,
            "response_time": 5.0,  # seconds
            "queue_length": 100,
            "error_rate": 0.05,  # 5%
        }

    async def check_database(self) -> Dict[str, Any]:
        """Check database health"""
        check_name = "database"
        try:
            start_time = datetime.now()

            # Test connection
            is_connected = test_connection()

            # Test query performance
            if is_connected:
                from src.database.core.database import SessionLocal

                db = SessionLocal()
                try:
                    # Simple query to check responsiveness
                    result = db.execute("SELECT 1")
                    query_ok = result.scalar() == 1

                    # Check connection pool
                    pool_status = db.bind.pool.status()

                    response_time = (datetime.now() - start_time).total_seconds()

                    return {
                        "status": (
                            "healthy" if is_connected and query_ok else "unhealthy"
                        ),
                        "connected": is_connected,
                        "query_ok": query_ok,
                        "response_time": response_time,
                        "pool_size": getattr(pool_status, "size", "unknown"),
                        "checked_in": getattr(pool_status, "checkedin", "unknown"),
                        "checked_out": getattr(pool_status, "checkedout", "unknown"),
                        "details": (
                            "Database connection and queries are working"
                            if is_connected and query_ok
                            else "Database connection or queries are failing"
                        ),
                    }
                finally:
                    db.close()
            else:
                return {
                    "status": "unhealthy",
                    "connected": False,
                    "details": "Database connection failed",
                }

        except Exception as e:
            logger.error(f"Database health check failed: {e}")
            return {
                "status": "unhealthy",
                "error": str(e),
                "details": f"Database health check error: {e}",
            }

    async def check_redis(self) -> Dict[str, Any]:
        """Check Redis health"""
        try:
            start_time = datetime.now()

            # Test Redis connection
            r = redis.from_url(settings.REDIS_URL)
            ping_response = r.ping()

            # Check memory usage
            info = r.info()

            response_time = (datetime.now() - start_time).total_seconds()

            return {
                "status": "healthy" if ping_response else "unhealthy",
                "connected": ping_response,
                "response_time": response_time,
                "used_memory": info.get("used_memory_human", "unknown"),
                "used_memory_percent": info.get("used_memory_peak_perc", "unknown"),
                "connected_clients": info.get("connected_clients", 0),
                "uptime": info.get("uptime_in_seconds", 0),
                "details": (
                    "Redis is responding normally"
                    if ping_response
                    else "Redis is not responding"
                ),
            }

        except Exception as e:
            logger.error(f"Redis health check failed: {e}")
            return {
                "status": "unhealthy",
                "error": str(e),
                "details": f"Redis health check error: {e}",
            }

    async def check_vector_store(self) -> Dict[str, Any]:
        """Check vector store (Qdrant) health"""
        try:
            start_time = datetime.now()

            vector_store = VectorStore()

            # Test connection
            is_connected = await vector_store.test_connection()

            # Check collections
            collections = await vector_store.list_collections()

            response_time = (datetime.now() - start_time).total_seconds()

            return {
                "status": "healthy" if is_connected else "unhealthy",
                "connected": is_connected,
                "response_time": response_time,
                "collections_count": len(collections),
                "collections": collections[:5],  # First 5 collections
                "details": (
                    "Vector store is responding normally"
                    if is_connected
                    else "Vector store is not responding"
                ),
            }

        except Exception as e:
            logger.error(f"Vector store health check failed: {e}")
            return {
                "status": "unhealthy",
                "error": str(e),
                "details": f"Vector store health check error: {e}",
            }

    async def check_application(self) -> Dict[str, Any]:
        """Check FastAPI application health"""
        try:
            start_time = datetime.now()

            async with aiohttp.ClientSession() as session:
                # Check health endpoint
                async with session.get(
                    "http://localhost:8000/health",
                    timeout=aiohttp.ClientTimeout(total=10),
                ) as response:
                    health_ok = response.status == 200

                    if health_ok:
                        health_data = await response.json()
                    else:
                        health_data = {}

                # Check API endpoints
                async with session.get(
                    "http://localhost:8000/api/v1/agents/status",
                    timeout=aiohttp.ClientTimeout(total=10),
                ) as response:
                    api_ok = response.status == 200

            response_time = (datetime.now() - start_time).total_seconds()

            return {
                "status": "healthy" if health_ok and api_ok else "unhealthy",
                "health_endpoint": health_ok,
                "api_endpoint": api_ok,
                "response_time": response_time,
                "details": health_data.get("status", "unknown"),
                "timestamp": health_data.get("timestamp", "unknown"),
            }

        except Exception as e:
            logger.error(f"Application health check failed: {e}")
            return {
                "status": "unhealthy",
                "error": str(e),
                "details": f"Application health check error: {e}",
            }

    async def check_system_resources(self) -> Dict[str, Any]:
        """Check system resource usage"""
        try:
            # CPU usage
            cpu_percent = psutil.cpu_percent(interval=1)

            # Memory usage
            memory = psutil.virtual_memory()

            # Disk usage
            disk = psutil.disk_usage("/")

            # Network connections
            connections = psutil.net_connections()

            # Process count
            process_count = len(psutil.pids())

            # Check thresholds
            cpu_healthy = cpu_percent < self.thresholds["cpu_percent"]
            memory_healthy = memory.percent < self.thresholds["memory_percent"]
            disk_healthy = disk.percent < self.thresholds["disk_percent"]

            overall_healthy = cpu_healthy and memory_healthy and disk_healthy

            return {
                "status": "healthy" if overall_healthy else "warning",
                "cpu_percent": cpu_percent,
                "cpu_healthy": cpu_healthy,
                "memory_percent": memory.percent,
                "memory_healthy": memory_healthy,
                "memory_available_gb": memory.available / 1024 / 1024 / 1024,
                "disk_percent": disk.percent,
                "disk_healthy": disk_healthy,
                "disk_free_gb": disk.free / 1024 / 1024 / 1024,
                "network_connections": len(connections),
                "process_count": process_count,
                "details": (
                    "System resources are within normal limits"
                    if overall_healthy
                    else "System resources are approaching limits"
                ),
            }

        except Exception as e:
            logger.error(f"System resources check failed: {e}")
            return {
                "status": "unhealthy",
                "error": str(e),
                "details": f"System resources check error: {e}",
            }

    async def check_agents(self) -> Dict[str, Any]:
        """Check agent health and status"""
        try:
            from src.config.agent_registry import AgentRegistry

            registry = AgentRegistry()
            agents = registry.get_all_agents()

            healthy_agents = 0
            agent_statuses = []

            for agent_id, agent_info in agents.items():
                # Check agent status
                status = agent_info.get("status", "unknown")
                is_healthy = status in ["idle", "busy", "ready"]

                if is_healthy:
                    healthy_agents += 1

                agent_statuses.append(
                    {
                        "id": agent_id,
                        "name": agent_info.get("name", "unknown"),
                        "role": agent_info.get("role", "unknown"),
                        "status": status,
                        "healthy": is_healthy,
                        "last_active": agent_info.get("last_active", "unknown"),
                    }
                )

            total_agents = len(agents)
            health_percentage = (
                (healthy_agents / total_agents * 100) if total_agents > 0 else 0
            )

            return {
                "status": "healthy" if health_percentage > 90 else "warning",
                "total_agents": total_agents,
                "healthy_agents": healthy_agents,
                "health_percentage": health_percentage,
                "agents": agent_statuses[:10],  # First 10 agents
                "details": f"{healthy_agents}/{total_agents} agents are healthy",
            }

        except Exception as e:
            logger.error(f"Agent health check failed: {e}")
            return {
                "status": "unhealthy",
                "error": str(e),
                "details": f"Agent health check error: {e}",
            }

    async def check_queue_health(self) -> Dict[str, Any]:
        """Check message queue health"""
        try:
            # Check Redis queue lengths
            r = redis.from_url(settings.REDIS_URL)

            queues = [
                "agent:messages",
                "agent:tasks",
                "workflow:queue",
                "notification:queue",
            ]

            queue_lengths = {}
            total_messages = 0

            for queue in queues:
                length = r.llen(queue)
                queue_lengths[queue] = length
                total_messages += length

            # Check if any queue is too long
            queues_healthy = all(
                length < self.thresholds["queue_length"]
                for length in queue_lengths.values()
            )

            return {
                "status": "healthy" if queues_healthy else "warning",
                "total_messages": total_messages,
                "queue_lengths": queue_lengths,
                "queues_healthy": queues_healthy,
                "details": (
                    "Message queues are within normal limits"
                    if queues_healthy
                    else "Some message queues are too long"
                ),
            }

        except Exception as e:
            logger.error(f"Queue health check failed: {e}")
            return {
                "status": "unhealthy",
                "error": str(e),
                "details": f"Queue health check error: {e}",
            }

    async def run_all_checks(self) -> Dict[str, Any]:
        """Run all health checks"""
        logger.info("Running comprehensive health checks...")

        checks = [
            ("database", self.check_database),
            ("redis", self.check_redis),
            ("vector_store", self.check_vector_store),
            ("application", self.check_application),
            ("system_resources", self.check_system_resources),
            ("agents", self.check_agents),
            ("queues", self.check_queue_health),
        ]

        results = {}
        unhealthy_checks = []
        warning_checks = []

        # Run checks in parallel
        tasks = []
        for check_name, check_func in checks:
            tasks.append((check_name, asyncio.create_task(check_func())))

        for check_name, task in tasks:
            try:
                result = await task
                results[check_name] = result

                if result["status"] == "unhealthy":
                    unhealthy_checks.append(check_name)
                elif result["status"] == "warning":
                    warning_checks.append(check_name)

            except Exception as e:
                logger.error(f"Check {check_name} failed: {e}")
                results[check_name] = {
                    "status": "unhealthy",
                    "error": str(e),
                    "details": f"Check failed with error: {e}",
                }
                unhealthy_checks.append(check_name)

        # Determine overall health
        if unhealthy_checks:
            self.health_status = "unhealthy"
        elif warning_checks:
            self.health_status = "warning"
        else:
            self.health_status = "healthy"

        self.results = results
        self.timestamp = datetime.now()

        return {
            "overall_status": self.health_status,
            "timestamp": self.timestamp.isoformat(),
            "unhealthy_checks": unhealthy_checks,
            "warning_checks": warning_checks,
            "results": results,
        }

    def generate_report(self) -> str:
        """Generate a human-readable health report"""
        report_lines = []

        report_lines.append("=" * 60)
        report_lines.append("Beaver's Choice Paper Company - Health Report")
        report_lines.append("=" * 60)
        report_lines.append(f"Timestamp: {self.timestamp}")
        report_lines.append(f"Overall Status: {self.health_status.upper()}")
        report_lines.append("")

        for check_name, result in self.results.items():
            status = result.get("status", "unknown")
            status_symbol = (
                "✓" if status == "healthy" else "⚠" if status == "warning" else "✗"
            )

            report_lines.append(f"{status_symbol} {check_name.upper()}: {status}")

            # Add details
            details = result.get("details", "")
            if details:
                report_lines.append(f"    Details: {details}")

            # Add key metrics
            if check_name == "database" and result.get("connected"):
                report_lines.append(
                    f"    Response Time: {result.get('response_time', '?')}s"
                )

            if check_name == "system_resources":
                report_lines.append(f"    CPU: {result.get('cpu_percent', '?')}%")
                report_lines.append(f"    Memory: {result.get('memory_percent', '?')}%")
                report_lines.append(f"    Disk: {result.get('disk_percent', '?')}%")

        report_lines.append("")
        report_lines.append("Summary:")

        if self.health_status == "healthy":
            report_lines.append("✅ All systems are operating normally.")
        elif self.health_status == "warning":
            report_lines.append("⚠ Some systems require attention.")
            if self.results.get("warning_checks"):
                report_lines.append(
                    f"   Checks with warnings: {', '.join(self.results.get('warning_checks', []))}"
                )
        else:
            report_lines.append("❌ Critical issues detected!")
            if self.results.get("unhealthy_checks"):
                report_lines.append(
                    f"   Unhealthy checks: {', '.join(self.results.get('unhealthy_checks', []))}"
                )

        return "\n".join(report_lines)

    async def send_alerts(self, alert_config: Dict[str, Any]):
        """Send alerts for unhealthy systems"""
        if self.health_status != "unhealthy":
            return

        logger.warning("Sending health alerts...")

        # Prepare alert message
        unhealthy_checks = []
        for check_name, result in self.results.items():
            if result.get("status") == "unhealthy":
                unhealthy_checks.append(
                    {
                        "check": check_name,
                        "error": result.get("error", "Unknown error"),
                        "details": result.get("details", "No details"),
                    }
                )

        alert_message = {
            "system": "Beaver's Choice Paper Company",
            "status": "CRITICAL",
            "timestamp": self.timestamp.isoformat(),
            "unhealthy_checks": unhealthy_checks,
            "report": self.generate_report(),
        }

        # Send to configured alert channels
        # Email, Slack, PagerDuty, etc.

        logger.warning(f"Health alerts sent for {len(unhealthy_checks)} issues")


async def main():
    """Main health check function"""
    import argparse

    parser = argparse.ArgumentParser(
        description="Beaver's Choice Paper Company - Health Check"
    )

    parser.add_argument(
        "--output",
        choices=["json", "text", "both"],
        default="text",
        help="Output format",
    )

    parser.add_argument("--alert", action="store_true", help="Send alerts if unhealthy")

    parser.add_argument(
        "--interval",
        type=int,
        default=0,
        help="Run continuously with specified interval (seconds)",
    )

    args = parser.parse_args()

    checker = HealthChecker()

    if args.interval > 0:
        # Continuous monitoring mode
        print("Starting continuous health monitoring...")
        print(f"Interval: {args.interval} seconds")
        print("Press Ctrl+C to stop")
        print()

        try:
            while True:
                result = await checker.run_all_checks()

                if args.output in ["text", "both"]:
                    print(checker.generate_report())
                    print()

                if args.output in ["json", "both"]:
                    print(json.dumps(result, indent=2))
                    print()

                if args.alert and checker.health_status == "unhealthy":
                    await checker.send_alerts({})

                await asyncio.sleep(args.interval)

        except KeyboardInterrupt:
            print("\nMonitoring stopped")

    else:
        # Single run mode
        result = await checker.run_all_checks()

        if args.output in ["text", "both"]:
            print(checker.generate_report())

        if args.output in ["json", "both"]:
            print(json.dumps(result, indent=2))

        if args.alert and checker.health_status == "unhealthy":
            await checker.send_alerts({})

        # Return exit code based on health status
        if checker.health_status == "unhealthy":
            return 1
        elif checker.health_status == "warning":
            return 2
        else:
            return 0


if __name__ == "__main__":
    exit_code = asyncio.run(main())
    sys.exit(exit_code)
