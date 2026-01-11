# src/observability/tracing/visualization.py
import json
from datetime import datetime
from typing import Any, Dict, List, Optional

from src.observability.tracing.span_manager import SpanManager


class TraceVisualizer:
    """
    Generates visualizations for distributed traces.
    """

    def __init__(self, span_manager: SpanManager):
        self.span_manager = span_manager

    def generate_trace_timeline(self, trace_id: str) -> Dict[str, Any]:
        """Generate timeline visualization data for a trace."""
        root_node = self.span_manager.get_span_tree(trace_id)
        if not root_node:
            return {}

        spans = self.span_manager._flatten_tree(root_node)

        # Sort spans by start time
        spans.sort(key=lambda s: s.start_time)

        timeline_data = []
        for span in spans:
            # Calculate relative start and duration
            if root_node.span.start_time and span.start_time:
                relative_start = (
                    span.start_time - root_node.span.start_time
                ).total_seconds() * 1000
            else:
                relative_start = 0

            duration = span.duration_ms or 0

            timeline_data.append(
                {
                    "span_id": span.span_id,
                    "name": span.name,
                    "service": span.service,
                    "start_ms": relative_start,
                    "duration_ms": duration,
                    "status": span.status.value,
                    "parent_span_id": span.parent_span_id,
                    "tags": span.tags,
                }
            )

        return {
            "trace_id": trace_id,
            "root_start_time": (
                root_node.span.start_time.isoformat() + "Z"
                if root_node.span.start_time
                else None
            ),
            "total_duration_ms": root_node.span.duration_ms or 0,
            "timeline": timeline_data,
            "span_count": len(spans),
        }

    def generate_service_graph(self, trace_ids: List[str]) -> Dict[str, Any]:
        """Generate service dependency graph from multiple traces."""
        all_dependencies = {}
        service_stats = {}

        for trace_id in trace_ids:
            dependencies = self.span_manager.get_service_dependencies(trace_id)

            # Merge dependencies
            for from_service, to_services in dependencies.items():
                if from_service not in all_dependencies:
                    all_dependencies[from_service] = []

                for to_service in to_services:
                    if to_service not in all_dependencies[from_service]:
                        all_dependencies[from_service].append(to_service)

            # Analyze trace for service statistics
            analysis = self.span_manager.analyze_trace(trace_id)
            if analysis and "service_stats" in analysis:
                for service, stats in analysis["service_stats"].items():
                    if service not in service_stats:
                        service_stats[service] = {
                            "traces": 0,
                            "total_time_ms": 0,
                            "max_time_ms": 0,
                            "avg_time_ms": 0,
                        }

                    service_stats[service]["traces"] += 1
                    service_stats[service]["total_time_ms"] += stats["total_time_ms"]
                    service_stats[service]["max_time_ms"] = max(
                        service_stats[service]["max_time_ms"], stats["max_time_ms"]
                    )

        # Calculate averages
        for service, stats in service_stats.items():
            if stats["traces"] > 0:
                stats["avg_time_ms"] = stats["total_time_ms"] / stats["traces"]

        # Build graph nodes and edges
        nodes = []
        edges = []

        # Add nodes for all services
        all_services = set(all_dependencies.keys())
        for deps in all_dependencies.values():
            all_services.update(deps)

        for service in all_services:
            stats = service_stats.get(service, {})
            nodes.append(
                {
                    "id": service,
                    "label": service,
                    "traces": stats.get("traces", 0),
                    "avg_time_ms": stats.get("avg_time_ms", 0),
                    "max_time_ms": stats.get("max_time_ms", 0),
                }
            )

        # Add edges for dependencies
        for from_service, to_services in all_dependencies.items():
            for to_service in to_services:
                edges.append({"from": from_service, "to": to_service, "label": "calls"})

        return {
            "nodes": nodes,
            "edges": edges,
            "service_count": len(nodes),
            "dependency_count": len(edges),
        }

    def generate_performance_report(self, trace_ids: List[str]) -> Dict[str, Any]:
        """Generate performance report from multiple traces."""
        traces_data = []
        service_performance = {}
        error_traces = []

        for trace_id in trace_ids:
            analysis = self.span_manager.analyze_trace(trace_id)
            if analysis:
                traces_data.append(analysis)

                # Track errors
                if analysis.get("status") == "error":
                    error_traces.append(trace_id)

                # Aggregate service performance
                if "service_stats" in analysis:
                    for service, stats in analysis["service_stats"].items():
                        if service not in service_performance:
                            service_performance[service] = {
                                "traces": 0,
                                "total_time_ms": 0,
                                "span_counts": [],
                            }

                        service_performance[service]["traces"] += 1
                        service_performance[service]["total_time_ms"] += stats[
                            "total_time_ms"
                        ]
                        service_performance[service]["span_counts"].append(
                            stats["span_count"]
                        )

        # Calculate statistics
        total_traces = len(traces_data)
        total_duration = sum(t.get("total_duration_ms", 0) for t in traces_data)
        avg_duration = total_duration / total_traces if total_traces > 0 else 0

        # Calculate percentiles
        durations = [t.get("total_duration_ms", 0) for t in traces_data]
        durations.sort()

        if durations:
            p50 = durations[int(len(durations) * 0.5)]
            p95 = durations[int(len(durations) * 0.95)]
            p99 = durations[int(len(durations) * 0.99)]
        else:
            p50 = p95 = p99 = 0

        # Calculate service statistics
        service_stats = {}
        for service, perf in service_performance.items():
            avg_time = (
                perf["total_time_ms"] / perf["traces"] if perf["traces"] > 0 else 0
            )

            service_stats[service] = {
                "traces": perf["traces"],
                "avg_time_ms": avg_time,
                "avg_spans": (
                    sum(perf["span_counts"]) / len(perf["span_counts"])
                    if perf["span_counts"]
                    else 0
                ),
            }

        # Find slowest traces
        slow_traces = sorted(
            [(t["trace_id"], t.get("total_duration_ms", 0)) for t in traces_data],
            key=lambda x: x[1],
            reverse=True,
        )[:10]

        return {
            "report_time": datetime.utcnow().isoformat() + "Z",
            "total_traces": total_traces,
            "error_traces": len(error_traces),
            "error_rate": len(error_traces) / total_traces if total_traces > 0 else 0,
            "total_duration_ms": total_duration,
            "avg_duration_ms": avg_duration,
            "p50_duration_ms": p50,
            "p95_duration_ms": p95,
            "p99_duration_ms": p99,
            "service_stats": service_stats,
            "slow_traces": slow_traces,
            "error_trace_ids": error_traces,
        }

    def export_trace_to_json(self, trace_id: str) -> Optional[str]:
        """Export trace to JSON format."""
        timeline_data = self.generate_trace_timeline(trace_id)
        if not timeline_data:
            return None

        return json.dumps(timeline_data, indent=2, default=str)

    def export_service_graph_to_json(self, trace_ids: List[str]) -> str:
        """Export service graph to JSON format."""
        graph_data = self.generate_service_graph(trace_ids)
        return json.dumps(graph_data, indent=2, default=str)
