# src/observability/tracing/span_manager.py
import uuid
from dataclasses import dataclass
from datetime import datetime
from typing import Any, Dict, List, Optional

from src.observability.tracing.tracing import TraceSpan, TraceStatus


@dataclass
class SpanNode:
    """Node in span tree for visualization."""

    span: TraceSpan
    children: List["SpanNode"] = None

    def __post_init__(self):
        if self.children is None:
            self.children = []

    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary for serialization."""
        return {
            "span": self.span.to_dict(),
            "children": [child.to_dict() for child in self.children],
        }


class SpanManager:
    """
    Manages spans and builds span trees for visualization.
    """

    def __init__(self, tracer):
        self.tracer = tracer
        self.span_trees: Dict[str, SpanNode] = {}

    def build_span_tree(self, trace_id: str) -> Optional[SpanNode]:
        """Build a tree structure from spans in a trace."""
        spans = self.tracer.get_trace(trace_id)
        if not spans:
            return None

        # Create nodes for all spans
        nodes = {}
        for span in spans:
            nodes[span.span_id] = SpanNode(span=span)

        # Build tree
        root_node = None
        for span in spans:
            node = nodes[span.span_id]

            if span.parent_span_id is None:
                root_node = node
            else:
                parent_node = nodes.get(span.parent_span_id)
                if parent_node:
                    parent_node.children.append(node)

        # Store tree
        self.span_trees[trace_id] = root_node

        return root_node

    def get_span_tree(self, trace_id: str) -> Optional[SpanNode]:
        """Get span tree for a trace, building if necessary."""
        if trace_id in self.span_trees:
            return self.span_trees[trace_id]

        return self.build_span_tree(trace_id)

    def analyze_trace(self, trace_id: str) -> Dict[str, Any]:
        """Analyze trace for performance issues."""
        root_node = self.get_span_tree(trace_id)
        if not root_node:
            return {}

        # Calculate statistics
        spans = self._flatten_tree(root_node)

        # Find critical path (longest sequence)
        critical_path = self._find_critical_path(root_node)

        # Find bottlenecks (spans with high duration)
        bottlenecks = []
        for span in spans:
            if span.duration_ms and span.duration_ms > 1000:  # > 1 second
                bottlenecks.append(
                    {
                        "span_name": span.name,
                        "service": span.service,
                        "duration_ms": span.duration_ms,
                        "span_id": span.span_id,
                    }
                )

        # Calculate trace statistics
        total_duration = root_node.span.duration_ms or 0
        span_count = len(spans)

        # Group by service
        service_spans = {}
        for span in spans:
            service = span.service
            if service not in service_spans:
                service_spans[service] = []
            service_spans[service].append(span)

        service_stats = {}
        for service, service_span_list in service_spans.items():
            durations = [s.duration_ms for s in service_span_list if s.duration_ms]
            if durations:
                service_stats[service] = {
                    "span_count": len(service_span_list),
                    "total_time_ms": sum(durations),
                    "avg_time_ms": sum(durations) / len(durations),
                    "max_time_ms": max(durations),
                }

        return {
            "trace_id": trace_id,
            "total_duration_ms": total_duration,
            "span_count": span_count,
            "critical_path": critical_path,
            "bottlenecks": bottlenecks,
            "service_stats": service_stats,
            "root_span": root_node.span.name,
            "status": root_node.span.status.value,
        }

    def _flatten_tree(self, node: SpanNode) -> List[TraceSpan]:
        """Flatten span tree to list."""
        spans = [node.span]
        for child in node.children:
            spans.extend(self._flatten_tree(child))
        return spans

    def _find_critical_path(self, node: SpanNode) -> List[Dict[str, Any]]:
        """Find critical path (longest duration path) in span tree."""
        if not node.children:
            return [
                {
                    "span_name": node.span.name,
                    "service": node.span.service,
                    "duration_ms": node.span.duration_ms or 0,
                    "span_id": node.span.span_id,
                }
            ]

        # Find critical path in children
        child_paths = []
        for child in node.children:
            path = self._find_critical_path(child)
            path_duration = sum(p["duration_ms"] for p in path)
            child_paths.append((path_duration, path))

        # Select longest child path
        if child_paths:
            _, longest_child_path = max(child_paths, key=lambda x: x[0])
        else:
            longest_child_path = []

        # Add current node
        current_node = {
            "span_name": node.span.name,
            "service": node.span.service,
            "duration_ms": node.span.duration_ms or 0,
            "span_id": node.span.span_id,
        }

        return [current_node] + longest_child_path

    def get_service_dependencies(self, trace_id: str) -> Dict[str, List[str]]:
        """Extract service dependencies from trace."""
        root_node = self.get_span_tree(trace_id)
        if not root_node:
            return {}

        dependencies = {}

        def _extract_dependencies(node: SpanNode):
            for child in node.children:
                # Add dependency: node.service -> child.service
                if node.span.service != child.span.service:
                    if node.span.service not in dependencies:
                        dependencies[node.span.service] = []
                    if child.span.service not in dependencies[node.span.service]:
                        dependencies[node.span.service].append(child.span.service)

                _extract_dependencies(child)

        _extract_dependencies(root_node)

        return dependencies
