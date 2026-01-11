# src/orchestration/manager/workflow_manager.py
import asyncio
import logging
from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional
from uuid import uuid4

from src.state_management.store.state_store import StateStore

from ..core.exceptions import OrchestrationError, ValidationError, WorkflowNotFoundError
from ..core.schemas import (
    TaskStatus,
    WorkflowDefinition,
    WorkflowExecution,
    WorkflowStatus,
)


class WorkflowManager:
    """
    Manages workflow definitions, templates, and lifecycle.
    """

    def __init__(
        self,
        state_store: Optional[StateStore] = None,
        logger: Optional[logging.Logger] = None,
    ):
        self.state_store = state_store
        self.logger = logger or logging.getLogger(__name__)

        # Workflow templates and definitions
        self.workflow_templates: Dict[str, WorkflowDefinition] = {}
        self.workflow_instances: Dict[str, WorkflowExecution] = {}

        # Statistics
        self.stats = {
            "total_executions": 0,
            "successful_executions": 0,
            "failed_executions": 0,
            "active_executions": 0,
        }

        # Cleanup task
        self.cleanup_task = None

        self.logger.info("WorkflowManager initialized")

    async def create_workflow_template(
        self,
        name: str,
        tasks: List[Dict[str, Any]],
        description: str = None,
        version: str = "1.0.0",
        metadata: Dict[str, Any] = None,
    ) -> WorkflowDefinition:
        """Create a new workflow template"""
        try:
            # Convert task dictionaries to TaskDefinition objects
            from ..core.schemas import TaskDefinition

            task_definitions = []
            for task_data in tasks:
                task_def = TaskDefinition(**task_data)
                task_definitions.append(task_def)

            # Create workflow definition
            workflow_def = WorkflowDefinition(
                workflow_id=str(uuid4()),
                name=name,
                version=version,
                description=description,
                tasks=task_definitions,
                metadata=metadata or {},
            )

            # Validate dependencies
            validation_errors = workflow_def.validate_dependencies()
            if validation_errors:
                raise ValidationError(validation_errors)

            # Store template
            self.workflow_templates[workflow_def.workflow_id] = workflow_def

            # Save to state store if available
            if self.state_store:
                await self.state_store.save_workflow_definition(
                    workflow_def.model_dump()
                )

            self.logger.info(
                f"Created workflow template: {name} ({workflow_def.workflow_id})"
            )

            return workflow_def

        except Exception as e:
            self.logger.error(f"Failed to create workflow template: {e}")
            raise OrchestrationError(f"Template creation failed: {str(e)}")

    async def get_workflow_template(
        self, template_id: str
    ) -> Optional[WorkflowDefinition]:
        """Get workflow template by ID"""
        # Check memory
        if template_id in self.workflow_templates:
            return self.workflow_templates[template_id]

        # Check state store
        if self.state_store:
            template_data = await self.state_store.get_workflow_definition(template_id)
            if template_data:
                return WorkflowDefinition(**template_data)

        return None

    async def update_workflow_template(
        self, template_id: str, updates: Dict[str, Any]
    ) -> Optional[WorkflowDefinition]:
        """Update workflow template"""
        template = await self.get_workflow_template(template_id)
        if not template:
            return None

        # Apply updates
        for key, value in updates.items():
            if hasattr(template, key):
                setattr(template, key, value)

        template.updated_at = datetime.now()

        # Validate
        validation_errors = template.validate_dependencies()
        if validation_errors:
            raise ValidationError(validation_errors)

        # Update storage
        self.workflow_templates[template_id] = template

        if self.state_store:
            await self.state_store.save_workflow_definition(template.model_dump())

        self.logger.info(f"Updated workflow template: {template_id}")

        return template

    async def delete_workflow_template(
        self, template_id: str, force: bool = False
    ) -> bool:
        """Delete workflow template"""
        # Check if template exists
        template = await self.get_workflow_template(template_id)
        if not template:
            return False

        # Check if template is in use (optional)
        if not force:
            # Check for active instances
            active_instances = [
                inst
                for inst in self.workflow_instances.values()
                if inst.workflow_id == template_id
                and inst.status == WorkflowStatus.RUNNING
            ]

            if active_instances:
                self.logger.warning(
                    f"Cannot delete template {template_id}: "
                    f"{len(active_instances)} active instances"
                )
                return False

        # Delete from memory
        if template_id in self.workflow_templates:
            del self.workflow_templates[template_id]

        # Delete from state store
        if self.state_store:
            await self.state_store.delete_workflow_definition(template_id)

        self.logger.info(f"Deleted workflow template: {template_id}")

        return True

    async def instantiate_workflow(
        self,
        template_id: str,
        input_data: Dict[str, Any] = None,
        overrides: Dict[str, Any] = None,
    ) -> Optional[WorkflowExecution]:
        """Create workflow instance from template"""
        template = await self.get_workflow_template(template_id)
        if not template:
            return None

        try:
            # Create execution
            execution = WorkflowExecution(
                execution_id=str(uuid4()),
                workflow_id=template_id,
                workflow_name=template.name,
                input_data=input_data or {},
                context={
                    "template_version": template.version,
                    "instantiated_at": datetime.now().isoformat(),
                    "overrides": overrides or {},
                },
                metadata={
                    "template_id": template_id,
                    "template_name": template.name,
                    "template_version": template.version,
                    **template.metadata,
                },
            )

            # Apply overrides if any
            if overrides:
                self._apply_overrides(execution, overrides)

            # Store instance
            self.workflow_instances[execution.execution_id] = execution

            # Update stats
            self.stats["total_executions"] += 1
            self.stats["active_executions"] += 1

            self.logger.info(
                f"Instantiated workflow: {execution.execution_id} "
                f"from template: {template_id}"
            )

            return execution

        except Exception as e:
            self.logger.error(f"Failed to instantiate workflow: {e}")
            raise OrchestrationError(f"Workflow instantiation failed: {str(e)}")

    async def get_workflow_instance(
        self, instance_id: str
    ) -> Optional[WorkflowExecution]:
        """Get workflow instance by ID"""
        # Check memory
        if instance_id in self.workflow_instances:
            return self.workflow_instances[instance_id]

        # Check state store
        if self.state_store:
            instance_data = await self.state_store.get_workflow_execution(instance_id)
            if instance_data:
                return WorkflowExecution(**instance_data)

        return None

    async def update_workflow_instance(
        self, instance_id: str, updates: Dict[str, Any]
    ) -> Optional[WorkflowExecution]:
        """Update workflow instance"""
        instance = await self.get_workflow_instance(instance_id)
        if not instance:
            return None

        # Apply updates
        for key, value in updates.items():
            if hasattr(instance, key):
                setattr(instance, key, value)

        # Store updates
        self.workflow_instances[instance_id] = instance

        if self.state_store:
            await self.state_store.save_workflow_execution(instance.model_dump())

        self.logger.debug(f"Updated workflow instance: {instance_id}")

        return instance

    async def cleanup_completed_workflows(self, max_age_hours: int = 24):
        """Clean up old completed workflows"""
        cutoff_time = datetime.now() - timedelta(hours=max_age_hours)

        instances_to_remove = []

        for instance_id, instance in self.workflow_instances.items():
            if instance.status in [
                WorkflowStatus.COMPLETED,
                WorkflowStatus.FAILED,
                WorkflowStatus.CANCELLED,
            ]:
                if instance.completed_at and instance.completed_at < cutoff_time:
                    instances_to_remove.append(instance_id)

        # Remove old instances
        for instance_id in instances_to_remove:
            del self.workflow_instances[instance_id]

            # Optionally remove from state store
            if self.state_store:
                await self.state_store.delete_workflow_execution(instance_id)

        if instances_to_remove:
            self.logger.info(
                f"Cleaned up {len(instances_to_remove)} old workflow instances"
            )

    async def get_workflow_statistics(
        self, template_id: str = None, time_range: Dict[str, datetime] = None
    ) -> Dict[str, Any]:
        """Get workflow statistics"""
        stats = {
            "total_templates": len(self.workflow_templates),
            "total_instances": self.stats["total_executions"],
            "active_instances": self.stats["active_executions"],
            "success_rate": 0,
            "average_duration": 0,
            "templates": {},
        }

        # Calculate success rate
        if self.stats["total_executions"] > 0:
            stats["success_rate"] = (
                self.stats["successful_executions"] / self.stats["total_executions"]
            ) * 100

        # Get template-specific stats
        for template_id, template in self.workflow_templates.items():
            template_stats = {
                "name": template.name,
                "version": template.version,
                "instance_count": 0,
                "success_count": 0,
                "failure_count": 0,
            }

            # Count instances for this template
            for instance in self.workflow_instances.values():
                if instance.workflow_id == template_id:
                    template_stats["instance_count"] += 1

                    if instance.status == WorkflowStatus.COMPLETED:
                        template_stats["success_count"] += 1
                    elif instance.status == WorkflowStatus.FAILED:
                        template_stats["failure_count"] += 1

            stats["templates"][template_id] = template_stats

        return stats

    async def start_cleanup_task(self, interval_minutes: int = 60):
        """Start periodic cleanup task"""
        if self.cleanup_task and not self.cleanup_task.done():
            self.cleanup_task.cancel()

        async def cleanup_loop():
            while True:
                try:
                    await self.cleanup_completed_workflows()
                    await asyncio.sleep(interval_minutes * 60)
                except asyncio.CancelledError:
                    break
                except Exception as e:
                    self.logger.error(f"Cleanup task failed: {e}")
                    await asyncio.sleep(60)  # Wait before retry

        self.cleanup_task = asyncio.create_task(cleanup_loop())
        self.logger.info(
            f"Started cleanup task with interval: {interval_minutes} minutes"
        )

    async def stop_cleanup_task(self):
        """Stop periodic cleanup task"""
        if self.cleanup_task and not self.cleanup_task.done():
            self.cleanup_task.cancel()
            try:
                await self.cleanup_task
            except asyncio.CancelledError:
                pass

        self.cleanup_task = None
        self.logger.info("Stopped cleanup task")

    def _apply_overrides(self, execution: WorkflowExecution, overrides: Dict[str, Any]):
        """Apply overrides to workflow execution"""
        if "priority" in overrides:
            execution.priority = overrides["priority"]

        if "tags" in overrides:
            execution.tags = overrides["tags"]

        if "metadata" in overrides:
            execution.metadata.update(overrides["metadata"])

        if "context" in overrides:
            execution.context.update(overrides["context"])
