# src/orchestration/manager/coordinator.py
import asyncio
import logging
from datetime import datetime
from typing import Any, Dict, List, Optional, Set
from uuid import uuid4

from ...state_management.coordination.conflict_resolver import ConflictResolver
from ...state_management.coordination.locks import DistributedLockManager
from ..core.exceptions import ConflictError, OrchestrationError, TaskExecutionError
from ..core.schemas import TaskExecution, TaskStatus, WorkflowExecution, WorkflowStatus


class Coordinator:
    """
    Coordinates between multiple workflows and agents.
    Manages conflicts, resource allocation, and inter-workflow communication.
    """

    def __init__(
        self,
        lock_manager: Optional[DistributedLockManager] = None,
        conflict_resolver: Optional[ConflictResolver] = None,
        logger: Optional[logging.Logger] = None,
    ):
        self.lock_manager = lock_manager
        self.conflict_resolver = conflict_resolver or ConflictResolver()
        self.logger = logger or logging.getLogger(__name__)

        # Resource tracking
        self.resource_allocations: Dict[str, Dict[str, Any]] = {}

        # Workflow dependencies
        self.workflow_dependencies: Dict[str, Set[str]] = {}

        # Communication channels
        self.message_queues: Dict[str, asyncio.Queue] = {}

        # Agent coordination
        self.agent_assignments: Dict[str, str] = {}  # agent_id -> workflow_id

        self.logger.info("Coordinator initialized")

    async def coordinate_workflow_start(
        self,
        workflow_execution: WorkflowExecution,
        required_resources: List[str] = None,
    ) -> bool:
        """Coordinate workflow start, acquiring necessary resources"""
        try:
            workflow_id = workflow_execution.execution_id

            # Check for required resources
            if required_resources:
                for resource in required_resources:
                    if not await self._acquire_resource(resource, workflow_id):
                        self.logger.warning(
                            f"Workflow {workflow_id} cannot start: "
                            f"resource {resource} unavailable"
                        )
                        return False

            # Check for workflow dependencies
            if workflow_id in self.workflow_dependencies:
                dependencies = self.workflow_dependencies[workflow_id]

                for dep_id in dependencies:
                    dep_status = await self._get_workflow_status(dep_id)
                    if dep_status not in [
                        WorkflowStatus.COMPLETED,
                        WorkflowStatus.FAILED,
                    ]:
                        self.logger.info(
                            f"Workflow {workflow_id} waiting for dependency: {dep_id}"
                        )
                        return False

            self.logger.info(f"Workflow {workflow_id} can start")
            return True

        except Exception as e:
            self.logger.error(f"Workflow coordination failed: {e}")
            return False

    async def coordinate_task_execution(
        self,
        task_execution: TaskExecution,
        workflow_execution: WorkflowExecution,
        required_agents: List[str] = None,
        exclusive_resources: List[str] = None,
    ) -> Dict[str, Any]:
        """Coordinate task execution"""
        coordination_id = str(uuid4())

        try:
            # Acquire exclusive resources if needed
            acquired_resources = []
            if exclusive_resources:
                for resource in exclusive_resources:
                    if await self._acquire_resource(
                        resource, workflow_execution.execution_id, exclusive=True
                    ):
                        acquired_resources.append(resource)
                    else:
                        # Release already acquired resources
                        for acquired in acquired_resources:
                            await self._release_resource(
                                acquired, workflow_execution.execution_id
                            )

                        raise ConflictError(
                            resource=resource, conflict_type="exclusive_access"
                        )

            # Assign agents if needed
            assigned_agents = {}
            if required_agents:
                for agent_role in required_agents:
                    agent_id = await self._assign_agent(
                        agent_role, workflow_execution.execution_id
                    )

                    if agent_id:
                        assigned_agents[agent_role] = agent_id
                    else:
                        # Release resources and agents
                        for acquired in acquired_resources:
                            await self._release_resource(
                                acquired, workflow_execution.execution_id
                            )

                        for role, agent_id in assigned_agents.items():
                            await self._release_agent(agent_id)

                        raise ConflictError(
                            resource=agent_role, conflict_type="agent_unavailable"
                        )

            return {
                "coordination_id": coordination_id,
                "acquired_resources": acquired_resources,
                "assigned_agents": assigned_agents,
                "can_proceed": True,
            }

        except Exception as e:
            self.logger.error(f"Task coordination failed: {e}")
            return {
                "coordination_id": coordination_id,
                "error": str(e),
                "can_proceed": False,
            }

    async def complete_task_coordination(
        self, coordination_result: Dict[str, Any], workflow_execution: WorkflowExecution
    ):
        """Complete task coordination, releasing resources"""
        try:
            # Release resources
            for resource in coordination_result.get("acquired_resources", []):
                await self._release_resource(resource, workflow_execution.execution_id)

            # Release agents
            for agent_id in coordination_result.get("assigned_agents", {}).values():
                await self._release_agent(agent_id)

            self.logger.debug(
                f"Completed coordination for workflow: {workflow_execution.execution_id}"
            )

        except Exception as e:
            self.logger.error(f"Failed to complete coordination: {e}")

    async def resolve_conflict(
        self,
        conflict_type: str,
        conflicting_entities: List[str],
        context: Dict[str, Any],
    ) -> Dict[str, Any]:
        """Resolve conflicts between workflows or agents"""
        if not self.conflict_resolver:
            # Default conflict resolution
            return await self._default_conflict_resolution(
                conflict_type, conflicting_entities, context
            )

        try:
            resolution = await self.conflict_resolver.resolve(
                conflict_type, conflicting_entities, context
            )

            self.logger.info(f"Resolved {conflict_type} conflict: {resolution}")

            return resolution

        except Exception as e:
            self.logger.error(f"Conflict resolution failed: {e}")

            # Fallback to default
            return await self._default_conflict_resolution(
                conflict_type, conflicting_entities, context
            )

    async def send_message(
        self, from_workflow: str, to_workflow: str, message: Dict[str, Any]
    ) -> bool:
        """Send message between workflows"""
        try:
            # Create or get message queue for target workflow
            if to_workflow not in self.message_queues:
                self.message_queues[to_workflow] = asyncio.Queue()

            # Add metadata
            message_with_metadata = {
                "from": from_workflow,
                "to": to_workflow,
                "timestamp": datetime.now().isoformat(),
                "message_id": str(uuid4()),
                **message,
            }

            # Put message in queue
            await self.message_queues[to_workflow].put(message_with_metadata)

            self.logger.debug(f"Message sent from {from_workflow} to {to_workflow}")

            return True

        except Exception as e:
            self.logger.error(f"Failed to send message: {e}")
            return False

    async def receive_messages(
        self, workflow_id: str, timeout: float = None
    ) -> List[Dict[str, Any]]:
        """Receive messages for a workflow"""
        messages = []

        try:
            queue = self.message_queues.get(workflow_id)
            if not queue:
                return messages

            # Try to get all available messages
            while not queue.empty():
                try:
                    message = queue.get_nowait()
                    messages.append(message)
                    queue.task_done()
                except asyncio.QueueEmpty:
                    break

            # If no messages and timeout specified, wait for one
            if not messages and timeout is not None:
                try:
                    message = await asyncio.wait_for(queue.get(), timeout=timeout)
                    messages.append(message)
                    queue.task_done()
                except asyncio.TimeoutError:
                    pass

            return messages

        except Exception as e:
            self.logger.error(f"Failed to receive messages: {e}")
            return messages

    async def set_workflow_dependency(self, workflow_id: str, depends_on: List[str]):
        """Set dependencies between workflows"""
        if workflow_id not in self.workflow_dependencies:
            self.workflow_dependencies[workflow_id] = set()

        self.workflow_dependencies[workflow_id].update(depends_on)

        self.logger.debug(f"Set dependencies for {workflow_id}: {depends_on}")

    async def _acquire_resource(
        self, resource: str, workflow_id: str, exclusive: bool = False
    ) -> bool:
        """Acquire a resource for a workflow"""
        try:
            # Check if resource is already allocated
            if resource in self.resource_allocations:
                allocation = self.resource_allocations[resource]

                if allocation["exclusive"]:
                    # Resource is exclusively allocated
                    return False

                if exclusive:
                    # Requesting exclusive access to non-exclusive resource
                    return False

            # Allocate resource
            self.resource_allocations[resource] = {
                "workflow_id": workflow_id,
                "exclusive": exclusive,
                "allocated_at": datetime.now().isoformat(),
            }

            # Use lock manager if available
            if self.lock_manager and exclusive:
                lock_acquired = await self.lock_manager.acquire_lock(
                    f"resource_{resource}", workflow_id, timeout=30
                )

                if not lock_acquired:
                    # Remove allocation
                    del self.resource_allocations[resource]
                    return False

            self.logger.debug(
                f"Acquired resource {resource} for workflow {workflow_id} "
                f"(exclusive: {exclusive})"
            )

            return True

        except Exception as e:
            self.logger.error(f"Failed to acquire resource {resource}: {e}")
            return False

    async def _release_resource(self, resource: str, workflow_id: str):
        """Release a resource"""
        try:
            if resource in self.resource_allocations:
                allocation = self.resource_allocations[resource]

                if allocation["workflow_id"] == workflow_id:
                    # Release lock if exclusive
                    if allocation["exclusive"] and self.lock_manager:
                        await self.lock_manager.release_lock(
                            f"resource_{resource}", workflow_id
                        )

                    # Remove allocation
                    del self.resource_allocations[resource]

                    self.logger.debug(
                        f"Released resource {resource} from workflow {workflow_id}"
                    )

        except Exception as e:
            self.logger.error(f"Failed to release resource {resource}: {e}")

    async def _assign_agent(self, agent_role: str, workflow_id: str) -> Optional[str]:
        """Assign an agent to a workflow"""
        # This is a simplified implementation
        # In reality, you would have an agent pool and load balancing

        # Check if agent is already assigned
        for agent_id, assigned_workflow in self.agent_assignments.items():
            if agent_id.startswith(agent_role) and not assigned_workflow:
                # Assign agent
                self.agent_assignments[agent_id] = workflow_id

                self.logger.debug(
                    f"Assigned agent {agent_id} to workflow {workflow_id}"
                )

                return agent_id

        # No available agent
        return None

    async def _release_agent(self, agent_id: str):
        """Release an agent"""
        if agent_id in self.agent_assignments:
            self.agent_assignments[agent_id] = None

            self.logger.debug(f"Released agent {agent_id}")

    async def _get_workflow_status(self, workflow_id: str) -> Optional[str]:
        """Get workflow status (simplified)"""
        # In reality, you would query the orchestrator
        return WorkflowStatus.COMPLETED  # Placeholder

    async def _default_conflict_resolution(
        self,
        conflict_type: str,
        conflicting_entities: List[str],
        context: Dict[str, Any],
    ) -> Dict[str, Any]:
        """Default conflict resolution strategy"""
        resolution = {"strategy": "default", "resolved": False, "actions": []}

        if conflict_type == "resource_conflict":
            # Simple priority-based resolution
            priorities = context.get("priorities", {})

            if priorities:
                # Find entity with highest priority
                highest_priority = -1
                selected_entity = None

                for entity in conflicting_entities:
                    priority = priorities.get(entity, 0)
                    if priority > highest_priority:
                        highest_priority = priority
                        selected_entity = entity

                if selected_entity:
                    resolution["resolved"] = True
                    resolution["selected_entity"] = selected_entity
                    resolution["actions"] = [
                        f"Grant resource to {selected_entity}",
                        f"Pause other entities: {[e for e in conflicting_entities if e != selected_entity]}",
                    ]

        elif conflict_type == "agent_conflict":
            # Round-robin assignment
            resolution["resolved"] = True
            resolution["selected_entity"] = conflicting_entities[
                0
            ]  # Simple round-robin
            resolution["actions"] = [
                f"Assign agent to {conflicting_entities[0]}",
                "Queue other requests",
            ]

        return resolution
