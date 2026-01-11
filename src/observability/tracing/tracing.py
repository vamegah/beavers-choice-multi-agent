# src/observability/tracing/tracing.py
import asyncio
from functools import wraps
import uuid
from contextvars import ContextVar
from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
from typing import Any, Callable, Dict, List, Optional

from src.observability.logging.structured_logger import StructuredLogger


class TraceStatus(str, Enum):
    """Trace status."""

    SUCCESS = "success"
    ERROR = "error"
    WARNING = "warning"
    UNKNOWN = "unknown"


@dataclass
class TraceSpan:
    """Represents a span in a distributed trace."""

    span_id: str
    trace_id: str
    parent_span_id: Optional[str] = None
    name: str = ""
    service: str = ""
    start_time: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    end_time: Optional[datetime] = None
    duration_ms: Optional[float] = None
    status: TraceStatus = TraceStatus.UNKNOWN
    tags: Dict[str, Any] = field(default_factory=dict)
    logs: List[Dict[str, Any]] = field(default_factory=list)
    attributes: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary."""
        return {
            "span_id": self.span_id,
            "trace_id": self.trace_id,
            "parent_span_id": self.parent_span_id,
            "name": self.name,
            "service": self.service,
            "start_time": self.start_time.isoformat() + "Z",
            "end_time": self.end_time.isoformat() + "Z" if self.end_time else None,
            "duration_ms": self.duration_ms,
            "status": self.status.value,
            "tags": self.tags,
            "logs": self.logs,
            "attributes": self.attributes,
        }

    def add_log(self, message: str, attributes: Optional[Dict[str, Any]] = None):
        """Add a log entry to the span."""
        log_entry = {
            "timestamp": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
            "message": message,
        }
        if attributes is not None:
            log_entry["attributes"] = attributes
        self.logs.append(log_entry)

    def add_tag(self, key: str, value: Any):
        """Add a tag to the span."""
        self.tags[key] = value

    def add_attribute(self, key: str, value: Any):
        """Add an attribute to the span."""
        self.attributes[key] = value

    def finish(self, status: Optional[TraceStatus] = None):
        """Finish the span."""
        self.end_time = datetime.now(timezone.utc)
        self.duration_ms = (self.end_time - self.start_time).total_seconds() * 1000

        if status:
            self.status = status
        elif self.status == TraceStatus.UNKNOWN:
            self.status = TraceStatus.SUCCESS


@dataclass
class TraceContext:
    """Context for distributed tracing."""

    trace_id: str
    span_id: str
    parent_span_id: Optional[str] = None

    def to_headers(self) -> Dict[str, str]:
        """Convert to HTTP headers for propagation."""
        return {
            "X-Trace-ID": self.trace_id,
            "X-Span-ID": self.span_id,
            "X-Parent-Span-ID": self.parent_span_id or "",
        }

    @classmethod
    def from_headers(cls, headers: Dict[str, str]) -> Optional["TraceContext"]:
        """Create from HTTP headers."""
        trace_id = headers.get("X-Trace-ID")
        span_id = headers.get("X-Span-ID")
        parent_span_id = headers.get("X-Parent-Span-ID") or None

        if trace_id and span_id:
            return cls(
                trace_id=trace_id, span_id=span_id, parent_span_id=parent_span_id
            )
        return None


class DistributedTracer:
    """
    Distributed tracer for tracking requests across multiple agents.
    """

    def __init__(self, logger: StructuredLogger = None):
        self.logger = logger or StructuredLogger("tracing")
        self.spans: Dict[str, TraceSpan] = {}
        self.traces: Dict[str, List[TraceSpan]] = {}

        # Context variables for current span
        self.current_trace_id = ContextVar("current_trace_id", default=None)
        self.current_span_id = ContextVar("current_span_id", default=None)

        # Export configuration
        self.export_batch_size = 100
        self.export_queue = asyncio.Queue()
        self.export_task = None

    def start_trace(
        self,
        name: str,
        service: str = "agent-system",
        trace_id: Optional[str] = None,
        parent_context: Optional[TraceContext] = None,
        **tags,
    ) -> TraceContext:
        """Start a new trace or continue an existing one."""
        if trace_id is None and parent_context is None:
            # Start new trace
            trace_id = str(uuid.uuid4())
            span_id = str(uuid.uuid4())
            parent_span_id = None
        elif parent_context:
            # Continue existing trace
            trace_id = parent_context.trace_id
            span_id = str(uuid.uuid4())
            parent_span_id = parent_context.span_id
        else:
            # Start with existing trace ID
            span_id = str(uuid.uuid4())
            parent_span_id = None

        # Create span
        span = TraceSpan(
            span_id=span_id,
            trace_id=trace_id,
            parent_span_id=parent_span_id,
            name=name,
            service=service,
            tags=tags,
        )

        # Store span
        self.spans[span_id] = span

        # Store in trace collection
        if trace_id not in self.traces:
            self.traces[trace_id] = []
        self.traces[trace_id].append(span)

        # Set context
        self.current_trace_id.set(trace_id)
        self.current_span_id.set(span_id)

        # Log trace start
        self.logger.info(
            f"Started trace: {name}",
            trace_id=trace_id,
            span_id=span_id,
            span_name=name,
            service=service,
            event="trace_started",
        )

        return TraceContext(
            trace_id=trace_id, span_id=span_id, parent_span_id=parent_span_id
        )

    def start_span(
        self, name: str, service: Optional[str] = None, **tags
    ) -> Optional[TraceContext]:
        """Start a new span in the current trace."""
        trace_id = self.current_trace_id.get()
        parent_span_id = self.current_span_id.get()

        if not trace_id:
            # No active trace, start new one
            return self.start_trace(name, service or "agent-system", **tags)

        # Create child span
        span_id = str(uuid.uuid4())

        span = TraceSpan(
            span_id=span_id,
            trace_id=trace_id,
            parent_span_id=parent_span_id,
            name=name,
            service=service or "agent-system",
            tags=tags,
        )

        # Store span
        self.spans[span_id] = span
        self.traces[trace_id].append(span)

        # Update context
        self.current_span_id.set(span_id)

        return TraceContext(
            trace_id=trace_id, span_id=span_id, parent_span_id=parent_span_id
        )

    def end_span(
        self,
        span_id: Optional[str] = None,
        status: Optional[TraceStatus] = None,
        error: Optional[Exception] = None,
    ):
        """End the current or specified span."""
        if span_id is None:
            span_id = self.current_span_id.get()

        if span_id in self.spans:
            span = self.spans[span_id]

            if error:
                span.status = TraceStatus.ERROR
                span.add_tag("error", True)
                span.add_tag("error.message", str(error))
                span.add_tag("error.type", type(error).__name__)
            elif status:
                span.status = status

            span.finish()

            # Restore parent span context if available
            if span.parent_span_id:
                self.current_span_id.set(span.parent_span_id)

            # Log span completion
            self.logger.info(
                f"Completed span: {span.name}",
                trace_id=span.trace_id,
                span_id=span.span_id,
                span_name=span.name,
                duration_ms=span.duration_ms,
                status=span.status.value,
                event="span_completed",
            )

            # Queue for export
            if self.export_task:
                self.export_queue.put_nowait(span)

    def get_current_context(self) -> Optional[TraceContext]:
        """Get current trace context."""
        trace_id = self.current_trace_id.get()
        span_id = self.current_span_id.get()

        if trace_id and span_id:
            span = self.spans.get(span_id)
            parent_span_id = span.parent_span_id if span else None

            return TraceContext(
                trace_id=trace_id, span_id=span_id, parent_span_id=parent_span_id
            )
        return None

    def add_span_tag(self, key: str, value: Any, span_id: Optional[str] = None):
        """Add tag to current or specified span."""
        if span_id is None:
            span_id = self.current_span_id.get()

        if span_id in self.spans:
            self.spans[span_id].add_tag(key, value)

    def add_span_log(
        self,
        message: str,
        attributes: Optional[Dict[str, Any]] = None,
        span_id: Optional[str] = None,
    ):
        """Add log to current or specified span."""
        if span_id is None:
            span_id = self.current_span_id.get()

        if span_id in self.spans:
            self.spans[span_id].add_log(message, attributes)

    def trace_decorator(self, name: str, service: str = "agent-system"):
        """
        Decorator to trace function execution.

        Usage:
            @tracer.trace_decorator("process_sales_order")
            async def process_order(order_data):
                ...
        """

        def decorator(func: Callable):
            @wraps(func)
            async def async_wrapper(*args, **kwargs):
                # Start span
                context = self.start_span(name, service)

                try:
                    result = await func(*args, **kwargs)
                    self.end_span(context.span_id, TraceStatus.SUCCESS)
                    return result
                except Exception as e:
                    self.end_span(context.span_id, TraceStatus.ERROR, e)
                    raise

            @wraps(func)
            def sync_wrapper(*args, **kwargs):
                # Start span
                context = self.start_span(name, service)

                try:
                    result = func(*args, **kwargs)
                    self.end_span(context.span_id, TraceStatus.SUCCESS)
                    return result
                except Exception as e:
                    self.end_span(context.span_id, TraceStatus.ERROR, e)
                    raise

            if asyncio.iscoroutinefunction(func):
                return async_wrapper
            return sync_wrapper

        return decorator

    def agent_trace_decorator(self, agent_name: str):
        """
        Special decorator for agent methods.

        Usage:
            @tracer.agent_trace_decorator("sales_agent")
            async def process_message(self, message):
                ...
        """

        def decorator(func: Callable):
            @wraps(func)
            async def async_wrapper(self, *args, **kwargs):
                span_name = f"{agent_name}.{func.__name__}"

                # Get agent ID if available
                agent_id = getattr(self, "agent_id", None)
                agent_role = getattr(self, "role", None)

                context = self.start_span(span_name, agent_name)

                if agent_id:
                    self.add_span_tag("agent.id", agent_id, context.span_id)
                if agent_role:
                    self.add_span_tag(
                        "agent.role",
                        (
                            agent_role.value
                            if hasattr(agent_role, "value")
                            else agent_role
                        ),
                        context.span_id,
                    )

                try:
                    result = await func(self, *args, **kwargs)
                    self.end_span(context.span_id, TraceStatus.SUCCESS)
                    return result
                except Exception as e:
                    self.end_span(context.span_id, TraceStatus.ERROR, e)
                    raise

            @wraps(func)
            def sync_wrapper(self, *args, **kwargs):
                span_name = f"{agent_name}.{func.__name__}"

                # Get agent ID if available
                agent_id = getattr(self, "agent_id", None)
                agent_role = getattr(self, "role", None)

                context = self.start_span(span_name, agent_name)

                if agent_id:
                    self.add_span_tag("agent.id", agent_id, context.span_id)
                if agent_role:
                    self.add_span_tag(
                        "agent.role",
                        (
                            agent_role.value
                            if hasattr(agent_role, "value")
                            else agent_role
                        ),
                        context.span_id,
                    )

                try:
                    result = func(self, *args, **kwargs)
                    self.end_span(context.span_id, TraceStatus.SUCCESS)
                    return result
                except Exception as e:
                    self.end_span(context.span_id, TraceStatus.ERROR, e)
                    raise

            if asyncio.iscoroutinefunction(func):
                return async_wrapper
            return sync_wrapper

        return decorator

    def get_trace(self, trace_id: str) -> Optional[List[TraceSpan]]:
        """Get all spans for a trace."""
        return self.traces.get(trace_id)

    def get_trace_summary(self, trace_id: str) -> Optional[Dict[str, Any]]:
        """Get summary of a trace."""
        spans = self.traces.get(trace_id)
        if not spans:
            return None

        root_span = next((s for s in spans if s.parent_span_id is None), spans[0])

        # Calculate trace duration
        end_times = [s.end_time for s in spans if s.end_time]
        if end_times:
            trace_end = max(end_times)
            trace_duration = (trace_end - root_span.start_time).total_seconds() * 1000
        else:
            trace_duration = None

        # Count spans by status
        status_counts = {}
        for span in spans:
            status = span.status.value
            status_counts[status] = status_counts.get(status, 0) + 1

        return {
            "trace_id": trace_id,
            "root_span": root_span.name,
            "service": root_span.service,
            "start_time": root_span.start_time.isoformat() + "Z",
            "duration_ms": trace_duration,
            "span_count": len(spans),
            "status_counts": status_counts,
            "services": list(set(s.service for s in spans)),
        }

    async def start_exporting(self):
        """Start exporting traces to external systems."""
        self.export_task = asyncio.create_task(self._export_traces_loop())

    async def stop_exporting(self):
        """Stop exporting traces."""
        if self.export_task:
            self.export_task.cancel()
            try:
                await self.export_task
            except asyncio.CancelledError:
                pass

    async def _export_traces_loop(self):
        """Export traces in batches."""
        batch = []

        while True:
            try:
                # Wait for span or timeout
                try:
                    span = await asyncio.wait_for(self.export_queue.get(), timeout=5.0)
                    batch.append(span)
                except asyncio.TimeoutError:
                    pass

                # Export if batch is full or we have spans and timeout occurred
                if len(batch) >= self.export_batch_size or (
                    batch and not self.export_queue.empty()
                ):
                    await self._export_batch(batch)
                    batch = []

            except asyncio.CancelledError:
                # Export remaining spans before exiting
                if batch:
                    await self._export_batch(batch)
                break
            except Exception as e:
                self.logger.error(f"Error in trace export: {e}")
                await asyncio.sleep(1)

    async def _export_batch(self, spans: List[TraceSpan]):
        """Export a batch of spans."""
        # This would export to Jaeger, Zipkin, etc.
        # For now, just log them
        for span in spans:
            self.logger.debug(
                f"Exporting span: {span.name}",
                span_data=span.to_dict(),
                event="span_exported",
            )

        self.logger.info(
            f"Exported {len(spans)} spans",
            span_count=len(spans),
            event="batch_exported",
        )
