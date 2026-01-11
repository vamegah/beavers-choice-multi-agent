# src/orchestration/patterns/composite.py
import asyncio
from typing import Any, Dict, List, Optional

from ..core.exceptions import PatternExecutionError
from ..core.interfaces import IOrchestrationPattern
from ..core.schemas import ExecutionContext, TaskExecution, WorkflowExecution
from .conditional import ConditionalPattern
from .parallel import ParallelPattern
from .sequential import SequentialPattern


class CompositePattern(IOrchestrationPattern):
    """
    Composite pattern - combines multiple patterns.
    Allows hierarchical workflow execution with different patterns at different levels.
    """

    def __init__(self):
        self.name = "composite"
        self.description = "Composite pattern combining multiple execution strategies"
        self.patterns = {
            "sequential": SequentialPattern(),
            "parallel": ParallelPattern(),
            "conditional": ConditionalPattern(),
        }

    async def execute(
        self, workflow_execution: WorkflowExecution, context: ExecutionContext
    ) -> WorkflowExecution:
        """Execute composite workflow with hierarchical patterns"""
        try:
            # Get pattern configuration from workflow metadata
            pattern_config = workflow_execution.metadata.get(
                "pattern_config", self._get_default_config()
            )

            # Build hierarchical execution plan
            execution_plan = await self._build_execution_plan(
                workflow_execution, pattern_config
            )

            # Execute according to plan
            result = await self._execute_hierarchical(
                execution_plan, workflow_execution, context
            )

            return workflow_execution

        except Exception as e:
            raise PatternExecutionError(pattern_type=self.name, error=str(e))

    async def validate(self, workflow_execution: WorkflowExecution) -> List[str]:
        """Validate composite workflow structure"""
        errors = []

        # Get pattern configuration
        pattern_config = workflow_execution.metadata.get("pattern_config")
        if not pattern_config:
            errors.append("Pattern configuration not found in metadata")
            return errors

        # Validate each sub-workflow
        for sub_workflow_id, sub_config in pattern_config.get(
            "sub_workflows", {}
        ).items():
            sub_workflow = self._extract_sub_workflow(
                workflow_execution, sub_workflow_id
            )

            if sub_workflow:
                # Validate with appropriate pattern
                pattern_name = sub_config.get("pattern", "sequential")
                pattern = self.patterns.get(pattern_name)

                if pattern:
                    sub_errors = await pattern.validate(sub_workflow)
                    errors.extend(
                        [
                            f"Sub-workflow {sub_workflow_id}: {error}"
                            for error in sub_errors
                        ]
                    )
                else:
                    errors.append(
                        f"Unknown pattern '{pattern_name}' for sub-workflow {sub_workflow_id}"
                    )

        # Validate overall structure
        structure_errors = self._validate_structure(pattern_config)
        errors.extend(structure_errors)

        return errors

    def _get_default_config(self) -> Dict[str, Any]:
        """Get default composite pattern configuration"""
        return {
            "root_pattern": "sequential",
            "sub_workflows": {},
            "coordination": {
                "max_concurrent": 3,
                "timeout": 3600,
                "retry_policy": {"max_retries": 3, "backoff_factor": 2},
            },
        }

    async def _build_execution_plan(
        self, workflow_execution: WorkflowExecution, pattern_config: Dict[str, Any]
    ) -> Dict[str, Any]:
        """Build hierarchical execution plan"""
        plan = {
            "root": {
                "pattern": pattern_config.get("root_pattern", "sequential"),
                "tasks": workflow_execution.task_executions,
                "sub_workflows": {},
            }
        }

        # Add sub-workflows to plan
        for sub_id, sub_config in pattern_config.get("sub_workflows", {}).items():
            sub_tasks = self._extract_sub_tasks(
                workflow_execution, sub_config.get("task_ids", [])
            )

            if sub_tasks:
                sub_workflow = WorkflowExecution(
                    execution_id=f"{workflow_execution.execution_id}_{sub_id}",
                    workflow_id=f"{workflow_execution.workflow_id}_{sub_id}",
                    workflow_name=f"{workflow_execution.workflow_name} - {sub_id}",
                    task_executions=sub_tasks,
                    context=workflow_execution.context.copy(),
                    metadata=sub_config,
                )

                plan["root"]["sub_workflows"][sub_id] = {
                    "pattern": sub_config.get("pattern", "sequential"),
                    "workflow": sub_workflow,
                    "dependencies": sub_config.get("dependencies", []),
                    "trigger": sub_config.get("trigger", "auto"),
                }

        return plan

    async def _execute_hierarchical(
        self,
        execution_plan: Dict[str, Any],
        workflow_execution: WorkflowExecution,
        context: ExecutionContext,
    ) -> Dict[str, Any]:
        """Execute hierarchical workflow"""
        root_plan = execution_plan["root"]

        # Execute root pattern
        root_pattern = self.patterns.get(root_plan["pattern"])
        if not root_pattern:
            raise PatternExecutionError(
                pattern_type="composite",
                error=f"Unknown root pattern: {root_plan['pattern']}",
            )

        # Create modified workflow execution for root
        root_execution = workflow_execution.copy()
        root_execution.task_executions = root_plan["tasks"]

        # Execute sub-workflows as they are triggered
        sub_results = {}
        for sub_id, sub_config in root_plan["sub_workflows"].items():
            if sub_config["trigger"] == "auto":
                # Execute sub-workflow
                sub_result = await self._execute_sub_workflow(sub_config, context)
                sub_results[sub_id] = sub_result

        # Execute root workflow
        root_result = await root_pattern.execute(root_execution, context)

        # Update main workflow execution with root results
        self._merge_execution_results(workflow_execution, root_execution)

        # Update with sub-workflow results
        for sub_id, sub_result in sub_results.items():
            if sub_result:
                workflow_execution.context[f"sub_{sub_id}_result"] = sub_result

        return {"root": root_result, "sub_workflows": sub_results}

    async def _execute_sub_workflow(
        self, sub_config: Dict[str, Any], context: ExecutionContext
    ) -> Optional[WorkflowExecution]:
        """Execute a sub-workflow"""
        sub_workflow = sub_config["workflow"]
        pattern_name = sub_config["pattern"]

        pattern = self.patterns.get(pattern_name)
        if not pattern:
            return None

        # Create new context for sub-workflow
        sub_context = ExecutionContext(
            workflow_execution_id=sub_workflow.execution_id,
            data=context.data.copy(),
            variables=context.variables.copy(),
            agent_registry=context.agent_registry,
            state_store=context.state_store,
            logger=context.logger,
        )

        # Execute sub-workflow
        try:
            result = await pattern.execute(sub_workflow, sub_context)
            return result
        except Exception as e:
            if context.logger:
                context.logger.error(f"Sub-workflow execution failed: {e}")
            return None

    def _extract_sub_workflow(
        self, workflow_execution: WorkflowExecution, sub_workflow_id: str
    ) -> Optional[WorkflowExecution]:
        """Extract sub-workflow from main workflow"""
        # Check metadata for sub-workflow definition
        sub_config = (
            workflow_execution.metadata.get("pattern_config", {})
            .get("sub_workflows", {})
            .get(sub_workflow_id)
        )

        if not sub_config:
            return None

        # Extract tasks for this sub-workflow
        task_ids = sub_config.get("task_ids", [])
        sub_tasks = [
            task
            for task in workflow_execution.task_executions
            if task.task_id in task_ids
        ]

        if not sub_tasks:
            return None

        return WorkflowExecution(
            execution_id=f"{workflow_execution.execution_id}_{sub_workflow_id}",
            workflow_id=f"{workflow_execution.workflow_id}_{sub_workflow_id}",
            workflow_name=f"{workflow_execution.workflow_name} - {sub_workflow_id}",
            task_executions=sub_tasks,
            context=workflow_execution.context.copy(),
            metadata=sub_config,
        )

    def _extract_sub_tasks(
        self, workflow_execution: WorkflowExecution, task_ids: List[str]
    ) -> List[TaskExecution]:
        """Extract tasks for a sub-workflow"""
        return [
            task
            for task in workflow_execution.task_executions
            if task.task_id in task_ids
        ]

    def _merge_execution_results(
        self, main_execution: WorkflowExecution, sub_execution: WorkflowExecution
    ):
        """Merge execution results from sub-workflow into main workflow"""
        # Update task executions
        for sub_task in sub_execution.task_executions:
            for i, main_task in enumerate(main_execution.task_executions):
                if main_task.task_id == sub_task.task_id:
                    main_execution.task_executions[i] = sub_task
                    break

        # Merge context
        main_execution.context.update(sub_execution.context)

        # Update status
        main_execution.update_status()

    def _validate_structure(self, pattern_config: Dict[str, Any]) -> List[str]:
        """Validate composite structure"""
        errors = []

        # Check for duplicate task IDs in sub-workflows
        all_task_ids = set()
        duplicate_tasks = set()

        for sub_id, sub_config in pattern_config.get("sub_workflows", {}).items():
            task_ids = set(sub_config.get("task_ids", []))

            # Check for duplicates within this sub-workflow
            if len(task_ids) != len(sub_config.get("task_ids", [])):
                errors.append(f"Duplicate task IDs in sub-workflow {sub_id}")

            # Check for duplicates across sub-workflows
            duplicates = all_task_ids.intersection(task_ids)
            if duplicates:
                duplicate_tasks.update(duplicates)

            all_task_ids.update(task_ids)

        if duplicate_tasks:
            errors.append(
                f"Tasks assigned to multiple sub-workflows: {duplicate_tasks}"
            )

        # Check for valid pattern names
        valid_patterns = set(self.patterns.keys())

        root_pattern = pattern_config.get("root_pattern")
        if root_pattern and root_pattern not in valid_patterns:
            errors.append(f"Invalid root pattern: {root_pattern}")

        for sub_id, sub_config in pattern_config.get("sub_workflows", {}).items():
            pattern = sub_config.get("pattern")
            if pattern and pattern not in valid_patterns:
                errors.append(f"Invalid pattern for sub-workflow {sub_id}: {pattern}")

        return errors
