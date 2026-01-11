# src/core/exceptions.py
"""
Core exceptions for the multi-agent system
"""


class MultiAgentError(Exception):
    """Base exception for all multi-agent system errors"""

    def __init__(self, message: str, code: str = "MULTI_AGENT_ERROR"):
        self.message = message
        self.code = code
        super().__init__(message)


class AgentError(MultiAgentError):
    """Base exception for agent-related errors"""

    def __init__(self, message: str, agent_id: str = None, code: str = "AGENT_ERROR"):
        self.agent_id = agent_id
        super().__init__(message, code)


class APIException(MultiAgentError):
    """Base exception for API-related errors"""

    def __init__(self, message: str, code: str = "API_EXCEPTION"):
        super().__init__(message, code)


class AgentNotFoundError(AgentError):
    """Raised when an agent is not found"""

    def __init__(self, agent_id: str, role: str = None):
        message = f"Agent {agent_id} not found"
        if role:
            message = f"Agent with role {role} not found"
        super().__init__(message, agent_id, "AGENT_NOT_FOUND")


class AgentBusyError(AgentError):
    """Raised when an agent is busy"""

    def __init__(self, agent_id: str):
        super().__init__(f"Agent {agent_id} is busy", agent_id, "AGENT_BUSY")


class AgentTimeoutError(AgentError):
    """Raised when an agent times out"""

    def __init__(self, agent_id: str, timeout_seconds: int):
        super().__init__(
            f"Agent {agent_id} timed out after {timeout_seconds} seconds",
            agent_id,
            "AGENT_TIMEOUT",
        )


class StateError(MultiAgentError):
    """Base exception for state-related errors"""

    def __init__(self, message: str, state_key: str = None, code: str = "STATE_ERROR"):
        self.state_key = state_key
        super().__init__(message, code)


class StateConflictError(StateError):
    """Raised when there's a state conflict"""

    def __init__(self, state_key: str, conflicting_agents: list):
        super().__init__(
            f"State conflict for {state_key} with agents: {conflicting_agents}",
            state_key,
            "STATE_CONFLICT",
        )


class StateNotFoundError(StateError):
    """Raised when state is not found"""

    def __init__(self, state_key: str):
        super().__init__(f"State {state_key} not found", state_key, "STATE_NOT_FOUND")


class WorkflowError(MultiAgentError):
    """Base exception for workflow-related errors"""

    def __init__(
        self, message: str, workflow_id: str = None, code: str = "WORKFLOW_ERROR"
    ):
        self.workflow_id = workflow_id
        super().__init__(message, code)


class WorkflowNotFoundError(WorkflowError):
    """Raised when workflow is not found"""

    def __init__(self, workflow_id: str):
        super().__init__(
            f"Workflow {workflow_id} not found", workflow_id, "WORKFLOW_NOT_FOUND"
        )


class WorkflowTimeoutError(WorkflowError):
    """Raised when workflow times out"""

    def __init__(self, workflow_id: str, timeout_seconds: int):
        super().__init__(
            f"Workflow {workflow_id} timed out after {timeout_seconds} seconds",
            workflow_id,
            "WORKFLOW_TIMEOUT",
        )


class RoutingError(MultiAgentError):
    """Base exception for routing-related errors"""

    def __init__(self, message: str, code: str = "ROUTING_ERROR"):
        super().__init__(message, code)


class OrchestrationError(MultiAgentError):
    """Base exception for orchestration-related errors"""

    def __init__(
        self, message: str, workflow_id: str = None, code: str = "ORCHESTRATION_ERROR"
    ):
        self.workflow_id = workflow_id
        super().__init__(message, code)


class NoSuitableAgentError(RoutingError):
    """Raised when no suitable agent is found"""

    def __init__(self, message_content: str, required_capabilities: list = None):
        message = f"No suitable agent found for message: {message_content[:50]}..."
        if required_capabilities:
            message += f" Required capabilities: {required_capabilities}"
        super().__init__(message, "NO_SUITABLE_AGENT")


class ValidationError(MultiAgentError):
    """Raised when input validation fails"""

    def __init__(self, message: str, field: str = None, code: str = "VALIDATION_ERROR"):
        self.field = field
        super().__init__(message, code)


class ConfigurationError(MultiAgentError):
    """Raised when there's a configuration error"""

    def __init__(
        self, message: str, config_key: str = None, code: str = "CONFIGURATION_ERROR"
    ):
        self.config_key = config_key
        super().__init__(message, code)


class ExternalServiceError(MultiAgentError):
    """Raised when an external service fails"""

    def __init__(
        self, message: str, service_name: str, code: str = "EXTERNAL_SERVICE_ERROR"
    ):
        self.service_name = service_name
        super().__init__(message, code)


class LLMError(ExternalServiceError):
    """Raised when LLM service fails"""

    def __init__(self, message: str, code: str = "LLM_ERROR"):
        super().__init__(message, "LLM", code)


class RateLimitError(LLMError):
    """Raised when rate limit is exceeded"""

    def __init__(self, message: str = "Rate limit exceeded", retry_after: int = None):
        super().__init__(message, "RATE_LIMIT_ERROR")
        self.retry_after = retry_after


class RetryExhaustedError(MultiAgentError):
    """Raised when retry attempts are exhausted"""

    def __init__(self, operation: str, attempts: int, last_error: Exception):
        super().__init__(
            f"Retry exhausted for {operation} after {attempts} attempts. Last error: {last_error}",
            "RETRY_EXHAUSTED",
        )


# Error handler utility
def handle_error(error: Exception, logger, context: dict = None) -> dict:
    """Handle and log errors consistently"""
    error_data = {
        "error_code": getattr(error, "code", "UNKNOWN_ERROR"),
        "error_message": str(error),
        "error_type": error.__class__.__name__,
        "context": context or {},
    }

    if isinstance(error, MultiAgentError):
        # Add specific error attributes
        for attr in ["agent_id", "state_key", "workflow_id", "field", "service_name"]:
            if hasattr(error, attr) and getattr(error, attr):
                error_data[attr] = getattr(error, attr)

    # Log error
    logger.error("Error occurred", **error_data)

    return error_data


class StateStoreError(Exception):
    """Base exception for state store errors"""

    pass


class LockError(Exception):
    """Base exception for lock errors"""

    pass


class LockTimeoutError(LockError):
    """Exception raised when lock acquisition times out"""

    pass


class LockAcquisitionError(LockError):
    """Exception raised when lock cannot be acquired"""

    pass


class StateManagerError(Exception):
    """Base exception for state manager errors"""

    pass


class SessionError(Exception):
    """Base exception for session errors"""

    pass


class ConversationError(Exception):
    """Base exception for conversation errors"""

    pass


class ConflictError(Exception):
    """Base exception for conflict errors"""

    pass


class ConsistencyError(Exception):
    """Base exception for consistency errors"""

    pass


class BackupError(Exception):
    """Base exception for backup errors"""

    pass


class RestoreError(BackupError):
    """Exception raised when restore fails"""

    pass


class SnapshotError(Exception):
    """Base exception for snapshot errors"""

    pass


class RepositoryError(Exception):
    """Base exception for repository errors"""

    pass


class DatabaseError(Exception):
    """Base exception for database errors"""

    pass


class RepositoryError(Exception):
    """Base exception for repository errors"""

    pass


class NotFoundError(RepositoryError):
    """Exception raised when entity is not found"""

    pass


class ValidationError(RepositoryError):
    """Exception raised for validation errors"""

    pass


class LogisticsError(Exception):
    """Base exception for logistics operations"""

    pass


class CarrierNotAvailableError(LogisticsError):
    """Exception raised when carrier is not available"""

    pass


class InsufficientCapacityError(LogisticsError):
    """Exception raised when there's insufficient capacity"""

    pass


class RouteNotFoundError(LogisticsError):
    """Exception raised when route is not found"""

    pass


class RateLimitError(Exception):
    """Exception raised when rate limit is exceeded"""

    pass


class APIError(Exception):
    """Base exception for API errors"""

    pass


class CircuitBreakerOpenError(Exception):
    """Exception raised when circuit breaker is open"""

    pass


class CalculationError(Exception):
    """Base exception for calculation errors"""

    pass


class RAGError(Exception):
    """Base exception for RAG-related errors"""

    pass


class EmbeddingError(RAGError):
    """Exception raised for embedding-related errors"""

    def __init__(self, message: str):
        super().__init__(message)


class FormatError(ValidationError):
    """Raised when input format is incorrect"""

    def __init__(self, message: str, field: str = None):
        super().__init__(message, field, "FORMAT_ERROR")


class AgentException(MultiAgentError):
    """Exception raised for general agent errors"""

    def __init__(self, message: str, agent_id: str = None):
        super().__init__(message, "AGENT_EXCEPTION")
        self.agent_id = agent_id


class AuthenticationException(MultiAgentError):
    """Exception raised for authentication failures"""

    def __init__(self, message: str = "Authentication failed"):
        super().__init__(message, "AUTHENTICATION_ERROR")


class RateLimitException(MultiAgentError):
    """Exception raised when rate limit is exceeded"""

    def __init__(self, message: str = "Rate limit exceeded", retry_after: int = None):
        super().__init__(message, "RATE_LIMIT_EXCEEDED")
        self.retry_after = retry_after


class ValidationException(MultiAgentError):
    """Exception raised for validation errors"""

    def __init__(self, message: str, field: str = None):
        super().__init__(message, "VALIDATION_EXCEPTION")
        self.field = field


class NotFoundException(MultiAgentError):
    """Exception raised when a resource is not found"""

    def __init__(self, message: str, resource_id: str = None):
        super().__init__(message, "NOT_FOUND")
        self.resource_id = resource_id


class PricingError(MultiAgentError):
    """Exception raised for pricing-related errors"""

    def __init__(self, message: str):
        super().__init__(message, "PRICING_ERROR")


class SynthesisError(RAGError):
    """Exception raised for synthesis-related errors"""

    def __init__(self, message: str):
        super().__init__(message)


class KnowledgeError(RAGError):
    """Exception raised for knowledge-related errors"""

    def __init__(self, message: str):
        super().__init__(message)


class RetrievalError(RAGError):
    """Exception raised for retrieval-related errors"""

    def __init__(self, message: str):
        super().__init__(message)


class VectorStoreError(RAGError):
    """Exception raised for vector store-related errors"""

    def __init__(self, message: str):
        super().__init__(message)


class CacheError(MultiAgentError):
    """Exception raised for cache-related errors"""

    def __init__(self, message: str):
        super().__init__(message, "CACHE_ERROR")


# Additional RAG-related exceptions
class IndexManagerError(RAGError):
    """Exception raised for index management errors"""

    def __init__(self, message: str):
        super().__init__(message)


# Note: Can't use 'IndexError' as it conflicts with Python built-in
# Import as IndexManagerError instead in rag/store/index_manager.py


class QueryProcessingError(MultiAgentError):
    """Exception raised for query processing errors"""

    def __init__(self, message: str):
        super().__init__(message, "QUERY_PROCESSING_ERROR")
