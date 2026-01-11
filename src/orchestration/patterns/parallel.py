# src/orchestration/patterns/parallel.py
import asyncio
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from typing import Any, Dict, List, Optional, Set

from ..core.exceptions import PatternExecutionError
from ..core.interfaces import IOrchestrationPattern
from ..core.schemas import (
    ExecutionContext,
    TaskExecution,
    TaskStatus,
    WorkflowExecution,
)


class ParallelPattern(IOrchestrationPattern):
    """
    Parallel pattern - executes independent tasks concurrently.
    Tasks without dependencies can run in parallel.
    """

    def __init__(self, max_workers: int = 5):
        self.max_workers = max_workers
        self.name = "parallel"
        self.description = "Execute independent tasks in parallel"
        self.executor = ThreadPoolExecutor(max_workers=max_workers)

    async def execute(
        self, workflow_execution: WorkflowExecution, context: ExecutionContext
    ) -> WorkflowExecution:
        """Execute tasks in parallel where possible"""
        try:
            # Group tasks by dependency level
            task_groups = self._group_by_dependency_level(workflow_execution)

            # Execute groups sequentially, tasks within groups in parallel
            for group in task_groups:
                await self._execute_group_parallel(group, workflow_execution, context)

                # Check if we should continue
                if workflow_execution.status == "failed":
                    break

            return workflow_execution

        except Exception as e:
            raise PatternExecutionError(pattern_type=self.name, error=str(e))
        finally:
            self.executor.shutdown(wait=False)

    async def validate(self, workflow_execution: WorkflowExecution) -> List[str]:
        """Validate parallel execution constraints"""
        errors = []

        # Check for circular dependencies
        if self._has_circular_dependencies(workflow_execution):
            errors.append("Circular dependencies detected")

        # Check for resource conflicts
        resource_conflicts = await self._check_resource_conflicts(workflow_execution)
        if resource_conflicts:
            errors.extend(resource_conflicts)

        return errors

    def _group_by_dependency_level(
        self, workflow_execution: WorkflowExecution
    ) -> List[List[TaskExecution]]:
        """Group tasks by their dependency level (topological sort)"""
        tasks = workflow_execution.task_executions.copy()

        # Build adjacency lists
        graph = {task.task_id: set(task.dependencies) for task in tasks}
        reverse_graph = {task.task_id: set() for task in tasks}

        for task in tasks:
            for dep in task.dependencies:
                reverse_graph[dep].add(task.task_id)

        # Find tasks with no dependencies (level 0)
        current_level = [task for task in tasks if not task.dependencies]

        # Group by levels
        groups = []
        visited = set()

        while current_level:
            # Add current level to groups
            groups.append(current_level.copy())

            # Mark current level as visited
            for task in current_level:
                visited.add(task.task_id)

            # Find next level tasks
            next_level = []
            for task in current_level:
                # For each task that depends on current task
                for dependent in reverse_graph[task.task_id]:
                    # Check if all dependencies are visited
                    dep_task = next((t for t in tasks if t.task_id == dependent), None)
                    if dep_task and all(
                        dep in visited for dep in dep_task.dependencies
                    ):
                        next_level.append(dep_task)

            current_level = list(set(next_level))  # Remove duplicates

        return groups

    async def _execute_group_parallel(
        self,
        task_group: List[TaskExecution],
        workflow_execution: WorkflowExecution,
        context: ExecutionContext,
    ):
        """Execute a group of tasks in parallel"""
        # Filter out already completed tasks
        tasks_to_execute = [
            task
            for task in task_group
            if task.status not in [TaskStatus.COMPLETED, TaskStatus.SKIPPED]
        ]

        if not tasks_to_execute:
            return

        # Create execution tasks
        execution_tasks = []
        for task_execution in tasks_to_execute:
            execution_tasks.append(
                self._execute_single_task_async(
                    task_execution, context, workflow_execution
                )
            )

        # Execute in parallel
        results = await asyncio.gather(*execution_tasks, return_exceptions=True)

        # Process results
        for i, result in enumerate(results):
            task_execution = tasks_to_execute[i]

            if isinstance(result, Exception):
                # Task failed
                task_execution.status = TaskStatus.FAILED
                task_execution.error = str(result)
                task_execution.completed_at = datetime.now()
                task_execution.calculate_duration()
            else:
                # Update task execution with result
                self._update_task_from_result(task_execution, result)

            # Update workflow execution
            self._update_workflow_execution(workflow_execution, task_execution)

    async def _execute_single_task_async(
        self,
        task_execution: TaskExecution,
        context: ExecutionContext,
        workflow_execution: WorkflowExecution,
    ) -> Dict[str, Any]:
        """Execute a single task asynchronously"""
        # Create a copy of context for this task
        task_context = ExecutionContext(
            workflow_execution_id=context.workflow_execution_id,
            current_task_id=task_execution.task_id,
            data=context.data.copy(),
            variables=context.variables.copy(),
            agent_registry=context.agent_registry.copy(),
            state_store=context.state_store,
            logger=context.logger,
        )

        # Check if task should be skipped
        if await self._should_skip_task(task_execution, task_context):
            return {
                "task_id": task_execution.task_id,
                "status": "skipped",
                "success": True,
            }

        # Mark task as running
        task_execution.status = TaskStatus.RUNNING
        task_execution.started_at = datetime.now()

        try:
            # Get the workflow executor
            executor = task_context.data.get("workflow_executor")
            if not executor:
                raise ValueError("Workflow executor not found")

            # Execute task in thread pool (for CPU-bound tasks)
            loop = asyncio.get_event_loop()
            result = await loop.run_in_executor(
                self.executor,
                lambda: asyncio.run(
                    executor.execute_task(task_execution, task_context)
                ),
            )

            return {
                "task_id": task_execution.task_id,
                "status": "completed",
                "success": True,
                "result": result,
                "output": result.get("output", {}),
            }

        except Exception as e:
            return {
                "task_id": task_execution.task_id,
                "status": "failed",
                "success": False,
                "error": str(e),
            }

    async def _should_skip_task(
        self, task_execution: TaskExecution, context: ExecutionContext
    ) -> bool:
        """Check if task should be skipped based on conditions"""
        # Similar to sequential pattern
        from .conditional import ConditionalPattern

        conditional_pattern = ConditionalPattern()

        workflow_definition = context.data.get("workflow_definition")
        if not workflow_definition:
            return False

        task_definition = workflow_definition.get_task(task_execution.task_id)
        if not task_definition or not task_definition.conditions:
            return False

        return not await conditional_pattern.evaluate_conditions(
            task_definition.conditions, context
        )

    def _update_task_from_result(
        self, task_execution: TaskExecution, result: Dict[str, Any]
    ):
        """Update task execution with execution result"""
        task_execution.completed_at = datetime.now()
        task_execution.calculate_duration()

        if result.get("success", False):
            task_execution.status = TaskStatus.COMPLETED
            task_execution.result = result.get("result")
            task_execution.output_data = result.get("output", {})
        else:
            task_execution.status = TaskStatus.FAILED
            task_execution.error = result.get("error", "Unknown error")

    def _update_workflow_execution(
        self, workflow_execution: WorkflowExecution, task_execution: TaskExecution
    ):
        """Update workflow execution with task results"""
        # Similar to sequential pattern
        for i, task in enumerate(workflow_execution.task_executions):
            if task.task_id == task_execution.task_id:
                workflow_execution.task_executions[i] = task_execution
                break

        if task_execution.output_data:
            workflow_execution.context.update(task_execution.output_data)

        workflow_execution.update_status()

    def _has_circular_dependencies(self, workflow_execution: WorkflowExecution) -> bool:
        """Check for circular dependencies"""
        # Similar to sequential pattern implementation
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

    async def _check_resource_conflicts(
        self, workflow_execution: WorkflowExecution
    ) -> List[str]:
        """Check for potential resource conflicts in parallel execution"""
        errors = []

        # Get all tasks that might have resource conflicts
        resource_tasks = [
            task
            for task in workflow_execution.task_executions
            if task.input_data.get("requires_exclusive_access", False)
        ]

        # Check for overlapping resource requirements
        resource_usage = {}
        for task in resource_tasks:
            resources = task.input_data.get("required_resources", [])
            for resource in resources:
                if resource in resource_usage:
                    errors.append(
                        f"Resource conflict: {resource} required by "
                        f"tasks {resource_usage[resource]} and {task.task_id}"
                    )
                else:
                    resource_usage[resource] = task.task_id

        return errors
