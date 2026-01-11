import pytest
import asyncio
from datetime import datetime, timezone
from unittest.mock import Mock, patch
from src.observability.logging.structured_logger import StructuredLogger

from src.observability.tracing.tracing import (
    DistributedTracer,
    TraceContext,
    TraceSpan,
    TraceStatus,
)


class TestAddSpanLog:
    """Test cases for DistributedTracer.add_span_log method"""

    @pytest.fixture
    def tracer(self):
        """Create a tracer instance for testing"""
        logger = Mock(spec=StructuredLogger)
        return DistributedTracer(logger=logger)

    @pytest.fixture
    def test_span(self, tracer):
        """Create a test span"""
        context = tracer.start_trace("test_trace", service="test_service")
        return context.span_id

    def test_add_log_to_current_span(self, tracer, test_span):
        """Test adding log to current span without specifying span_id"""
        # Arrange
        message = "Test log message"
        attributes = {"key1": "value1", "key2": 123}

        # Act
        tracer.add_span_log(message, attributes)

        # Assert
        span = tracer.spans[test_span]
        assert len(span.logs) == 1
        log_entry = span.logs[0]
        assert log_entry["message"] == message
        assert log_entry["attributes"] == attributes
        assert "timestamp" in log_entry

    def test_add_log_to_specified_span(self, tracer):
        """Test adding log to a specific span by span_id"""
        # Arrange
        context1 = tracer.start_trace("trace1", service="service1")
        context2 = tracer.start_span("span2", service="service2")
        message = "Log for specific span"
        attributes = {"target": "span1"}

        # Act - Add log to first span, not current
        tracer.add_span_log(message, attributes, span_id=context1.span_id)

        # Assert
        span1 = tracer.spans[context1.span_id]
        span2 = tracer.spans[context2.span_id]
        assert len(span1.logs) == 1
        assert span1.logs[0]["message"] == message
        assert len(span2.logs) == 0  # Current span should not have the log

    def test_add_log_without_attributes(self, tracer, test_span):
        """Test adding log without attributes"""
        # Arrange
        message = "Simple log message"

        # Act
        tracer.add_span_log(message)

        # Assert
        span = tracer.spans[test_span]
        assert len(span.logs) == 1
        log_entry = span.logs[0]
        assert log_entry["message"] == message
        assert "attributes" not in log_entry

    def test_add_multiple_logs_to_same_span(self, tracer, test_span):
        """Test adding multiple logs to the same span"""
        # Arrange
        messages = ["First log", "Second log", "Third log"]

        # Act
        for i, msg in enumerate(messages):
            tracer.add_span_log(msg, {"index": i})

        # Assert
        span = tracer.spans[test_span]
        assert len(span.logs) == 3
        for i, log_entry in enumerate(span.logs):
            assert log_entry["message"] == messages[i]
            assert log_entry["attributes"]["index"] == i

    def test_add_log_with_empty_attributes(self, tracer, test_span):
        """Test adding log with empty attributes dictionary"""
        # Arrange
        message = "Log with empty attributes"
        attributes = {}

        # Act
        tracer.add_span_log(message, attributes)

        # Assert
        span = tracer.spans[test_span]
        assert len(span.logs) == 1
        log_entry = span.logs[0]
        assert log_entry["message"] == message
        assert log_entry["attributes"] == {}

    def test_add_log_to_nonexistent_span(self, tracer):
        """Test adding log to a span_id that doesn't exist"""
        # Arrange
        invalid_span_id = "nonexistent_span_id"
        message = "This should not be added"

        # Act
        tracer.add_span_log(message, {"test": "value"}, span_id=invalid_span_id)

        # Assert - Should not raise error, just silently ignore
        assert invalid_span_id not in tracer.spans

    def test_add_log_when_no_current_span(self, tracer):
        """Test adding log when there is no current span context"""
        # Arrange
        message = "Log with no context"

        # Act - Should not raise error
        tracer.add_span_log(message)

        # Assert - No logs should be added anywhere
        assert len(tracer.spans) == 0

    def test_add_log_with_complex_attributes(self, tracer, test_span):
        """Test adding log with complex nested attributes"""
        # Arrange
        message = "Complex log"
        attributes = {
            "user": {"id": 123, "name": "John Doe"},
            "metadata": {"tags": ["important", "urgent"], "priority": 5},
            "timestamp": datetime.now(timezone.utc).isoformat(),
        }

        # Act
        tracer.add_span_log(message, attributes)

        # Assert
        span = tracer.spans[test_span]
        log_entry = span.logs[0]
        assert log_entry["attributes"] == attributes
        assert log_entry["attributes"]["user"]["id"] == 123
        assert isinstance(log_entry["attributes"]["metadata"]["tags"], list)

    def test_add_log_preserves_log_order(self, tracer, test_span):
        """Test that logs are added in chronological order"""
        # Arrange
        messages = [f"Log {i}" for i in range(5)]

        # Act
        for msg in messages:
            tracer.add_span_log(msg)

        # Assert
        span = tracer.spans[test_span]
        assert len(span.logs) == 5
        for i, log_entry in enumerate(span.logs):
            assert log_entry["message"] == messages[i]

    def test_add_log_timestamp_format(self, tracer, test_span):
        """Test that log timestamp is properly formatted"""
        # Arrange
        message = "Timestamp test"

        # Act
        tracer.add_span_log(message)

        # Assert
        span = tracer.spans[test_span]
        log_entry = span.logs[0]
        assert "timestamp" in log_entry
        # Verify it's ISO format with Z suffix
        timestamp = log_entry["timestamp"]
        assert timestamp.endswith("Z")
        # Verify it can be parsed back to datetime
        parsed = datetime.fromisoformat(timestamp.replace("Z", "+00:00"))
        assert isinstance(parsed, datetime)

    def test_add_log_with_none_message(self, tracer, test_span):
        """Test adding log with None as message"""
        # Act & Assert - Should handle gracefully
        tracer.add_span_log(None)
        span = tracer.spans[test_span]
        # Log should still be added with None message
        assert len(span.logs) == 1

    def test_add_log_after_span_finished(self, tracer, test_span):
        """Test adding log to a span that has already been finished"""
        # Arrange
        tracer.end_span(test_span)
        message = "Log after finish"

        # Act
        tracer.add_span_log(message, span_id=test_span)

        # Assert - Log should still be added
        span = tracer.spans[test_span]
        assert len(span.logs) == 1
        assert span.logs[0]["message"] == message

    @pytest.mark.asyncio
    async def test_add_log_with_nested_spans(self, tracer):
        """Test adding logs to nested spans"""
        # Arrange
        parent_context = tracer.start_trace("parent", service="service1")
        child_context = tracer.start_span("child", service="service2")

        # Act
        tracer.add_span_log("Parent log", span_id=parent_context.span_id)
        tracer.add_span_log("Child log")  # Should go to current (child) span

        # Assert
        parent_span = tracer.spans[parent_context.span_id]
        child_span = tracer.spans[child_context.span_id]
        assert len(parent_span.logs) == 1
        assert parent_span.logs[0]["message"] == "Parent log"
        assert len(child_span.logs) == 1
        assert child_span.logs[0]["message"] == "Child log"

    def test_add_log_with_special_characters(self, tracer, test_span):
        """Test adding log with special characters in message and attributes"""
        # Arrange
        message = (
            "Log with special chars: ñ, é, 中文, emoji 🚀, \"quotes\", 'apostrophes'"
        )
        attributes = {"special": "value with 特殊字符 and symbols: @#$%"}

        # Act
        tracer.add_span_log(message, attributes)

        # Assert
        span = tracer.spans[test_span]
        log_entry = span.logs[0]
        assert log_entry["message"] == message
        assert log_entry["attributes"]["special"] == attributes["special"]
