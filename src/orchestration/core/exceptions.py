# src/orchestration/core/exceptions.py
"""
Orchestration-specific exceptions.
"""


from typing import List


class OrchestrationError(Exception):
    """Base exception for orchestration errors"""

    pass


class WorkflowNotFoundError(OrchestrationError):
    """Raised when a workflow is not found"""

    def __init__(self, workflow_id: str):
        super().__init__(f"Workflow with ID {workflow_id} not found")


class TaskExecutionError(OrchestrationError):
    """Raised when a task execution fails"""

    def __init__(self, task_id: str, error: str):
        super().__init__(f"Task {task_id} failed: {error}")
        self.task_id = task_id
        self.error = error


class PatternExecutionError(OrchestrationError):
    """Raised when pattern execution fails"""

    def __init__(self, pattern_type: str, error: str):
        super().__init__(f"Pattern {pattern_type} execution failed: {error}")
        self.pattern_type = pattern_type
        self.error = error


class ConflictError(OrchestrationError):
    """Raised when there's a conflict in execution"""

    def __init__(self, resource: str, conflict_type: str):
        super().__init__(f"Conflict on {resource}: {conflict_type}")
        self.resource = resource
        self.conflict_type = conflict_type


class TimeoutError(OrchestrationError):
    """Raised when execution times out"""

    def __init__(self, execution_id: str, timeout: int):
        super().__init__(f"Execution {execution_id} timed out after {timeout}s")


class ValidationError(OrchestrationError):
    """Raised when validation fails"""

    def __init__(self, errors: List[str]):
        super().__init__(f"Validation failed: {errors}")
        self.errors = errors
