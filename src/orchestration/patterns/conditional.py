# src/orchestration/patterns/conditional.py
import asyncio
from datetime import datetime
from typing import Any, Dict, List, Optional, Union

from ..core.exceptions import PatternExecutionError
from ..core.interfaces import IOrchestrationPattern
from ..core.schemas import (
    Condition,
    ConditionOperator,
    ExecutionContext,
    TaskExecution,
    TaskStatus,
    WorkflowExecution,
)


class ConditionalPattern(IOrchestrationPattern):
    """
    Conditional pattern - executes tasks based on conditions.
    Supports branching, looping, and conditional execution.
    """

    def __init__(self):
        self.name = "conditional"
        self.description = "Execute tasks based on conditions and branching logic"

    async def execute(
        self, workflow_execution: WorkflowExecution, context: ExecutionContext
    ) -> WorkflowExecution:
        """Execute tasks conditionally based on context"""
        try:
            # Build execution graph
            execution_graph = self._build_execution_graph(workflow_execution)

            # Start from entry points
            entry_points = [
                t for t in workflow_execution.task_executions if not t.dependencies
            ]

            # Execute using BFS with conditional evaluation
            visited = set()
            queue = entry_points.copy()

            while queue:
                current_task = queue.pop(0)

                if current_task.task_id in visited:
                    continue

                visited.add(current_task.task_id)

                # Skip if already completed
                if current_task.status in [TaskStatus.COMPLETED, TaskStatus.SKIPPED]:
                    continue

                # Evaluate if task should execute
                should_execute = await self._evaluate_task_conditions(
                    current_task, workflow_execution, context
                )

                if should_execute:
                    # Execute the task
                    task_result = await self._execute_conditional_task(
                        current_task, context
                    )

                    # Update workflow execution
                    self._update_workflow_execution(
                        workflow_execution, current_task, task_result
                    )

                    # Get next tasks based on result
                    next_tasks = self._get_next_tasks(
                        current_task, task_result, execution_graph, workflow_execution
                    )

                    # Add next tasks to queue
                    for next_task in next_tasks:
                        if next_task.task_id not in visited:
                            queue.append(next_task)

                else:
                    # Skip task
                    current_task.status = TaskStatus.SKIPPED
                    current_task.completed_at = datetime.now()
                    current_task.calculate_duration()

                    # Continue with default next tasks
                    next_tasks = [
                        t
                        for t in workflow_execution.task_executions
                        if current_task.task_id in t.dependencies
                    ]

                    for next_task in next_tasks:
                        if next_task.task_id not in visited:
                            queue.append(next_task)

            return workflow_execution

        except Exception as e:
            raise PatternExecutionError(pattern_type=self.name, error=str(e))

    async def validate(self, workflow_execution: WorkflowExecution) -> List[str]:
        """Validate conditional execution logic"""
        errors = []

        # Check for unreachable tasks
        unreachable = self._find_unreachable_tasks(workflow_execution)
        if unreachable:
            errors.append(f"Unreachable tasks detected: {unreachable}")

        # Validate condition expressions
        condition_errors = await self._validate_conditions(workflow_execution)
        if condition_errors:
            errors.extend(condition_errors)

        # Check for infinite loops
        if self._has_infinite_loop(workflow_execution):
            errors.append("Potential infinite loop detected")

        return errors

    def _build_execution_graph(
        self, workflow_execution: WorkflowExecution
    ) -> Dict[str, List[str]]:
        """Build graph of task dependencies"""
        graph = {}

        for task in workflow_execution.task_executions:
            graph[task.task_id] = []

            # Find tasks that depend on this task
            for other_task in workflow_execution.task_executions:
                if task.task_id in other_task.dependencies:
                    graph[task.task_id].append(other_task.task_id)

        return graph

    async def _evaluate_task_conditions(
        self,
        task_execution: TaskExecution,
        workflow_execution: WorkflowExecution,
        context: ExecutionContext,
    ) -> bool:
        """Evaluate all conditions for a task"""
        # Get task definition
        workflow_definition = context.data.get("workflow_definition")
        if not workflow_definition:
            return True  # No conditions to evaluate

        task_definition = workflow_definition.get_task(task_execution.task_id)
        if not task_definition or not task_definition.conditions:
            return True  # No conditions specified

        # Evaluate all conditions
        return await self.evaluate_conditions(task_definition.conditions, context)

    async def evaluate_conditions(
        self, conditions: List[Condition], context: ExecutionContext
    ) -> bool:
        """Evaluate a list of conditions"""
        if not conditions:
            return True

        results = []
        for condition in conditions:
            result = await self._evaluate_single_condition(condition, context)
            results.append(result)

        # All conditions must be true (AND logic)
        return all(results)

    async def _evaluate_single_condition(
        self, condition: Condition, context: ExecutionContext
    ) -> bool:
        """Evaluate a single condition"""
        # Get the value to compare
        if condition.comparison_type == "context":
            # Get value from context
            value = context.get_variable(condition.field)
        elif condition.comparison_type == "result":
            # Get value from previous task result
            # This would require accessing specific task results
            value = None  # Implementation depends on data structure
        else:
            # Direct value comparison
            value = condition.value

        # Get comparison value
        comparison_value = condition.value

        # Perform comparison based on operator
        try:
            if condition.operator == ConditionOperator.EQUALS:
                return value == comparison_value
            elif condition.operator == ConditionOperator.NOT_EQUALS:
                return value != comparison_value
            elif condition.operator == ConditionOperator.GREATER_THAN:
                return value > comparison_value
            elif condition.operator == ConditionOperator.LESS_THAN:
                return value < comparison_value
            elif condition.operator == ConditionOperator.CONTAINS:
                return comparison_value in value if value else False
            elif condition.operator == ConditionOperator.NOT_CONTAINS:
                return comparison_value not in value if value else True
            elif condition.operator == ConditionOperator.EXISTS:
                return value is not None
            elif condition.operator == ConditionOperator.NOT_EXISTS:
                return value is None
            else:
                return False
        except (TypeError, ValueError):
            return False

    async def _execute_conditional_task(
        self, task_execution: TaskExecution, context: ExecutionContext
    ) -> Dict[str, Any]:
        """Execute a single task in conditional workflow"""
        # Similar to sequential pattern execution
        task_execution.status = TaskStatus.RUNNING
        task_execution.started_at = datetime.now()

        try:
            executor = context.data.get("workflow_executor")
            if not executor:
                raise ValueError("Workflow executor not found")

            result = await executor.execute_task(task_execution, context)

            task_execution.completed_at = datetime.now()
            task_execution.calculate_duration()

            if result.get("success", False):
                task_execution.status = TaskStatus.COMPLETED
                task_execution.result = result
                task_execution.output_data = result.get("output", {})
            else:
                task_execution.status = TaskStatus.FAILED
                task_execution.error = result.get("error", "Unknown error")

            return {
                "success": task_execution.status == TaskStatus.COMPLETED,
                "output": task_execution.output_data,
                "error": task_execution.error,
            }

        except Exception as e:
            task_execution.status = TaskStatus.FAILED
            task_execution.error = str(e)
            task_execution.completed_at = datetime.now()
            task_execution.calculate_duration()

            return {"success": False, "error": str(e)}

    def _get_next_tasks(
        self,
        current_task: TaskExecution,
        task_result: Dict[str, Any],
        execution_graph: Dict[str, List[str]],
        workflow_execution: WorkflowExecution,
    ) -> List[TaskExecution]:
        """Determine which tasks to execute next"""
        next_task_ids = execution_graph.get(current_task.task_id, [])

        # Get task definition to check for conditional branching
        workflow_definition = workflow_execution.context.get("workflow_definition")
        if workflow_definition:
            task_definition = workflow_definition.get_task(current_task.task_id)

            if task_definition:
                # Check for conditional next steps
                if task_result.get("success", False) and task_definition.on_success:
                    next_task_ids = task_definition.on_success
                elif (
                    not task_result.get("success", False) and task_definition.on_failure
                ):
                    next_task_ids = task_definition.on_failure

        # Get task executions for the next task IDs
        next_tasks = []
        for task_id in next_task_ids:
            task = next(
                (t for t in workflow_execution.task_executions if t.task_id == task_id),
                None,
            )
            if task:
                next_tasks.append(task)

        return next_tasks

    def _update_workflow_execution(
        self,
        workflow_execution: WorkflowExecution,
        task_execution: TaskExecution,
        task_result: Dict[str, Any],
    ):
        """Update workflow execution with task results"""
        for i, task in enumerate(workflow_execution.task_executions):
            if task.task_id == task_execution.task_id:
                workflow_execution.task_executions[i] = task_execution
                break

        if task_execution.output_data:
            workflow_execution.context.update(task_execution.output_data)

        workflow_execution.update_status()

    def _find_unreachable_tasks(
        self, workflow_execution: WorkflowExecution
    ) -> List[str]:
        """Find tasks that cannot be reached from any entry point"""
        # Build reverse graph
        reverse_graph = {}
        for task in workflow_execution.task_executions:
            for dep in task.dependencies:
                if dep not in reverse_graph:
                    reverse_graph[dep] = []
                reverse_graph[dep].append(task.task_id)

        # Find entry points (tasks with no dependencies)
        entry_points = [
            task.task_id
            for task in workflow_execution.task_executions
            if not task.dependencies
        ]

        # BFS from entry points
        visited = set()
        queue = entry_points.copy()

        while queue:
            current = queue.pop(0)
            if current in visited:
                continue

            visited.add(current)

            # Add tasks that depend on current
            if current in reverse_graph:
                queue.extend(reverse_graph[current])

        # Find unreachable tasks
        all_tasks = {task.task_id for task in workflow_execution.task_executions}
        unreachable = all_tasks - visited

        return list(unreachable)

    async def _validate_conditions(
        self, workflow_execution: WorkflowExecution
    ) -> List[str]:
        """Validate condition expressions"""
        errors = []

        # Get workflow definition from context
        workflow_definition = workflow_execution.context.get("workflow_definition")
        if not workflow_definition:
            return errors

        for task_def in workflow_definition.tasks:
            for condition in task_def.conditions:
                # Validate field exists in context schema
                # This would require a context schema definition
                pass

        return errors

    def _has_infinite_loop(self, workflow_execution: WorkflowExecution) -> bool:
        """Check for potential infinite loops"""
        # Check for cycles in the execution graph
        graph = {}
        for task in workflow_execution.task_executions:
            graph[task.task_id] = []

            # Get next tasks from on_success and on_failure
            workflow_definition = workflow_execution.context.get("workflow_definition")
            if workflow_definition:
                task_def = workflow_definition.get_task(task.task_id)
                if task_def:
                    graph[task.task_id].extend(task_def.on_success)
                    graph[task.task_id].extend(task_def.on_failure)

            # Also add normal dependencies
            for other_task in workflow_execution.task_executions:
                if task.task_id in other_task.dependencies:
                    graph[task.task_id].append(other_task.task_id)

        # Check for cycles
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
