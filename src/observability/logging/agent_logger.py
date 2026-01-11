# src/observability/logging/agent_logger.py
from datetime import datetime, timezone
from enum import Enum
from typing import Any, Dict, Optional

from src.core.schemas import AgentRole, Message
from src.observability.logging.structured_logger import StructuredLogger


class AgentLogLevel(str, Enum):
    """Agent-specific log levels."""

    AGENT_INIT = "agent_init"
    AGENT_PROCESS = "agent_process"
    AGENT_TOOL = "agent_tool"
    AGENT_ERROR = "agent_error"
    AGENT_PERFORMANCE = "agent_performance"


class AgentLogger:
    """
    Specialized logger for agent activities and interactions.
    """

    def __init__(self, logger: StructuredLogger = None):
        self.logger = logger or StructuredLogger("agent")

    def log_agent_init(
        self,
        agent_id: str,
        agent_role: AgentRole,
        capabilities: list,
        config: Dict[str, Any],
    ):
        """Log agent initialization."""
        self.logger.info(
            f"Agent initialized: {agent_role.value}",
            agent_id=agent_id,
            agent_role=agent_role.value,
            capabilities=capabilities,
            config=config,
            log_level=AgentLogLevel.AGENT_INIT.value,
            event="agent_initialized",
        )

    def log_agent_message(
        self,
        agent_id: str,
        agent_role: AgentRole,
        message: Message,
        processing_time: Optional[float] = None,
    ):
        """Log agent message processing."""
        log_data = {
            "agent_id": agent_id,
            "agent_role": agent_role.value,
            "message_id": message.id,
            "message_role": message.role,
            "message_content": message.content[:500],  # Limit content length
            "log_level": AgentLogLevel.AGENT_PROCESS.value,
            "event": "message_processed",
        }

        if processing_time is not None:
            log_data["processing_time_ms"] = processing_time * 1000
            log_data["performance_metric"] = "message_processing_time"

        self.logger.info(
            f"Agent {agent_role.value} processed message {message.id}", **log_data
        )

    def log_agent_tool_usage(
        self,
        agent_id: str,
        agent_role: AgentRole,
        tool_name: str,
        tool_input: Dict[str, Any],
        tool_output: Dict[str, Any],
        execution_time: float,
    ):
        """Log agent tool usage."""
        self.logger.info(
            f"Agent {agent_role.value} used tool {tool_name}",
            agent_id=agent_id,
            agent_role=agent_role.value,
            tool_name=tool_name,
            tool_input=tool_input,
            tool_output=tool_output,
            execution_time_ms=execution_time * 1000,
            log_level=AgentLogLevel.AGENT_TOOL.value,
            event="tool_used",
        )

    def log_agent_decision(
        self,
        agent_id: str,
        agent_role: AgentRole,
        decision_type: str,
        decision_data: Dict[str, Any],
        alternatives: Optional[list] = None,
        confidence: Optional[float] = None,
    ):
        """Log agent decisions for explainability."""
        log_data = {
            "agent_id": agent_id,
            "agent_role": agent_role.value,
            "decision_type": decision_type,
            "decision_data": decision_data,
            "log_level": AgentLogLevel.AGENT_PROCESS.value,
            "event": "decision_made",
        }

        if alternatives:
            log_data["alternatives_considered"] = alternatives
        if confidence is not None:
            log_data["confidence_score"] = confidence

        self.logger.info(
            f"Agent {agent_role.value} made {decision_type} decision", **log_data
        )

    def log_agent_error(
        self,
        agent_id: str,
        agent_role: AgentRole,
        error_type: str,
        error_message: str,
        context: Optional[Dict[str, Any]] = None,
        stack_trace: Optional[str] = None,
    ):
        """Log agent errors with context."""
        error_data = {
            "agent_id": agent_id,
            "agent_role": agent_role.value,
            "error_type": error_type,
            "error_message": error_message,
            "log_level": AgentLogLevel.AGENT_ERROR.value,
            "event": "agent_error",
            "timestamp": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
        }

        if context:
            error_data["error_context"] = context
        if stack_trace:
            error_data["stack_trace"] = stack_trace

        self.logger.error(f"Agent {agent_role.value} error: {error_type}", **error_data)

    def log_agent_performance(
        self,
        agent_id: str,
        agent_role: AgentRole,
        metric_name: str,
        metric_value: float,
        unit: str = "ms",
        tags: Optional[Dict[str, str]] = None,
    ):
        """Log agent performance metrics."""
        perf_data = {
            "agent_id": agent_id,
            "agent_role": agent_role.value,
            "metric_name": metric_name,
            "metric_value": metric_value,
            "metric_unit": unit,
            "log_level": AgentLogLevel.AGENT_PERFORMANCE.value,
            "event": "performance_metric",
        }

        if tags:
            perf_data["tags"] = tags

        self.logger.info(
            f"Agent {agent_role.value} performance: {metric_name}={metric_value}{unit}",
            **perf_data,
        )

    def log_agent_interaction(
        self,
        from_agent_id: str,
        from_agent_role: AgentRole,
        to_agent_id: str,
        to_agent_role: AgentRole,
        interaction_type: str,
        data: Dict[str, Any],
        latency: Optional[float] = None,
    ):
        """Log interactions between agents."""
        interaction_data = {
            "from_agent_id": from_agent_id,
            "from_agent_role": from_agent_role.value,
            "to_agent_id": to_agent_id,
            "to_agent_role": to_agent_role.value,
            "interaction_type": interaction_type,
            "interaction_data": data,
            "log_level": AgentLogLevel.AGENT_PROCESS.value,
            "event": "agent_interaction",
        }

        if latency is not None:
            interaction_data["latency_ms"] = latency * 1000

        self.logger.info(
            f"Agent interaction: {from_agent_role.value} -> {to_agent_role.value}",
            **interaction_data,
        )
