# src/orchestration/patterns/sequential.py
import asyncio
from datetime import datetime
from typing import Any, Dict, List, Optional

from ..core.exceptions import PatternExecutionError, TaskExecutionError
from ..core.interfaces import IOrchestrationPattern
from ..core.schemas import (
    ExecutionContext,
    TaskExecution,
    TaskStatus,
    WorkflowExecution,
)


class SequentialPattern(IOrchestrationPattern):
    """
    Sequential pattern - executes tasks one after another.
    Tasks are executed in the order they appear in the workflow.
    """

    def __init__(self, max_concurrent: int = 1):
        self.max_concurrent = max_concurrent
        self.name = "sequential"
        self.description = "Execute tasks sequentially in defined order"

    async def execute(
        self, workflow_execution: WorkflowExecution, context: ExecutionContext
    ) -> WorkflowExecution:
        """Execute tasks sequentially"""
        try:
            # Sort tasks based on dependencies and order
            tasks_to_execute = self._prepare_execution_order(workflow_execution)

            # Execute tasks sequentially
            for task_execution in tasks_to_execute:
                if task_execution.status in [TaskStatus.COMPLETED, TaskStatus.SKIPPED]:
                    continue

                # Update context
                context.current_task_id = task_execution.task_id

                # Execute task
                task_execution = await self._execute_single_task(
                    task_execution, context
                )

                # Update workflow execution
                self._update_workflow_execution(workflow_execution, task_execution)

                # Check for early termination
                if task_execution.status == TaskStatus.FAILED:
                    workflow_execution.status = "failed"
                    workflow_execution.error = f"Task {task_execution.task_id} failed"
                    break

            return workflow_execution

        except Exception as e:
            raise PatternExecutionError(pattern_type=self.name, error=str(e))

    async def validate(self, workflow_execution: WorkflowExecution) -> List[str]:
        """Validate sequential execution constraints"""
        errors = []

        # Check for circular dependencies
        if self._has_circular_dependencies(workflow_execution):
            errors.append("Circular dependencies detected")

        # Check that all dependencies exist
        task_ids = {t.task_id for t in workflow_execution.task_executions}
        for task in workflow_execution.task_executions:
            for dep in task.dependencies:
                if dep not in task_ids:
                    errors.append(
                        f"Task {task.task_id} depends on non-existent task {dep}"
                    )

        return errors

    def _prepare_execution_order(
        self, workflow_execution: WorkflowExecution
    ) -> List[TaskExecution]:
        """Prepare tasks for sequential execution"""
        # Get all tasks
        tasks = workflow_execution.task_executions.copy()

        # Filter out completed tasks
        pending_tasks = [
            t
            for t in tasks
            if t.status not in [TaskStatus.COMPLETED, TaskStatus.SKIPPED]
        ]

        # Sort by dependencies
        sorted_tasks = []
        visited = set()

        def visit(task: TaskExecution):
            if task.task_id in visited:
                return

            # Mark as visited
            visited.add(task.task_id)

            # Visit dependencies first
            for dep_id in task.dependencies:
                dep_task = next((t for t in tasks if t.task_id == dep_id), None)
                if dep_task:
                    visit(dep_task)

            # Add task to sorted list
            sorted_tasks.append(task)

        # Visit all tasks
        for task in pending_tasks:
            visit(task)

        return sorted_tasks

    async def _execute_single_task(
        self, task_execution: TaskExecution, context: ExecutionContext
    ) -> TaskExecution:
        """Execute a single task"""
        try:
            # Check if task should be skipped based on conditions
            if await self._should_skip_task(task_execution, context):
                task_execution.status = TaskStatus.SKIPPED
                task_execution.completed_at = datetime.now()
                task_execution.calculate_duration()
                return task_execution

            # Mark task as running
            task_execution.status = TaskStatus.RUNNING
            task_execution.started_at = datetime.now()

            # Get the workflow executor from context
            executor = context.data.get("workflow_executor")
            if not executor:
                raise TaskExecutionError(
                    task_id=task_execution.task_id,
                    error="Workflow executor not found in context",
                )

            # Execute the task
            result = await executor.execute_task(task_execution, context)

            # Update task execution
            task_execution.completed_at = datetime.now()
            task_execution.calculate_duration()

            if result.get("success", False):
                task_execution.status = TaskStatus.COMPLETED
                task_execution.result = result
                task_execution.output_data = result.get("output", {})
            else:
                task_execution.status = TaskStatus.FAILED
                task_execution.error = result.get("error", "Unknown error")

            return task_execution

        except Exception as e:
            task_execution.status = TaskStatus.FAILED
            task_execution.error = str(e)
            task_execution.completed_at = datetime.now()
            task_execution.calculate_duration()
            return task_execution

    async def _should_skip_task(
        self, task_execution: TaskExecution, context: ExecutionContext
    ) -> bool:
        """Check if task should be skipped based on conditions"""
        # Get task definition from context
        workflow_definition = context.data.get("workflow_definition")
        if not workflow_definition:
            return False

        task_definition = workflow_definition.get_task(task_execution.task_id)
        if not task_definition or not task_definition.conditions:
            return False

        # Evaluate conditions
        from .conditional import ConditionalPattern

        conditional_pattern = ConditionalPattern()

        return not await conditional_pattern.evaluate_conditions(
            task_definition.conditions, context
        )

    def _update_workflow_execution(
        self, workflow_execution: WorkflowExecution, task_execution: TaskExecution
    ):
        """Update workflow execution with task results"""
        # Find and replace the task execution
        for i, task in enumerate(workflow_execution.task_executions):
            if task.task_id == task_execution.task_id:
                workflow_execution.task_executions[i] = task_execution
                break

        # Update workflow context with task output
        if task_execution.output_data:
            workflow_execution.context.update(task_execution.output_data)

        # Update workflow status
        workflow_execution.update_status()

    def _has_circular_dependencies(self, workflow_execution: WorkflowExecution) -> bool:
        """Check for circular dependencies using DFS"""
        tasks = workflow_execution.task_executions
        graph = {task.task_id: task.dependencies for task in tasks}

        visited = set()
        recursion_stack = set()

        def has_cycle(node: str) -> bool:
            if node in recursion_stack:
                return True
            if node in visited:
                return False

            visited.add(node)
            recursion_stack.add(node)

            for neighbor in graph.get(node, []):
                if has_cycle(neighbor):
                    return True

            recursion_stack.remove(node)
            return False

        for task_id in graph:
            if has_cycle(task_id):
                return True

        return False
