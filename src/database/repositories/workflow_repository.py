# src/database/repositories/workflow_repository.py
"""
Repository for workflow and task operations.
"""

import uuid
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional, Tuple
from uuid import UUID

from sqlalchemy import and_, asc, case, desc, func, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import joinedload

from src.config.logging import get_logger
from src.database.core.models import Agent, SystemLog, Workflow, WorkflowTask
from src.database.crud.base_crud import CRUDBase

logger = get_logger(__name__)


class WorkflowRepository(CRUDBase[Workflow]):
    """Repository for workflow operations."""

    def __init__(self):
        super().__init__(Workflow)
        self.task_crud = CRUDBase(WorkflowTask)
        self.agent_crud = CRUDBase(Agent)

    async def get_by_workflow_id(
        self, db: AsyncSession, workflow_id: str
    ) -> Optional[Workflow]:
        """Get workflow by workflow_id field."""
        return await self.get_by(db, workflow_id=workflow_id)

    async def get_workflow_with_tasks(
        self, db: AsyncSession, workflow_id: UUID
    ) -> Optional[Dict[str, Any]]:
        """Get workflow with all its tasks."""
        workflow = await self.get(db, workflow_id)
        if not workflow:
            return None

        # Get tasks
        tasks_query = (
            select(WorkflowTask)
            .where(WorkflowTask.workflow_id == workflow_id)
            .order_by(WorkflowTask.sequence_number)
        )

        tasks_result = await db.execute(tasks_query)
        tasks = tasks_result.scalars().all()

        # Get orchestrating agent
        agent = None
        if workflow.orchestrating_agent_id:
            agent = await self.agent_crud.get(db, workflow.orchestrating_agent_id)

        return {
            "workflow": workflow,
            "orchestrating_agent": agent,
            "tasks": tasks,
            "task_count": len(tasks),
        }

    async def create_workflow_with_tasks(
        self,
        db: AsyncSession,
        name: str,
        workflow_type: str,
        tasks: List[Dict[str, Any]],
        orchestrating_agent_id: Optional[UUID] = None,
        **kwargs,
    ) -> Workflow:
        """Create a workflow with its tasks."""
        try:
            # Generate workflow ID
            workflow_id = f"wf-{datetime.now(timezone.utc).strftime('%Y%m%d')}-{uuid.uuid4().hex[:8]}"

            # Create workflow
            workflow_data = {
                "workflow_id": workflow_id,
                "name": name,
                "workflow_type": workflow_type,
                "orchestrating_agent_id": orchestrating_agent_id,
                "total_steps": len(tasks),
                "start_time": datetime.now(timezone.utc),
                "status": "running",
                **kwargs,
            }

            workflow = await self.create(db, workflow_data, commit=False)

            # Create tasks
            for i, task_data in enumerate(tasks):
                task_id = f"{workflow_id}-task-{i+1:03d}"

                task_obj = WorkflowTask(
                    workflow_id=workflow.id,
                    task_id=task_id,
                    name=task_data.get("name", f"Task {i+1}"),
                    description=task_data.get("description"),
                    sequence_number=i + 1,
                    assigned_agent_id=task_data.get("assigned_agent_id"),
                    agent_role=task_data.get("agent_role"),
                    dependencies=task_data.get("dependencies", []),
                    input_data=task_data.get("input_data", {}),
                    max_retries=task_data.get("max_retries", 3),
                )

                db.add(task_obj)

            await db.commit()
            await db.refresh(workflow)

            logger.info(f"Created workflow {workflow_id} with {len(tasks)} tasks")
            return workflow

        except Exception as e:
            await db.rollback()
            logger.error(f"Failed to create workflow: {e}")
            raise

    async def update_task_status(
        self,
        db: AsyncSession,
        task_id: str,
        status: str,
        output_data: Optional[Dict[str, Any]] = None,
        result: Optional[str] = None,
        error_message: Optional[str] = None,
    ) -> Optional[WorkflowTask]:
        """Update workflow task status."""
        task = await self.task_crud.get_by(db, task_id=task_id)
        if not task:
            return None

        update_data = {"status": status, "updated_at": datetime.now(timezone.utc)}

        if status == "running" and not task.started_at:
            update_data["started_at"] = datetime.now(timezone.utc)

        elif status in ["completed", "failed", "skipped"] and not task.completed_at:
            update_data["completed_at"] = datetime.now(timezone.utc)
            if task.started_at:
                update_data["duration_seconds"] = (
                    datetime.now(timezone.utc) - task.started_at
                ).total_seconds()

        if output_data is not None:
            update_data["output_data"] = output_data

        if result is not None:
            update_data["result"] = result

        if error_message is not None:
            update_data["error_message"] = error_message
            update_data["retry_count"] = task.retry_count + 1

        updated_task = await self.task_crud.update(
            db, db_obj=task, obj_in=update_data, commit=False
        )

        # Update workflow status if needed
        workflow = await self.get(db, task.workflow_id)
        if workflow:
            await self._update_workflow_status(db, workflow)

        await db.commit()
        await db.refresh(updated_task)

        return updated_task

    async def _update_workflow_status(self, db: AsyncSession, workflow: Workflow):
        """Update overall workflow status based on task statuses."""
        # Get all tasks for this workflow
        tasks_query = select(WorkflowTask).where(
            WorkflowTask.workflow_id == workflow.id
        )

        tasks_result = await db.execute(tasks_query)
        tasks = tasks_result.scalars().all()

        if not tasks:
            return

        # Count tasks by status
        status_counts = {}
        for task in tasks:
            status_counts[task.status] = status_counts.get(task.status, 0) + 1

        # Determine workflow status
        new_status = workflow.status

        if status_counts.get("failed", 0) > 0:
            new_status = "failed"
        elif status_counts.get("running", 0) > 0:
            new_status = "running"
        elif all(task.status in ["completed", "skipped"] for task in tasks):
            new_status = "completed"

        # Update current step
        completed_tasks = [t for t in tasks if t.status == "completed"]
        current_step = len(completed_tasks)

        # Calculate duration if completed
        duration_seconds = None
        if new_status == "completed" and workflow.start_time:
            duration_seconds = (
                datetime.now(timezone.utc) - workflow.start_time
            ).total_seconds()
            workflow.end_time = datetime.now(timezone.utc)

        # Update workflow
        update_data = {
            "status": new_status,
            "current_step": current_step,
            "updated_at": datetime.now(timezone.utc),
        }

        if duration_seconds is not None:
            update_data["duration_seconds"] = duration_seconds
            update_data["end_time"] = datetime.now(timezone.utc)

        await self.update(db, db_obj=workflow, obj_in=update_data, commit=False)

    async def get_workflows_by_status(
        self,
        db: AsyncSession,
        status: str,
        workflow_type: Optional[str] = None,
        limit: int = 50,
    ) -> List[Workflow]:
        """Get workflows by status."""
        filters = {"status": status}

        if workflow_type:
            filters["workflow_type"] = workflow_type

        return await self.get_multi(
            db, filters=filters, limit=limit, order_by="created_at", descending=True
        )

    async def get_active_workflows(
        self, db: AsyncSession, agent_id: Optional[UUID] = None
    ) -> List[Workflow]:
        """Get active workflows (running or pending)."""
        filters = {"status": ["running", "pending"]}

        if agent_id:
            filters["orchestrating_agent_id"] = agent_id

        return await self.get_multi(
            db, filters=filters, order_by="created_at", descending=True
        )

    async def get_workflow_analytics(
        self,
        db: AsyncSession,
        start_date: Optional[datetime] = None,
        end_date: Optional[datetime] = None,
    ) -> Dict[str, Any]:
        """Get workflow analytics for a period."""
        # Default to last 30 days
        if not end_date:
            end_date = datetime.now(timezone.utc)
        if not start_date:
            start_date = end_date - timedelta(days=30)

        # Overall statistics
        overall_query = select(
            func.count(Workflow.id).label("total_workflows"),
            func.avg(Workflow.duration_seconds).label("avg_duration"),
            func.sum(case((Workflow.status == "completed", 1), else_=0)).label(
                "completed_count"
            ),
            func.sum(case((Workflow.status == "failed", 1), else_=0)).label(
                "failed_count"
            ),
        ).where(
            and_(Workflow.created_at >= start_date, Workflow.created_at <= end_date)
        )

        overall_result = await db.execute(overall_query)
        overall_stats = overall_result.first()

        # Workflows by type
        type_query = (
            select(
                Workflow.workflow_type,
                func.count(Workflow.id).label("count"),
                func.avg(Workflow.duration_seconds).label("avg_duration"),
                func.sum(case((Workflow.status == "completed", 1), else_=0)).label(
                    "completed"
                ),
            )
            .where(
                and_(Workflow.created_at >= start_date, Workflow.created_at <= end_date)
            )
            .group_by(Workflow.workflow_type)
        )

        type_result = await db.execute(type_query)
        type_stats = [
            {
                "workflow_type": row.workflow_type,
                "count": row.count,
                "avg_duration": round(row.avg_duration or 0, 2),
                "completion_rate": round(
                    (row.completed / row.count * 100) if row.count > 0 else 0, 2
                ),
            }
            for row in type_result.all()
        ]

        # Task statistics
        task_query = (
            select(
                WorkflowTask.agent_role,
                func.count(WorkflowTask.id).label("total_tasks"),
                func.avg(WorkflowTask.duration_seconds).label("avg_duration"),
                func.sum(case((WorkflowTask.status == "completed", 1), else_=0)).label(
                    "completed"
                ),
                func.sum(case((WorkflowTask.status == "failed", 1), else_=0)).label(
                    "failed"
                ),
            )
            .join(Workflow, Workflow.id == WorkflowTask.workflow_id)
            .where(
                and_(Workflow.created_at >= start_date, Workflow.created_at <= end_date)
            )
            .group_by(WorkflowTask.agent_role)
        )

        task_result = await db.execute(task_query)
        task_stats = [
            {
                "agent_role": row.agent_role or "unassigned",
                "total_tasks": row.total_tasks,
                "avg_duration": round(row.avg_duration or 0, 2),
                "completion_rate": round(
                    (
                        (row.completed / row.total_tasks * 100)
                        if row.total_tasks > 0
                        else 0
                    ),
                    2,
                ),
                "failure_rate": round(
                    (row.failed / row.total_tasks * 100) if row.total_tasks > 0 else 0,
                    2,
                ),
            }
            for row in task_result.all()
        ]

        # Daily trends
        daily_query = (
            select(
                func.date(Workflow.created_at).label("workflow_date"),
                func.count(Workflow.id).label("workflow_count"),
                func.avg(Workflow.duration_seconds).label("avg_duration"),
            )
            .where(
                and_(Workflow.created_at >= start_date, Workflow.created_at <= end_date)
            )
            .group_by(func.date(Workflow.created_at))
            .order_by(func.date(Workflow.created_at))
        )

        daily_result = await db.execute(daily_query)
        daily_trends = [
            {
                "date": row.workflow_date.isoformat(),
                "workflow_count": row.workflow_count,
                "avg_duration": round(row.avg_duration or 0, 2),
            }
            for row in daily_result.all()
        ]

        # Error analysis
        error_query = (
            select(
                WorkflowTask.error_message,
                func.count(WorkflowTask.id).label("error_count"),
            )
            .join(Workflow, Workflow.id == WorkflowTask.workflow_id)
            .where(
                and_(
                    Workflow.created_at >= start_date,
                    Workflow.created_at <= end_date,
                    WorkflowTask.error_message.is_not(None),
                )
            )
            .group_by(WorkflowTask.error_message)
            .order_by(func.count(WorkflowTask.id).desc())
            .limit(10)
        )

        error_result = await db.execute(error_query)
        common_errors = [
            {
                "error_message": (
                    row.error_message[:100] + "..."
                    if len(row.error_message) > 100
                    else row.error_message
                ),
                "count": row.error_count,
            }
            for row in error_result.all()
        ]

        return {
            "period": {
                "start_date": start_date.isoformat(),
                "end_date": end_date.isoformat(),
            },
            "overall_metrics": {
                "total_workflows": overall_stats.total_workflows or 0,
                "avg_duration_seconds": round(overall_stats.avg_duration or 0, 2),
                "completion_rate": round(
                    (
                        (
                            overall_stats.completed_count
                            / overall_stats.total_workflows
                            * 100
                        )
                        if overall_stats.total_workflows > 0
                        else 0
                    ),
                    2,
                ),
                "failure_rate": round(
                    (
                        (
                            overall_stats.failed_count
                            / overall_stats.total_workflows
                            * 100
                        )
                        if overall_stats.total_workflows > 0
                        else 0
                    ),
                    2,
                ),
            },
            "workflows_by_type": type_stats,
            "task_statistics": task_stats,
            "daily_trends": daily_trends,
            "common_errors": common_errors,
        }

    async def retry_failed_task(
        self,
        db: AsyncSession,
        task_id: str,
        reset_input: Optional[Dict[str, Any]] = None,
    ) -> Optional[WorkflowTask]:
        """Retry a failed task."""
        task = await self.task_crud.get_by(db, task_id=task_id)
        if not task:
            return None

        if task.status != "failed":
            raise ValueError(f"Cannot retry task with status: {task.status}")

        if task.retry_count >= task.max_retries:
            raise ValueError(f"Task has reached maximum retries ({task.max_retries})")

        # Reset task for retry
        update_data = {
            "status": "pending",
            "started_at": None,
            "completed_at": None,
            "duration_seconds": None,
            "error_message": None,
            "retry_count": task.retry_count + 1,
        }

        if reset_input:
            update_data["input_data"] = reset_input

        updated_task = await self.task_crud.update(db, db_obj=task, obj_in=update_data)

        # Update workflow status back to running
        workflow = await self.get(db, task.workflow_id)
        if workflow and workflow.status == "failed":
            await self.update(
                db,
                db_obj=workflow,
                obj_in={"status": "running", "updated_at": datetime.now(timezone.utc)},
            )

        logger.info(f"Retrying task {task_id} (attempt {updated_task.retry_count})")
        return updated_task

    async def cancel_workflow(
        self, db: AsyncSession, workflow_id: UUID, reason: Optional[str] = None
    ) -> Optional[Workflow]:
        """Cancel a workflow and all its tasks."""
        workflow = await self.get(db, workflow_id)
        if not workflow:
            return None

        if workflow.status in ["completed", "failed", "cancelled"]:
            raise ValueError(f"Cannot cancel workflow with status: {workflow.status}")

        # Cancel all running tasks
        tasks_query = select(WorkflowTask).where(
            and_(
                WorkflowTask.workflow_id == workflow_id,
                WorkflowTask.status.in_(["pending", "running"]),
            )
        )

        tasks_result = await db.execute(tasks_query)
        tasks = tasks_result.scalars().all()

        for task in tasks:
            await self.task_crud.update(
                db,
                db_obj=task,
                obj_in={
                    "status": "cancelled",
                    "completed_at": datetime.now(timezone.utc),
                    "error_message": (
                        f"Workflow cancelled: {reason}"
                        if reason
                        else "Workflow cancelled"
                    ),
                },
                commit=False,
            )

        # Update workflow
        update_data = {
            "status": "cancelled",
            "end_time": datetime.now(timezone.utc),
            "updated_at": datetime.now(timezone.utc),
        }

        if workflow.start_time:
            update_data["duration_seconds"] = (
                datetime.now(timezone.utc) - workflow.start_time
            ).total_seconds()

        if reason:
            update_data["last_error"] = f"Cancelled: {reason}"

        cancelled_workflow = await self.update(db, db_obj=workflow, obj_in=update_data)

        logger.info(f"Cancelled workflow {workflow.workflow_id}")
        return cancelled_workflow

    async def get_task_dependencies(
        self, db: AsyncSession, task_id: str
    ) -> List[WorkflowTask]:
        """Get tasks that a specific task depends on."""
        task = await self.task_crud.get_by(db, task_id=task_id)
        if not task or not task.dependencies:
            return []

        # Get dependency tasks
        deps_query = select(WorkflowTask).where(
            and_(
                WorkflowTask.workflow_id == task.workflow_id,
                WorkflowTask.task_id.in_(task.dependencies),
            )
        )

        deps_result = await db.execute(deps_query)
        return deps_result.scalars().all()

    async def is_task_ready_to_run(
        self, db: AsyncSession, task_id: str
    ) -> Tuple[bool, List[str]]:
        """Check if a task is ready to run (all dependencies completed)."""
        task = await self.task_crud.get_by(db, task_id=task_id)
        if not task:
            return False, ["Task not found"]

        if task.status != "pending":
            return False, [f"Task status is {task.status}"]

        # Check dependencies
        dependencies = await self.get_task_dependencies(db, task_id)

        blocking_tasks = []
        for dep_task in dependencies:
            if dep_task.status != "completed":
                blocking_tasks.append(
                    f"Dependency {dep_task.task_id} is {dep_task.status}"
                )

        ready = len(blocking_tasks) == 0
        return ready, blocking_tasks

    async def get_next_ready_tasks(
        self, db: AsyncSession, workflow_id: UUID
    ) -> List[WorkflowTask]:
        """Get all tasks in a workflow that are ready to run."""
        # Get all pending tasks in the workflow
        tasks_query = (
            select(WorkflowTask)
            .where(
                and_(
                    WorkflowTask.workflow_id == workflow_id,
                    WorkflowTask.status == "pending",
                )
            )
            .order_by(WorkflowTask.sequence_number)
        )

        tasks_result = await db.execute(tasks_query)
        all_pending_tasks = tasks_result.scalars().all()

        ready_tasks = []

        for task in all_pending_tasks:
            ready, _ = await self.is_task_ready_to_run(db, task.task_id)
            if ready:
                ready_tasks.append(task)

        return ready_tasks

    async def log_workflow_event(
        self,
        db: AsyncSession,
        workflow_id: UUID,
        event_type: str,
        message: str,
        details: Optional[Dict[str, Any]] = None,
    ) -> SystemLog:
        """Log an event for a workflow."""
        workflow = await self.get(db, workflow_id)
        if not workflow:
            raise ValueError(f"Workflow not found: {workflow_id}")

        log_entry = SystemLog(
            level="INFO",
            component="workflow",
            logger_name=f"workflow.{workflow.workflow_type}",
            message=message,
            correlation_id=workflow.workflow_id,
            extra_data={
                "workflow_id": str(workflow_id),
                "workflow_name": workflow.name,
                "workflow_type": workflow.workflow_type,
                "event_type": event_type,
                "details": details or {},
            },
            timestamp=datetime.now(timezone.utc),
        )

        db.add(log_entry)
        await db.commit()
        await db.refresh(log_entry)

        return log_entry

    async def get_workflow_execution_trace(
        self, db: AsyncSession, workflow_id: UUID
    ) -> List[Dict[str, Any]]:
        """Get execution trace for a workflow."""
        workflow_data = await self.get_workflow_with_tasks(db, workflow_id)
        if not workflow_data:
            return []

        workflow = workflow_data["workflow"]
        tasks = workflow_data["tasks"]

        trace = []

        # Workflow start
        trace.append(
            {
                "timestamp": workflow.created_at.isoformat(),
                "event": "workflow_started",
                "component": "workflow",
                "details": {
                    "workflow_id": workflow.workflow_id,
                    "name": workflow.name,
                    "type": workflow.workflow_type,
                    "orchestrating_agent": (
                        workflow_data["orchestrating_agent"].name
                        if workflow_data["orchestrating_agent"]
                        else None
                    ),
                },
            }
        )

        # Task events
        for task in tasks:
            if task.started_at:
                trace.append(
                    {
                        "timestamp": task.started_at.isoformat(),
                        "event": "task_started",
                        "component": "task",
                        "details": {
                            "task_id": task.task_id,
                            "name": task.name,
                            "assigned_agent": task.agent_role,
                            "sequence": task.sequence_number,
                        },
                    }
                )

            if task.completed_at:
                trace.append(
                    {
                        "timestamp": task.completed_at.isoformat(),
                        "event": f"task_{task.status}",
                        "component": "task",
                        "details": {
                            "task_id": task.task_id,
                            "name": task.name,
                            "status": task.status,
                            "duration_seconds": task.duration_seconds,
                            "result": task.result,
                        },
                    }
                )

        # Workflow end
        if workflow.end_time:
            trace.append(
                {
                    "timestamp": workflow.end_time.isoformat(),
                    "event": f"workflow_{workflow.status}",
                    "component": "workflow",
                    "details": {
                        "workflow_id": workflow.workflow_id,
                        "status": workflow.status,
                        "duration_seconds": workflow.duration_seconds,
                        "tasks_completed": workflow.current_step,
                        "total_tasks": workflow.total_steps,
                    },
                }
            )

        # Sort by timestamp
        trace.sort(key=lambda x: x["timestamp"])

        return trace
