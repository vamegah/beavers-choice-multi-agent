# src/observability/monitoring/performance_monitor.py
import asyncio
import statistics
import time
from collections import defaultdict, deque
from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional

from src.observability.logging.structured_logger import StructuredLogger


class PerformanceMonitor:
    """
    Performance monitoring and bottleneck detection for multi-agent system.
    """

    def __init__(self, logger: StructuredLogger = None):
        self.logger = logger or StructuredLogger("performance")

        # Performance metrics storage
        self.agent_performance = defaultdict(lambda: deque(maxlen=1000))
        self.workflow_performance = defaultdict(lambda: deque(maxlen=100))
        self.system_performance = deque(maxlen=3600)  # 1 hour of data

        # Bottleneck detection
        self.bottleneck_thresholds = {
            "agent_processing_time": 5.0,  # seconds
            "workflow_duration": 30.0,  # seconds
            "message_queue_size": 100,
            "memory_usage": 85.0,  # percent
            "cpu_usage": 80.0,  # percent
        }

        # Alert history
        self.alerts = deque(maxlen=100)

        # Performance baselines
        self.baselines = {}

    def record_agent_performance(
        self,
        agent_id: str,
        agent_role: str,
        processing_time: float,
        success: bool = True,
    ):
        """Record agent performance metrics."""
        timestamp = datetime.utcnow()

        metric = {
            "timestamp": timestamp,
            "agent_id": agent_id,
            "agent_role": agent_role,
            "processing_time": processing_time,
            "success": success,
        }

        self.agent_performance[agent_id].append(metric)

        # Check for bottlenecks
        if processing_time > self.bottleneck_thresholds["agent_processing_time"]:
            self._alert_bottleneck(
                type="agent_processing_slow",
                severity="warning",
                details={
                    "agent_id": agent_id,
                    "agent_role": agent_role,
                    "processing_time": processing_time,
                    "threshold": self.bottleneck_thresholds["agent_processing_time"],
                },
            )

    def record_workflow_performance(
        self,
        workflow_id: str,
        workflow_type: str,
        duration: float,
        steps: int,
        success: bool = True,
    ):
        """Record workflow performance metrics."""
        timestamp = datetime.utcnow()

        metric = {
            "timestamp": timestamp,
            "workflow_id": workflow_id,
            "workflow_type": workflow_type,
            "duration": duration,
            "steps": steps,
            "success": success,
        }

        self.workflow_performance[workflow_type].append(metric)

        # Check for bottlenecks
        if duration > self.bottleneck_thresholds["workflow_duration"]:
            self._alert_bottleneck(
                type="workflow_duration_long",
                severity="warning",
                details={
                    "workflow_id": workflow_id,
                    "workflow_type": workflow_type,
                    "duration": duration,
                    "threshold": self.bottleneck_thresholds["workflow_duration"],
                },
            )

    def record_system_performance(
        self,
        cpu_usage: float,
        memory_usage: float,
        active_agents: int,
        queue_size: int,
        throughput: float,
    ):
        """Record system-level performance metrics."""
        timestamp = datetime.utcnow()

        metric = {
            "timestamp": timestamp,
            "cpu_usage": cpu_usage,
            "memory_usage": memory_usage,
            "active_agents": active_agents,
            "queue_size": queue_size,
            "throughput": throughput,
        }

        self.system_performance.append(metric)

        # Check for bottlenecks
        if cpu_usage > self.bottleneck_thresholds["cpu_usage"]:
            self._alert_bottleneck(
                type="high_cpu_usage",
                severity="critical" if cpu_usage > 90 else "warning",
                details={
                    "cpu_usage": cpu_usage,
                    "threshold": self.bottleneck_thresholds["cpu_usage"],
                },
            )

        if memory_usage > self.bottleneck_thresholds["memory_usage"]:
            self._alert_bottleneck(
                type="high_memory_usage",
                severity="critical" if memory_usage > 90 else "warning",
                details={
                    "memory_usage": memory_usage,
                    "threshold": self.bottleneck_thresholds["memory_usage"],
                },
            )

        if queue_size > self.bottleneck_thresholds["message_queue_size"]:
            self._alert_bottleneck(
                type="large_message_queue",
                severity="warning",
                details={
                    "queue_size": queue_size,
                    "threshold": self.bottleneck_thresholds["message_queue_size"],
                },
            )

    def _alert_bottleneck(self, type: str, severity: str, details: Dict[str, Any]):
        """Create bottleneck alert."""
        alert = {
            "timestamp": datetime.utcnow().isoformat(),
            "type": type,
            "severity": severity,
            "details": details,
        }

        self.alerts.append(alert)

        # Log the alert
        if severity == "critical":
            self.logger.error(
                f"Performance bottleneck detected: {type}",
                performance_alert=alert,
                event="performance_bottleneck",
            )
        else:
            self.logger.warning(
                f"Performance warning: {type}",
                performance_alert=alert,
                event="performance_warning",
            )

    def calculate_baselines(self, days: int = 7):
        """Calculate performance baselines from historical data."""
        # This would calculate baselines from historical data
        # For now, set some default baselines
        self.baselines = {
            "agent_processing_time": {"p50": 1.0, "p95": 3.0, "p99": 5.0},
            "workflow_duration": {"p50": 10.0, "p95": 25.0, "p99": 40.0},
            "system_throughput": {"min": 10, "avg": 50, "max": 100},
        }

    def detect_anomalies(self) -> List[Dict[str, Any]]:
        """Detect performance anomalies based on baselines."""
        anomalies = []

        # Check agent performance against baselines
        for agent_id, metrics in self.agent_performance.items():
            if not metrics:
                continue

            recent_times = [m["processing_time"] for m in list(metrics)[-10:]]
            if recent_times:
                avg_time = statistics.mean(recent_times)

                if (
                    avg_time
                    > self.baselines.get("agent_processing_time", {}).get("p99", 5.0)
                    * 1.5
                ):
                    anomalies.append(
                        {
                            "type": "agent_performance_anomaly",
                            "agent_id": agent_id,
                            "metric": "processing_time",
                            "current_value": avg_time,
                            "baseline": self.baselines["agent_processing_time"]["p99"],
                            "deviation": (
                                avg_time
                                / self.baselines["agent_processing_time"]["p99"]
                                - 1
                            )
                            * 100,
                        }
                    )

        # Check workflow performance
        for workflow_type, metrics in self.workflow_performance.items():
            if not metrics:
                continue

            recent_durations = [m["duration"] for m in list(metrics)[-5:]]
            if recent_durations:
                avg_duration = statistics.mean(recent_durations)

                if (
                    avg_duration
                    > self.baselines.get("workflow_duration", {}).get("p99", 40.0) * 1.5
                ):
                    anomalies.append(
                        {
                            "type": "workflow_performance_anomaly",
                            "workflow_type": workflow_type,
                            "metric": "duration",
                            "current_value": avg_duration,
                            "baseline": self.baselines["workflow_duration"]["p99"],
                            "deviation": (
                                avg_duration
                                / self.baselines["workflow_duration"]["p99"]
                                - 1
                            )
                            * 100,
                        }
                    )

        return anomalies

    def get_performance_report(self) -> Dict[str, Any]:
        """Generate comprehensive performance report."""
        # Calculate agent statistics
        agent_stats = {}
        for agent_id, metrics in self.agent_performance.items():
            if metrics:
                times = [m["processing_time"] for m in metrics]
                success_rate = sum(1 for m in metrics if m["success"]) / len(metrics)

                agent_stats[agent_id] = {
                    "total_messages": len(metrics),
                    "avg_processing_time": statistics.mean(times) if times else 0,
                    "p95_processing_time": (
                        statistics.quantiles(times, n=100)[94] if len(times) >= 5 else 0
                    ),
                    "success_rate": success_rate,
                }

        # Calculate workflow statistics
        workflow_stats = {}
        for workflow_type, metrics in self.workflow_performance.items():
            if metrics:
                durations = [m["duration"] for m in metrics]
                success_rate = sum(1 for m in metrics if m["success"]) / len(metrics)

                workflow_stats[workflow_type] = {
                    "total_executions": len(metrics),
                    "avg_duration": statistics.mean(durations) if durations else 0,
                    "p95_duration": (
                        statistics.quantiles(durations, n=100)[94]
                        if len(durations) >= 5
                        else 0
                    ),
                    "success_rate": success_rate,
                }

        # Calculate system statistics
        system_stats = {}
        if self.system_performance:
            cpu_values = [m["cpu_usage"] for m in self.system_performance]
            memory_values = [m["memory_usage"] for m in self.system_performance]
            throughput_values = [m["throughput"] for m in self.system_performance]

            system_stats = {
                "avg_cpu_usage": statistics.mean(cpu_values) if cpu_values else 0,
                "avg_memory_usage": (
                    statistics.mean(memory_values) if memory_values else 0
                ),
                "avg_throughput": (
                    statistics.mean(throughput_values) if throughput_values else 0
                ),
                "max_throughput": max(throughput_values) if throughput_values else 0,
            }

        # Get recent anomalies
        anomalies = self.detect_anomalies()

        # Get recent alerts
        recent_alerts = list(self.alerts)[-10:]

        return {
            "timestamp": datetime.utcnow().isoformat(),
            "agent_performance": agent_stats,
            "workflow_performance": workflow_stats,
            "system_performance": system_stats,
            "anomalies": anomalies,
            "recent_alerts": recent_alerts,
            "bottleneck_thresholds": self.bottleneck_thresholds,
            "baselines": self.baselines,
        }

    async def start_monitoring(self):
        """Start continuous performance monitoring."""
        while True:
            try:
                # Generate and log performance report periodically
                report = self.get_performance_report()

                # Log summary
                self.logger.info(
                    "Performance monitoring snapshot",
                    performance_report=report,
                    event="performance_snapshot",
                )

                # Check for critical issues
                critical_alerts = [
                    a for a in report["recent_alerts"] if a["severity"] == "critical"
                ]
                if critical_alerts:
                    self.logger.error(
                        f"Critical performance issues detected: {len(critical_alerts)}",
                        critical_alerts=critical_alerts,
                        event="critical_performance_issue",
                    )

                await asyncio.sleep(60)  # Generate report every minute

            except asyncio.CancelledError:
                break
            except Exception as e:
                self.logger.error(f"Error in performance monitoring: {e}")
                await asyncio.sleep(60)
