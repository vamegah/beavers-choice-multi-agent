# src/core/constants.py
from enum import Enum, StrEnum
from typing import Any, Dict

APP_NAME = "beavers-choice"


class AgentStatus(StrEnum):
    """Agent status enumeration"""

    INITIALIZING = "initializing"
    IDLE = "idle"
    PROCESSING = "processing"
    BUSY = "busy"
    ERROR = "error"
    OFFLINE = "offline"
    MAINTENANCE = "maintenance"


class TaskStatus(StrEnum):
    """Task status enumeration"""

    PENDING = "pending"
    ASSIGNED = "assigned"
    IN_PROGRESS = "in_progress"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"
    TIMEOUT = "timeout"


class WorkflowStatus(StrEnum):
    """Workflow status enumeration"""

    CREATED = "created"
    RUNNING = "running"
    PAUSED = "paused"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"
    ROLLED_BACK = "rolled_back"


class MessageType(StrEnum):
    """Message type enumeration"""

    USER_INPUT = "user_input"
    AGENT_RESPONSE = "agent_response"
    SYSTEM = "system"
    ERROR = "error"
    COMMAND = "command"
    NOTIFICATION = "notification"


class Priority(Enum):
    """Priority levels"""

    LOW = 1
    MEDIUM = 2
    HIGH = 3
    CRITICAL = 4
    EMERGENCY = 5


class RoutingStrategy(StrEnum):
    """Routing strategies"""

    CONTENT_BASED = "content_based"
    PRIORITY_BASED = "priority_based"
    LOAD_BALANCED = "load_balanced"
    ROUND_ROBIN = "round_robin"
    BROADCAST = "broadcast"


# System constants
DEFAULT_TIMEOUT_SECONDS = 30
MAX_RETRY_ATTEMPTS = 3
MAX_CONVERSATION_HISTORY = 50
MAX_WORKFLOW_STEPS = 20
MAX_STATE_SIZE_BYTES = 1024 * 1024  # 1 MB

# Error messages
ERROR_MESSAGES = {
    "AGENT_NOT_FOUND": "Agent not found",
    "AGENT_BUSY": "Agent is currently busy",
    "AGENT_ERROR": "Agent encountered an error",
    "INVALID_INPUT": "Invalid input provided",
    "TIMEOUT": "Operation timed out",
    "STATE_CONFLICT": "State conflict detected",
    "WORKFLOW_ERROR": "Workflow execution failed",
    "ROUTING_FAILED": "Failed to route message",
}

# Default configurations
DEFAULT_AGENT_CONFIG: Dict[str, Any] = {
    "timeout": DEFAULT_TIMEOUT_SECONDS,
    "max_retries": MAX_RETRY_ATTEMPTS,
    "enable_logging": True,
    "enable_metrics": True,
}

DEFAULT_STATE_CONFIG: Dict[str, Any] = {
    "ttl_seconds": 3600,
    "max_size_bytes": MAX_STATE_SIZE_BYTES,
    "persist_on_complete": True,
}

DEFAULT_WORKFLOW_CONFIG: Dict[str, Any] = {
    "max_steps": MAX_WORKFLOW_STEPS,
    "allow_parallel": True,
    "enable_rollback": True,
    "timeout_seconds": 300,
}
