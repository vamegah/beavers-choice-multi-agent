# src/observability/logging/structured_logger.py
import asyncio
import json
import logging
import uuid
from contextvars import ContextVar
from datetime import datetime
from functools import wraps
from typing import Any, Callable, Dict, Optional

from src.config.logging import (  # LogLevel doesn't exist - use logging.INFO etc instead
    setup_logging,
)

# Context variables for distributed tracing
TRACE_ID = ContextVar("trace_id", default=None)
SPAN_ID = ContextVar("span_id", default=None)


class StructuredLogger:
    """
    Structured logger with context propagation for distributed systems.
    """

    def __init__(
        self,
        name: str,
        level: int = logging.INFO,
        service_name: str = "beavers-choice-agent-system",
    ):
        self.logger = logging.getLogger(name)
        self.service_name = service_name

        # Add custom fields to log records
        old_factory = logging.getLogRecordFactory()

        def record_factory(*args, **kwargs):
            record = old_factory(*args, **kwargs)

            # Add trace context
            trace_id = TRACE_ID.get()
            span_id = SPAN_ID.get()

            if trace_id:
                record.trace_id = trace_id
            if span_id:
                record.span_id = span_id

            return record

        logging.setLogRecordFactory(record_factory)

    def set_trace_context(self, trace_id: str, span_id: str = None):
        """Set trace context for current execution context."""
        TRACE_ID.set(trace_id)
        SPAN_ID.set(span_id or str(uuid.uuid4()))

    def clear_trace_context(self):
        """Clear trace context."""
        TRACE_ID.set(None)
        SPAN_ID.set(None)

    def log(
        self,
        level: int,
        message: str,
        extra: Optional[Dict[str, Any]] = None,
        agent_id: Optional[str] = None,
        workflow_id: Optional[str] = None,
        **kwargs,
    ):
        """Log a message with structured context."""
        log_extra = extra or {}

        # Add agent and workflow context
        if agent_id:
            log_extra["agent_id"] = agent_id
        if workflow_id:
            log_extra["workflow_id"] = workflow_id

        # Add any additional kwargs
        log_extra.update(kwargs)

        # Create a log record with extra data
        # Convert integer level to method name (e.g., 20 -> "info")
        level_name = logging.getLevelName(level).lower()
        log_method = getattr(self.logger, level_name)

        if log_extra:
            log_method(message, extra=log_extra)
        else:
            log_method(message)

    def info(self, message: str, **kwargs):
        """Log info level message."""
        self.log(logging.INFO, message, **kwargs)

    def debug(self, message: str, **kwargs):
        """Log debug level message."""
        self.log(logging.DEBUG, message, **kwargs)

    def warning(self, message: str, **kwargs):
        """Log warning level message."""
        self.log(logging.WARNING, message, **kwargs)

    def error(self, message: str, **kwargs):
        """Log error level message."""
        self.log(logging.ERROR, message, **kwargs)

    def critical(self, message: str, **kwargs):
        """Log critical level message."""
        self.log(logging.CRITICAL, message, **kwargs)

    def with_context(
        self,
        agent_id: Optional[str] = None,
        workflow_id: Optional[str] = None,
        **extra_context,
    ) -> "StructuredLogger":
        """Return a logger with pre-set context."""
        return ContextLogger(
            parent=self,
            agent_id=agent_id,
            workflow_id=workflow_id,
            extra_context=extra_context,
        )

    def trace_decorator(self, operation_name: str):
        """
        Decorator to trace function execution.

        Usage:
            @logger.trace_decorator("process_sales_inquiry")
            async def process_inquiry(message):
                ...
        """

        def decorator(func: Callable):
            @wraps(func)
            async def async_wrapper(*args, **kwargs):
                trace_id = TRACE_ID.get() or str(uuid.uuid4())
                span_id = str(uuid.uuid4())

                self.set_trace_context(trace_id, span_id)

                self.info(
                    f"Starting {operation_name}",
                    operation=operation_name,
                    span_id=span_id,
                    trace_id=trace_id,
                )

                start_time = datetime.utcnow()
                try:
                    result = await func(*args, **kwargs)
                    duration = (datetime.utcnow() - start_time).total_seconds()

                    self.info(
                        f"Completed {operation_name}",
                        operation=operation_name,
                        duration_seconds=duration,
                        span_id=span_id,
                        trace_id=trace_id,
                        status="success",
                    )

                    return result
                except Exception as e:
                    duration = (datetime.utcnow() - start_time).total_seconds()

                    self.error(
                        f"Failed {operation_name}: {str(e)}",
                        operation=operation_name,
                        duration_seconds=duration,
                        span_id=span_id,
                        trace_id=trace_id,
                        status="error",
                        error_type=type(e).__name__,
                        error_message=str(e),
                    )

                    raise

            @wraps(func)
            def sync_wrapper(*args, **kwargs):
                trace_id = TRACE_ID.get() or str(uuid.uuid4())
                span_id = str(uuid.uuid4())

                self.set_trace_context(trace_id, span_id)

                self.info(
                    f"Starting {operation_name}",
                    operation=operation_name,
                    span_id=span_id,
                    trace_id=trace_id,
                )

                start_time = datetime.utcnow()
                try:
                    result = func(*args, **kwargs)
                    duration = (datetime.utcnow() - start_time).total_seconds()

                    self.info(
                        f"Completed {operation_name}",
                        operation=operation_name,
                        duration_seconds=duration,
                        span_id=span_id,
                        trace_id=trace_id,
                        status="success",
                    )

                    return result
                except Exception as e:
                    duration = (datetime.utcnow() - start_time).total_seconds()

                    self.error(
                        f"Failed {operation_name}: {str(e)}",
                        operation=operation_name,
                        duration_seconds=duration,
                        span_id=span_id,
                        trace_id=trace_id,
                        status="error",
                        error_type=type(e).__name__,
                        error_message=str(e),
                    )

                    raise

            if asyncio.iscoroutinefunction(func):
                return async_wrapper
            return sync_wrapper

        return decorator


class ContextLogger(StructuredLogger):
    """Logger with pre-set context."""

    def __init__(
        self,
        parent: StructuredLogger,
        agent_id: Optional[str] = None,
        workflow_id: Optional[str] = None,
        extra_context: Optional[Dict[str, Any]] = None,
    ):
        self.parent = parent
        self.agent_id = agent_id
        self.workflow_id = workflow_id
        self.extra_context = extra_context or {}
        self.service_name = parent.service_name

    def log(
        self,
        level: int,
        message: str,
        extra: Optional[Dict[str, Any]] = None,
        **kwargs,
    ):
        """Log with context."""
        merged_extra = self.extra_context.copy()
        if extra:
            merged_extra.update(extra)

        # Add agent and workflow context
        if self.agent_id and "agent_id" not in merged_extra:
            merged_extra["agent_id"] = self.agent_id
        if self.workflow_id and "workflow_id" not in merged_extra:
            merged_extra["workflow_id"] = self.workflow_id

        self.parent.log(level, message, merged_extra, **kwargs)
