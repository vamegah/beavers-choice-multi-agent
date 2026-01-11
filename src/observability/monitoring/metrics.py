# src/observability/monitoring/metrics.py
import asyncio
import statistics
import time
from collections import defaultdict, deque
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from enum import Enum
from typing import Any, Callable, Dict, List, Optional

from src.observability.logging.structured_logger import StructuredLogger


class MetricType(str, Enum):
    """Types of metrics."""

    COUNTER = "counter"
    GAUGE = "gauge"
    HISTOGRAM = "histogram"
    SUMMARY = "summary"
    RATE = "rate"


@dataclass
class MetricDefinition:
    """Definition of a metric."""

    name: str
    type: MetricType
    description: str
    labels: List[str] = None
    buckets: List[float] = None  # For histogram
    quantiles: List[float] = None  # For summary


class AgentMetrics:
    """Metrics specific to agent performance."""

    def __init__(self, agent_id: str, agent_role: str):
        self.agent_id = agent_id
        self.agent_role = agent_role

        # Performance metrics
        self.message_count = 0
        self.total_processing_time = 0.0
        self.error_count = 0
        self.tool_usage_count = defaultdict(int)

        # Latency metrics
        self.processing_times = deque(maxlen=1000)
        self.response_times = deque(maxlen=1000)

        # Quality metrics
        self.success_count = 0
        self.failure_count = 0

    def record_message_processed(self, processing_time: float, success: bool = True):
        """Record message processing metrics."""
        self.message_count += 1
        self.total_processing_time += processing_time
        self.processing_times.append(processing_time)

        if success:
            self.success_count += 1
        else:
            self.failure_count += 1
            self.error_count += 1

    def record_tool_usage(self, tool_name: str, execution_time: float):
        """Record tool usage metrics."""
        self.tool_usage_count[tool_name] += 1
        self.response_times.append(execution_time)

    def get_metrics(self) -> Dict[str, Any]:
        """Get current metrics snapshot."""
        if self.message_count == 0:
            avg_processing_time = 0
            success_rate = 0
        else:
            avg_processing_time = self.total_processing_time / self.message_count
            success_rate = self.success_count / self.message_count

        # Calculate percentiles if we have at least 2 data points (required by quantiles())
        if len(self.processing_times) >= 2:
            p50 = statistics.quantiles(self.processing_times, n=100)[49]
            p95 = statistics.quantiles(self.processing_times, n=100)[94]
            p99 = statistics.quantiles(self.processing_times, n=100)[98]
        else:
            p50 = p95 = p99 = 0

        return {
            "agent_id": self.agent_id,
            "agent_role": self.agent_role,
            "message_count": self.message_count,
            "error_count": self.error_count,
            "success_rate": success_rate,
            "avg_processing_time_ms": avg_processing_time * 1000,
            "p50_processing_time_ms": p50 * 1000,
            "p95_processing_time_ms": p95 * 1000,
            "p99_processing_time_ms": p99 * 1000,
            "total_processing_time_ms": self.total_processing_time * 1000,
            "tool_usage": dict(self.tool_usage_count),
        }


class SystemMetrics:
    """System-wide metrics."""

    def __init__(self):
        self.start_time = datetime.now(timezone.utc)

        # System metrics
        self.active_agents = 0
        self.total_agents = 0
        self.active_workflows = 0
        self.completed_workflows = 0
        self.failed_workflows = 0

        # Throughput metrics
        self.messages_processed = 0
        self.messages_per_second = deque(maxlen=300)  # 5 minutes at 1s intervals

        # Error metrics
        self.system_errors = 0
        self.agent_errors = defaultdict(int)

        # Resource metrics (would be populated from system monitoring)
        self.cpu_usage = 0.0
        self.memory_usage = 0.0
        self.disk_usage = 0.0

    def record_agent_registered(self):
        """Record agent registration."""
        self.total_agents += 1
        self.active_agents += 1

    def record_agent_deregistered(self):
        """Record agent deregistration."""
        self.active_agents -= 1

    def record_workflow_started(self):
        """Record workflow start."""
        self.active_workflows += 1

    def record_workflow_completed(self, success: bool = True):
        """Record workflow completion."""
        self.active_workflows -= 1
        self.completed_workflows += 1

        if not success:
            self.failed_workflows += 1

    def record_message_processed(self):
        """Record message processing."""
        self.messages_processed += 1

    def record_system_error(self, error_type: str):
        """Record system error."""
        self.system_errors += 1
        self.agent_errors[error_type] += 1

    def update_resource_metrics(self, cpu: float, memory: float, disk: float):
        """Update resource usage metrics."""
        self.cpu_usage = cpu
        self.memory_usage = memory
        self.disk_usage = disk

    def update_throughput(self, messages_per_second: float):
        """Update throughput metric."""
        self.messages_per_second.append(messages_per_second)

    def get_metrics(self) -> Dict[str, Any]:
        """Get current system metrics."""
        uptime = (datetime.now(timezone.utc) - self.start_time).total_seconds()

        # Calculate average throughput
        if self.messages_per_second:
            avg_throughput = statistics.mean(self.messages_per_second)
            max_throughput = max(self.messages_per_second)
            min_throughput = min(self.messages_per_second)
        else:
            avg_throughput = max_throughput = min_throughput = 0

        # Calculate workflow success rate
        total_workflows = self.completed_workflows + self.failed_workflows
        if total_workflows > 0:
            workflow_success_rate = self.completed_workflows / total_workflows
        else:
            workflow_success_rate = 0

        return {
            "uptime_seconds": uptime,
            "active_agents": self.active_agents,
            "total_agents": self.total_agents,
            "active_workflows": self.active_workflows,
            "completed_workflows": self.completed_workflows,
            "failed_workflows": self.failed_workflows,
            "workflow_success_rate": workflow_success_rate,
            "total_messages_processed": self.messages_processed,
            "avg_throughput_mps": avg_throughput,
            "max_throughput_mps": max_throughput,
            "min_throughput_mps": min_throughput,
            "system_errors": self.system_errors,
            "agent_errors": dict(self.agent_errors),
            "cpu_usage_percent": self.cpu_usage,
            "memory_usage_percent": self.memory_usage,
            "disk_usage_percent": self.disk_usage,
        }


class MetricsCollector:
    """
    Central metrics collector for the multi-agent system.
    Supports Prometheus-style metrics.
    """

    def __init__(self, logger: StructuredLogger = None):
        self.logger = logger or StructuredLogger("metrics")
        self.system_metrics = SystemMetrics()
        self.agent_metrics: Dict[str, AgentMetrics] = {}
        self.custom_metrics: Dict[str, Any] = {}

        # Metric definitions
        self.metric_definitions: Dict[str, MetricDefinition] = {}

        # Export configuration
        self.export_interval = 60  # seconds
        self.export_task = None

        self._register_default_metrics()

    def collect_real_time_metrics(self) -> Dict[str, Any]:
        """
        Collect and return real-time metrics snapshot.

        Returns:
            Dict containing real-time metrics from all sources
        """
        return {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "system": self.collect_system_metrics(),
            "agents": self.get_all_agent_metrics(),
            "custom": self.get_custom_metrics()["structured"],
        }

    def collect_system_metrics(self) -> Dict[str, Any]:
        """
        Collect and return current system metrics.

        Returns:
            Dict containing system-wide metrics
        """
        return self.system_metrics.get_metrics()

    def _register_default_metrics(self):
        """Register default metrics."""
        self.register_metric(
            MetricDefinition(
                name="agent_messages_total",
                type=MetricType.COUNTER,
                description="Total messages processed by agent",
                labels=["agent_id", "agent_role", "status"],
            )
        )

        self.register_metric(
            MetricDefinition(
                name="agent_processing_time_seconds",
                type=MetricType.HISTOGRAM,
                description="Message processing time distribution",
                labels=["agent_id", "agent_role"],
                buckets=[0.1, 0.5, 1.0, 2.0, 5.0, 10.0],
            )
        )

        self.register_metric(
            MetricDefinition(
                name="system_uptime_seconds",
                type=MetricType.GAUGE,
                description="System uptime in seconds",
            )
        )

        self.register_metric(
            MetricDefinition(
                name="active_agents",
                type=MetricType.GAUGE,
                description="Number of active agents",
            )
        )

        self.register_metric(
            MetricDefinition(
                name="workflow_duration_seconds",
                type=MetricType.SUMMARY,
                description="Workflow execution time",
                labels=["workflow_type", "status"],
                quantiles=[0.5, 0.95, 0.99],
            )
        )

    def register_metric(self, definition: MetricDefinition):
        """Register a new metric definition."""
        self.metric_definitions[definition.name] = definition

        # Initialize storage for the metric
        if definition.type == MetricType.COUNTER:
            self.custom_metrics[definition.name] = defaultdict(int)
        elif definition.type == MetricType.GAUGE:
            self.custom_metrics[definition.name] = defaultdict(float)
        elif definition.type == MetricType.HISTOGRAM:
            self.custom_metrics[definition.name] = defaultdict(list)
        elif definition.type == MetricType.SUMMARY:
            self.custom_metrics[definition.name] = defaultdict(list)

    def register_agent(self, agent_id: str, agent_role: str):
        """Register an agent for metrics collection."""
        self.agent_metrics[agent_id] = AgentMetrics(agent_id, agent_role)
        self.system_metrics.record_agent_registered()

        self.logger.info(
            f"Registered agent {agent_id} for metrics collection",
            agent_id=agent_id,
            agent_role=agent_role,
        )

    def record_agent_message(
        self, agent_id: str, processing_time: float, success: bool = True
    ):
        """Record agent message processing."""
        if agent_id in self.agent_metrics:
            self.agent_metrics[agent_id].record_message_processed(
                processing_time, success
            )

        self.system_metrics.record_message_processed()

        # Update custom metrics
        status = "success" if success else "error"
        metric_key = f"{agent_id}:{status}"
        self.custom_metrics["agent_messages_total"][metric_key] += 1
        self.custom_metrics["agent_processing_time_seconds"][agent_id].append(
            processing_time
        )

    def record_agent_tool_usage(
        self, agent_id: str, tool_name: str, execution_time: float
    ):
        """Record agent tool usage."""
        if agent_id in self.agent_metrics:
            self.agent_metrics[agent_id].record_tool_usage(tool_name, execution_time)

    def record_workflow_start(self, workflow_id: str, workflow_type: str):
        """Record workflow start."""
        self.system_metrics.record_workflow_started()

        self.logger.info(
            f"Workflow {workflow_id} started",
            workflow_id=workflow_id,
            workflow_type=workflow_type,
        )

    def record_workflow_completion(
        self,
        workflow_id: str,
        workflow_type: str,
        duration: float,
        success: bool = True,
    ):
        """Record workflow completion."""
        self.system_metrics.record_workflow_completed(success)

        status = "success" if success else "failure"
        metric_key = f"{workflow_type}:{status}"
        self.custom_metrics["workflow_duration_seconds"][metric_key].append(duration)

        self.logger.info(
            f"Workflow {workflow_id} completed",
            workflow_id=workflow_id,
            workflow_type=workflow_type,
            duration_seconds=duration,
            status=status,
        )

    def record_custom_metric(
        self, metric_name: str, value: float, labels: Optional[Dict[str, str]] = None
    ):
        """Record a custom metric."""
        if metric_name not in self.metric_definitions:
            raise ValueError(f"Metric {metric_name} not registered")

        definition = self.metric_definitions[metric_name]

        if definition.type == MetricType.COUNTER:
            label_key = ":".join(labels.values()) if labels else "default"
            self.custom_metrics[metric_name][label_key] += value
        elif definition.type == MetricType.GAUGE:
            label_key = ":".join(labels.values()) if labels else "default"
            self.custom_metrics[metric_name][label_key] = value
        elif definition.type in [MetricType.HISTOGRAM, MetricType.SUMMARY]:
            label_key = ":".join(labels.values()) if labels else "default"
            self.custom_metrics[metric_name][label_key].append(value)

    def get_agent_metrics(self, agent_id: str) -> Optional[Dict[str, Any]]:
        """Get metrics for a specific agent."""
        if agent_id in self.agent_metrics:
            return self.agent_metrics[agent_id].get_metrics()
        return None

    def get_all_agent_metrics(self) -> Dict[str, Dict[str, Any]]:
        """Get metrics for all agents."""
        return {
            agent_id: metrics.get_metrics()
            for agent_id, metrics in self.agent_metrics.items()
        }

    def get_system_metrics(self) -> Dict[str, Any]:
        """Get system-wide metrics."""
        return self.system_metrics.get_metrics()

    def get_custom_metrics(self) -> Dict[str, Any]:
        """Get all custom metrics in Prometheus format."""
        prometheus_lines = []

        for metric_name, definition in self.metric_definitions.items():
            values = self.custom_metrics.get(metric_name, {})

            if definition.type == MetricType.COUNTER:
                for label_key, value in values.items():
                    labels_str = self._format_labels(definition.labels, label_key)
                    prometheus_lines.append(f"{metric_name}{{{labels_str}}} {value}")
            elif definition.type == MetricType.GAUGE:
                for label_key, value in values.items():
                    labels_str = self._format_labels(definition.labels, label_key)
                    prometheus_lines.append(f"{metric_name}{{{labels_str}}} {value}")
            elif definition.type == MetricType.HISTOGRAM:
                # Simplified histogram output
                for label_key, samples in values.items():
                    if samples:
                        labels_str = self._format_labels(definition.labels, label_key)
                        count = len(samples)
                        sum_val = sum(samples)

                        prometheus_lines.append(
                            f"{metric_name}_count{{{labels_str}}} {count}"
                        )
                        prometheus_lines.append(
                            f"{metric_name}_sum{{{labels_str}}} {sum_val}"
                        )

        return {
            "prometheus": "\n".join(prometheus_lines),
            "structured": self.custom_metrics,
        }

    def _format_labels(self, labels: List[str], label_key: str) -> str:
        """Format labels for Prometheus output."""
        if not labels:
            return ""

        label_values = label_key.split(":")
        if len(label_values) != len(labels):
            return ""

        label_pairs = [
            f'{label}="{value}"' for label, value in zip(labels, label_values)
        ]

        return ",".join(label_pairs)

    async def start_exporting(self):
        """Start periodic metric export."""
        self.export_task = asyncio.create_task(self._export_metrics_loop())

    async def stop_exporting(self):
        """Stop metric export."""
        if self.export_task:
            self.export_task.cancel()
            try:
                await self.export_task
            except asyncio.CancelledError:
                pass

    async def _export_metrics_loop(self):
        """Periodically export metrics."""
        while True:
            try:
                await asyncio.sleep(self.export_interval)
                await self._export_metrics()
            except asyncio.CancelledError:
                break
            except Exception as e:
                self.logger.error(f"Error exporting metrics: {e}")

    async def _export_metrics(self):
        """Export metrics to external systems."""
        # This would connect to Prometheus, Datadog, etc.
        # For now, just log aggregated metrics
        system_metrics = self.get_system_metrics()
        agent_count = len(self.agent_metrics)

        self.logger.info(
            "Metrics snapshot",
            system_metrics=system_metrics,
            active_agents=agent_count,
            event="metrics_export",
        )
