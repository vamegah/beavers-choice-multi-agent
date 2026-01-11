import asyncio
import time
from datetime import datetime, timedelta, timezone
from unittest.mock import Mock, patch
import pytest

# src/observability/monitoring/test_metrics.py


from src.observability.monitoring.metrics import (
    AgentMetrics,
    MetricDefinition,
    MetricsCollector,
    MetricType,
    SystemMetrics,
)


class TestAgentMetrics:
    """Test cases for AgentMetrics class."""

    def test_agent_metrics_initialization(self):
        """Test that AgentMetrics initializes correctly."""
        metrics = AgentMetrics(agent_id="test_agent", agent_role="sales")

        assert metrics.agent_id == "test_agent"
        assert metrics.agent_role == "sales"
        assert metrics.message_count == 0
        assert metrics.total_processing_time == 0.0
        assert metrics.error_count == 0
        assert metrics.success_count == 0
        assert metrics.failure_count == 0

    def test_record_message_processed_success(self):
        """Test recording successful message processing."""
        metrics = AgentMetrics(agent_id="test_agent", agent_role="sales")

        metrics.record_message_processed(processing_time=0.5, success=True)

        assert metrics.message_count == 1
        assert metrics.success_count == 1
        assert metrics.failure_count == 0
        assert metrics.error_count == 0
        assert metrics.total_processing_time == 0.5
        assert len(metrics.processing_times) == 1

    def test_record_message_processed_failure(self):
        """Test recording failed message processing."""
        metrics = AgentMetrics(agent_id="test_agent", agent_role="sales")

        metrics.record_message_processed(processing_time=0.3, success=False)

        assert metrics.message_count == 1
        assert metrics.success_count == 0
        assert metrics.failure_count == 1
        assert metrics.error_count == 1
        assert metrics.total_processing_time == 0.3

    def test_record_multiple_messages(self):
        """Test recording multiple message processings."""
        metrics = AgentMetrics(agent_id="test_agent", agent_role="sales")

        metrics.record_message_processed(0.5, success=True)
        metrics.record_message_processed(0.7, success=True)
        metrics.record_message_processed(0.3, success=False)

        assert metrics.message_count == 3
        assert metrics.success_count == 2
        assert metrics.failure_count == 1
        assert metrics.total_processing_time == 1.5

    def test_record_tool_usage(self):
        """Test recording tool usage."""
        metrics = AgentMetrics(agent_id="test_agent", agent_role="sales")

        metrics.record_tool_usage(tool_name="calculator", execution_time=0.2)
        metrics.record_tool_usage(tool_name="calculator", execution_time=0.3)
        metrics.record_tool_usage(tool_name="database", execution_time=0.5)

        assert metrics.tool_usage_count["calculator"] == 2
        assert metrics.tool_usage_count["database"] == 1
        assert len(metrics.response_times) == 3

    def test_get_metrics_with_no_data(self):
        """Test getting metrics when no data has been recorded."""
        metrics = AgentMetrics(agent_id="test_agent", agent_role="sales")

        result = metrics.get_metrics()

        assert result["agent_id"] == "test_agent"
        assert result["agent_role"] == "sales"
        assert result["message_count"] == 0
        assert result["error_count"] == 0
        assert result["success_rate"] == 0
        assert result["avg_processing_time_ms"] == 0

    def test_get_metrics_with_data(self):
        """Test getting metrics with recorded data."""
        metrics = AgentMetrics(agent_id="test_agent", agent_role="sales")

        # Record some messages
        for _ in range(10):
            metrics.record_message_processed(0.5, success=True)

        result = metrics.get_metrics()

        assert result["message_count"] == 10
        assert result["success_rate"] == 1.0
        assert result["avg_processing_time_ms"] == 500.0
        assert result["total_processing_time_ms"] == 5000.0

    def test_get_metrics_calculates_percentiles(self):
        """Test that percentiles are calculated correctly."""
        metrics = AgentMetrics(agent_id="test_agent", agent_role="sales")

        # Record enough data for meaningful percentiles
        for i in range(100):
            metrics.record_message_processed(i * 0.01, success=True)

        result = metrics.get_metrics()

        # Verify percentiles are calculated
        assert "p50_processing_time_ms" in result
        assert "p95_processing_time_ms" in result
        assert "p99_processing_time_ms" in result
        assert result["p50_processing_time_ms"] > 0
        assert result["p95_processing_time_ms"] > result["p50_processing_time_ms"]


class TestSystemMetrics:
    """Test cases for SystemMetrics class."""

    def test_system_metrics_initialization(self):
        """Test that SystemMetrics initializes correctly."""
        metrics = SystemMetrics()

        assert metrics.active_agents == 0
        assert metrics.total_agents == 0
        assert metrics.active_workflows == 0
        assert metrics.completed_workflows == 0
        assert metrics.failed_workflows == 0
        assert metrics.messages_processed == 0
        assert isinstance(metrics.start_time, datetime)

    def test_record_agent_registered(self):
        """Test recording agent registration."""
        metrics = SystemMetrics()

        metrics.record_agent_registered()

        assert metrics.total_agents == 1
        assert metrics.active_agents == 1

        metrics.record_agent_registered()

        assert metrics.total_agents == 2
        assert metrics.active_agents == 2

    def test_record_agent_deregistered(self):
        """Test recording agent deregistration."""
        metrics = SystemMetrics()

        metrics.record_agent_registered()
        metrics.record_agent_registered()
        metrics.record_agent_deregistered()

        assert metrics.total_agents == 2
        assert metrics.active_agents == 1

    def test_record_workflow_lifecycle(self):
        """Test recording complete workflow lifecycle."""
        metrics = SystemMetrics()

        # Start workflow
        metrics.record_workflow_started()
        assert metrics.active_workflows == 1

        # Complete successfully
        metrics.record_workflow_completed(success=True)
        assert metrics.active_workflows == 0
        assert metrics.completed_workflows == 1
        assert metrics.failed_workflows == 0

        # Start and fail another workflow
        metrics.record_workflow_started()
        metrics.record_workflow_completed(success=False)
        assert metrics.completed_workflows == 2
        assert metrics.failed_workflows == 1

    def test_record_message_processed(self):
        """Test recording message processing."""
        metrics = SystemMetrics()

        metrics.record_message_processed()
        assert metrics.messages_processed == 1

        metrics.record_message_processed()
        assert metrics.messages_processed == 2

    def test_record_system_error(self):
        """Test recording system errors."""
        metrics = SystemMetrics()

        metrics.record_system_error("timeout")
        metrics.record_system_error("timeout")
        metrics.record_system_error("connection")

        assert metrics.system_errors == 3
        assert metrics.agent_errors["timeout"] == 2
        assert metrics.agent_errors["connection"] == 1

    def test_update_resource_metrics(self):
        """Test updating resource usage metrics."""
        metrics = SystemMetrics()

        metrics.update_resource_metrics(cpu=45.5, memory=62.3, disk=78.9)

        assert metrics.cpu_usage == 45.5
        assert metrics.memory_usage == 62.3
        assert metrics.disk_usage == 78.9

    def test_update_throughput(self):
        """Test updating throughput metrics."""
        metrics = SystemMetrics()

        metrics.update_throughput(100.0)
        metrics.update_throughput(150.0)

        assert len(metrics.messages_per_second) == 2

    def test_get_metrics(self):
        """Test getting system metrics snapshot."""
        metrics = SystemMetrics()

        # Record some activity
        metrics.record_agent_registered()
        metrics.record_workflow_started()
        metrics.record_message_processed()
        metrics.update_resource_metrics(cpu=50.0, memory=60.0, disk=70.0)

        result = metrics.get_metrics()

        assert "uptime_seconds" in result
        assert result["active_agents"] == 1
        assert result["total_agents"] == 1
        assert result["active_workflows"] == 1
        assert result["total_messages_processed"] == 1
        assert result["cpu_usage_percent"] == 50.0


class TestMetricsCollector:
    """Test cases for MetricsCollector class."""

    def test_metrics_collector_initialization(self):
        """Test that MetricsCollector initializes correctly."""
        collector = MetricsCollector()

        assert collector.system_metrics is not None
        assert len(collector.agent_metrics) == 0
        assert len(collector.metric_definitions) > 0  # Default metrics registered

    def test_register_agent(self):
        """Test registering an agent for metrics collection."""
        collector = MetricsCollector()

        collector.register_agent(agent_id="test_agent", agent_role="sales")

        assert "test_agent" in collector.agent_metrics
        assert collector.agent_metrics["test_agent"].agent_id == "test_agent"
        assert collector.agent_metrics["test_agent"].agent_role == "sales"
        assert collector.system_metrics.total_agents == 1

    def test_record_agent_message(self):
        """Test recording agent message processing."""
        collector = MetricsCollector()
        collector.register_agent(agent_id="test_agent", agent_role="sales")

        collector.record_agent_message(
            agent_id="test_agent", processing_time=0.5, success=True
        )

        agent_metrics = collector.get_agent_metrics("test_agent")
        assert agent_metrics["message_count"] == 1
        assert agent_metrics["success_rate"] == 1.0

    def test_record_agent_tool_usage(self):
        """Test recording agent tool usage."""
        collector = MetricsCollector()
        collector.register_agent(agent_id="test_agent", agent_role="sales")

        collector.record_agent_tool_usage(
            agent_id="test_agent", tool_name="calculator", execution_time=0.2
        )

        agent_metrics = collector.get_agent_metrics("test_agent")
        assert "calculator" in agent_metrics["tool_usage"]
        assert agent_metrics["tool_usage"]["calculator"] == 1

    def test_record_workflow_lifecycle(self):
        """Test recording workflow lifecycle."""
        collector = MetricsCollector()

        collector.record_workflow_start(
            workflow_id="wf_123", workflow_type="sales_pipeline"
        )
        collector.record_workflow_completion(
            workflow_id="wf_123",
            workflow_type="sales_pipeline",
            duration=2.5,
            success=True,
        )

        system_metrics = collector.get_system_metrics()
        assert system_metrics["completed_workflows"] == 1
        assert system_metrics["active_workflows"] == 0

    def test_register_custom_metric(self):
        """Test registering custom metrics."""
        collector = MetricsCollector()

        definition = MetricDefinition(
            name="custom_counter",
            type=MetricType.COUNTER,
            description="Test counter",
            labels=["label1", "label2"],
        )

        collector.register_metric(definition)

        assert "custom_counter" in collector.metric_definitions

    def test_record_custom_metric_counter(self):
        """Test recording custom counter metric."""
        collector = MetricsCollector()

        definition = MetricDefinition(
            name="test_counter",
            type=MetricType.COUNTER,
            description="Test counter",
            labels=["status"],
        )

        collector.register_metric(definition)
        collector.record_custom_metric(
            "test_counter", value=5.0, labels={"status": "success"}
        )

        assert "test_counter" in collector.custom_metrics

    def test_record_custom_metric_gauge(self):
        """Test recording custom gauge metric."""
        collector = MetricsCollector()

        definition = MetricDefinition(
            name="test_gauge", type=MetricType.GAUGE, description="Test gauge"
        )

        collector.register_metric(definition)
        collector.record_custom_metric("test_gauge", value=42.0)

        assert collector.custom_metrics["test_gauge"]["default"] == 42.0

    def test_get_agent_metrics(self):
        """Test getting metrics for specific agent."""
        collector = MetricsCollector()
        collector.register_agent(agent_id="test_agent", agent_role="sales")

        metrics = collector.get_agent_metrics("test_agent")

        assert metrics is not None
        assert metrics["agent_id"] == "test_agent"

    def test_get_agent_metrics_not_found(self):
        """Test getting metrics for non-existent agent."""
        collector = MetricsCollector()

        metrics = collector.get_agent_metrics("nonexistent_agent")

        assert metrics is None

    def test_get_all_agent_metrics(self):
        """Test getting metrics for all agents."""
        collector = MetricsCollector()
        collector.register_agent(agent_id="agent1", agent_role="sales")
        collector.register_agent(agent_id="agent2", agent_role="support")

        all_metrics = collector.get_all_agent_metrics()

        assert len(all_metrics) == 2
        assert "agent1" in all_metrics
        assert "agent2" in all_metrics

    def test_get_system_metrics(self):
        """Test getting system-wide metrics."""
        collector = MetricsCollector()

        metrics = collector.get_system_metrics()

        assert "uptime_seconds" in metrics
        assert "active_agents" in metrics
        assert "total_messages_processed" in metrics

    def test_collect_real_time_metrics(self):
        """Test collecting real-time metrics snapshot."""
        collector = MetricsCollector()
        collector.register_agent(agent_id="test_agent", agent_role="sales")

        snapshot = collector.collect_real_time_metrics()

        assert "timestamp" in snapshot
        assert "system" in snapshot
        assert "agents" in snapshot
        assert "custom" in snapshot

    def test_collect_system_metrics(self):
        """Test collecting system metrics."""
        collector = MetricsCollector()

        system_metrics = collector.collect_system_metrics()

        assert "uptime_seconds" in system_metrics
        assert "active_agents" in system_metrics

    def test_get_custom_metrics_prometheus_format(self):
        """Test getting custom metrics in Prometheus format."""
        collector = MetricsCollector()

        custom_metrics = collector.get_custom_metrics()

        assert "prometheus" in custom_metrics
        assert "structured" in custom_metrics
        assert isinstance(custom_metrics["prometheus"], str)

    @pytest.mark.asyncio
    async def test_start_stop_exporting(self):
        """Test starting and stopping metric export."""
        collector = MetricsCollector()

        await collector.start_exporting()
        assert collector.export_task is not None

        await collector.stop_exporting()
        assert collector.export_task.cancelled() or collector.export_task.done()


class TestMetricDefinition:
    """Test cases for MetricDefinition class."""

    def test_metric_definition_creation(self):
        """Test creating a metric definition."""
        definition = MetricDefinition(
            name="test_metric",
            type=MetricType.COUNTER,
            description="Test metric",
            labels=["label1", "label2"],
        )

        assert definition.name == "test_metric"
        assert definition.type == MetricType.COUNTER
        assert definition.description == "Test metric"
        assert definition.labels == ["label1", "label2"]

    def test_metric_definition_with_buckets(self):
        """Test creating histogram metric with buckets."""
        definition = MetricDefinition(
            name="test_histogram",
            type=MetricType.HISTOGRAM,
            description="Test histogram",
            buckets=[0.1, 0.5, 1.0, 5.0],
        )

        assert definition.buckets == [0.1, 0.5, 1.0, 5.0]

    def test_metric_definition_with_quantiles(self):
        """Test creating summary metric with quantiles."""
        definition = MetricDefinition(
            name="test_summary",
            type=MetricType.SUMMARY,
            description="Test summary",
            quantiles=[0.5, 0.95, 0.99],
        )

        assert definition.quantiles == [0.5, 0.95, 0.99]


class TestMetricType:
    """Test cases for MetricType enum."""

    def test_metric_type_values(self):
        """Test that all metric types are defined."""
        assert MetricType.COUNTER.value == "counter"
        assert MetricType.GAUGE.value == "gauge"
        assert MetricType.HISTOGRAM.value == "histogram"
        assert MetricType.SUMMARY.value == "summary"
        assert MetricType.RATE.value == "rate"
