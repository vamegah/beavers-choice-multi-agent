# src/config/logging.py
"""
Structured logging configuration for the multi-agent system.
Supports JSON logging, distributed tracing, and log aggregation.
"""
import json
import logging
import sys
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, Optional

import structlog

from src.config.settings import settings

# Configure structlog for structured logging
structlog.configure(
    processors=[
        structlog.contextvars.merge_contextvars,
        structlog.stdlib.filter_by_level,
        structlog.processors.TimeStamper(fmt="iso"),
        structlog.stdlib.add_logger_name,
        structlog.stdlib.add_log_level,
        structlog.stdlib.PositionalArgumentsFormatter(),
        structlog.processors.StackInfoRenderer(),
        structlog.processors.format_exc_info,
        structlog.processors.UnicodeDecoder(),
        (
            structlog.processors.JSONRenderer()
            if settings.LOG_FORMAT == "json"
            else structlog.dev.ConsoleRenderer()
        ),
    ],
    context_class=dict,  # Use dict class, not Dict type annotation
    logger_factory=structlog.stdlib.LoggerFactory(),
    cache_logger_on_first_use=True,
)


def setup_logging() -> None:
    """Setup comprehensive logging configuration"""

    # Create logs directory
    logs_dir = Path(settings.LOGS_DIR)
    logs_dir.mkdir(parents=True, exist_ok=True)

    # Configure root logger
    root_logger = logging.getLogger()
    root_logger.setLevel(getattr(logging, settings.LOG_LEVEL))

    # Clear existing handlers
    root_logger.handlers.clear()

    # Console handler
    console_handler = logging.StreamHandler(sys.stdout)
    console_handler.setLevel(getattr(logging, settings.LOG_LEVEL))

    if settings.LOG_FORMAT == "json":
        console_formatter = logging.Formatter(
            "%(asctime)s - %(name)s - %(levelname)s - %(message)s"
        )
    else:
        console_formatter = logging.Formatter(
            "%(asctime)s - %(name)s - %(levelname)s - %(message)s"
        )

    console_handler.setFormatter(console_formatter)
    root_logger.addHandler(console_handler)

    # File handler for all logs
    all_logs_file = logs_dir / "system.log"
    file_handler = logging.FileHandler(all_logs_file)
    file_handler.setLevel(logging.INFO)
    file_handler.setFormatter(console_formatter)
    root_logger.addHandler(file_handler)

    # Error log file
    error_log_file = logs_dir / "errors.log"
    error_handler = logging.FileHandler(error_log_file)
    error_handler.setLevel(logging.ERROR)
    error_handler.setFormatter(console_formatter)
    root_logger.addHandler(error_handler)

    # Agent-specific logger
    agent_log_file = logs_dir / "agents.log"
    agent_handler = logging.FileHandler(agent_log_file)
    agent_handler.setLevel(logging.DEBUG if settings.is_development else logging.INFO)

    agent_formatter = logging.Formatter(
        "%(asctime)s - %(name)s - AGENT:%(agent_id)s - %(levelname)s - %(message)s"
    )
    agent_handler.setFormatter(agent_formatter)

    agent_logger = logging.getLogger("agents")
    agent_logger.addHandler(agent_handler)
    agent_logger.propagate = False

    # Audit logger
    audit_log_file = logs_dir / "audit.log"
    audit_handler = logging.FileHandler(audit_log_file)
    audit_handler.setLevel(logging.INFO)

    audit_formatter = logging.Formatter(
        "%(asctime)s - USER:%(user_id)s - ACTION:%(action)s - RESOURCE:%(resource)s - STATUS:%(status)s - %(message)s"
    )
    audit_handler.setFormatter(audit_formatter)

    audit_logger = logging.getLogger("audit")
    audit_logger.addHandler(audit_handler)
    audit_logger.propagate = False

    # Performance logger
    perf_log_file = logs_dir / "performance.log"
    perf_handler = logging.FileHandler(perf_log_file)
    perf_handler.setLevel(logging.INFO)

    perf_formatter = logging.Formatter(
        "%(asctime)s - OPERATION:%(operation)s - DURATION:%(duration_ms)s ms - %(message)s"
    )
    perf_handler.setFormatter(perf_formatter)

    perf_logger = logging.getLogger("performance")
    perf_logger.addHandler(perf_handler)
    perf_logger.propagate = False

    # Suppress noisy libraries
    logging.getLogger("uvicorn").setLevel(logging.WARNING)
    logging.getLogger("sqlalchemy").setLevel(logging.WARNING)
    logging.getLogger("httpx").setLevel(logging.WARNING)
    logging.getLogger("httpcore").setLevel(logging.WARNING)

    logging.info(f"Logging initialized with level: {settings.LOG_LEVEL}")


def get_logger(name: Optional[str] = None) -> structlog.stdlib.BoundLogger:
    """Get a structured logger instance"""
    return structlog.get_logger(name)


class AgentLogger:
    """Specialized logger for agents with context"""

    def __init__(self, agent_id: str, agent_name: str):
        self.agent_id = agent_id
        self.agent_name = agent_name
        self.logger = get_logger(f"agent.{agent_name}")

    def info(self, message: str, **kwargs):
        """Log info message with agent context"""
        self.logger.info(
            message, agent_id=self.agent_id, agent_name=self.agent_name, **kwargs
        )

    def debug(self, message: str, **kwargs):
        """Log debug message with agent context"""
        self.logger.debug(
            message, agent_id=self.agent_id, agent_name=self.agent_name, **kwargs
        )

    def warning(self, message: str, **kwargs):
        """Log warning message with agent context"""
        self.logger.warning(
            message, agent_id=self.agent_id, agent_name=self.agent_name, **kwargs
        )

    def error(self, message: str, error: Optional[Exception] = None, **kwargs):
        """Log error message with agent context"""
        extra = {"agent_id": self.agent_id, "agent_name": self.agent_name, **kwargs}

        if error:
            extra["error_type"] = type(error).__name__
            extra["error_message"] = str(error)

        self.logger.error(message, **extra)

    def audit(
        self,
        action: str,
        resource: str,
        status: str,
        user_id: Optional[str] = None,
        **kwargs,
    ):
        """Log audit trail"""
        audit_logger = get_logger("audit")
        audit_logger.info(
            f"Agent {self.agent_name} performed {action} on {resource}",
            agent_id=self.agent_id,
            agent_name=self.agent_name,
            action=action,
            resource=resource,
            status=status,
            user_id=user_id,
            **kwargs,
        )

    def performance(self, operation: str, duration_ms: float, **kwargs):
        """Log performance metrics"""
        perf_logger = get_logger("performance")
        perf_logger.info(
            f"Agent {self.agent_name} completed {operation}",
            agent_id=self.agent_id,
            agent_name=self.agent_name,
            operation=operation,
            duration_ms=duration_ms,
            **kwargs,
        )


class ContextLogger:
    """Logger that maintains context across operations"""

    def __init__(self, context_id: str):
        self.context_id = context_id
        self.context_vars = {}

    def bind(self, **kwargs):
        """Bind variables to context"""
        self.context_vars.update(kwargs)
        return self

    def get_logger(self, name: str) -> structlog.stdlib.BoundLogger:
        """Get logger with context"""
        logger = get_logger(name)
        return logger.bind(context_id=self.context_id, **self.context_vars)


# Initialize logging
setup_logging()
logger = get_logger(__name__)
