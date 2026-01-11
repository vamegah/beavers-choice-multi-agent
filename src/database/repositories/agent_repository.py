# src/database/repositories/agent_repository.py
"""
Repository for Agent and AgentState models.
"""

from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional
from uuid import UUID

from sqlalchemy import and_, func, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from src.config.logging import get_logger
from src.database.core.models import Agent, AgentState, AgentStatus
from src.database.crud.base_crud import CRUDBase

logger = get_logger(__name__)


class AgentRepository(CRUDBase[Agent]):
    """Repository for Agent operations."""

    def __init__(self):
        super().__init__(Agent)

    async def get_by_agent_id(self, db: AsyncSession, agent_id: str) -> Optional[Agent]:
        """Get agent by agent_id field."""
        return await self.get_by(db, agent_id=agent_id)

    async def get_by_role(self, db: AsyncSession, role: str) -> List[Agent]:
        """Get all agents by role."""
        return await self.get_multi(db, filters={"role": role})

    async def get_available_agents(
        self, db: AsyncSession, role: Optional[str] = None
    ) -> List[Agent]:
        """Get agents that are currently available (idle or initialized)."""
        query = select(Agent).where(
            Agent.status.in_([AgentStatus.IDLE, AgentStatus.INITIALIZED])
        )

        if role:
            query = query.where(Agent.role == role)

        result = await db.execute(query)
        return result.scalars().all()

    async def update_agent_status(
        self,
        db: AsyncSession,
        agent_id: str,
        status: AgentStatus,
        error_message: Optional[str] = None,
    ) -> Optional[Agent]:
        """Update agent status and optionally record error."""
        agent = await self.get_by_agent_id(db, agent_id)
        if not agent:
            return None

        update_data = {"status": status}
        if error_message and status == AgentStatus.ERROR:
            update_data["last_error"] = error_message
            update_data["error_count"] = agent.error_count + 1

        return await self.update(db, db_obj=agent, obj_in=update_data)

    async def record_heartbeat(
        self, db: AsyncSession, agent_id: str
    ) -> Optional[Agent]:
        """Record agent heartbeat."""
        agent = await self.get_by_agent_id(db, agent_id)
        if not agent:
            return None

        return await self.update(
            db, db_obj=agent, obj_in={"last_heartbeat": datetime.now(timezone.utc)}
        )

    async def get_stale_agents(
        self, db: AsyncSession, stale_minutes: int = 5
    ) -> List[Agent]:
        """Get agents that haven't sent a heartbeat in specified minutes."""
        stale_time = datetime.now(timezone.utc) - timedelta(minutes=stale_minutes)

        query = select(Agent).where(
            and_(Agent.last_heartbeat < stale_time, Agent.status != AgentStatus.OFFLINE)
        )

        result = await db.execute(query)
        return result.scalars().all()

    async def update_agent_performance(
        self,
        db: AsyncSession,
        agent_id: str,
        task_duration: float,
        success: bool = True,
    ) -> Optional[Agent]:
        """Update agent performance metrics."""
        agent = await self.get_by_agent_id(db, agent_id)
        if not agent:
            return None

        update_data = {
            "total_tasks": agent.total_tasks + 1,
            "average_response_time": (
                (agent.average_response_time * agent.total_tasks + task_duration)
                / (agent.total_tasks + 1)
            ),
        }

        if success:
            update_data["successful_tasks"] = agent.successful_tasks + 1

        return await self.update(db, db_obj=agent, obj_in=update_data)


class AgentStateRepository(CRUDBase[AgentState]):
    """Repository for AgentState operations."""

    def __init__(self):
        super().__init__(AgentState)

    async def get_by_agent(
        self, db: AsyncSession, agent_id: UUID
    ) -> Optional[AgentState]:
        """Get agent state by agent ID."""
        return await self.get_by(db, agent_id=agent_id)

    async def update_agent_context(
        self, db: AsyncSession, agent_id: UUID, context_updates: Dict[str, Any]
    ) -> Optional[AgentState]:
        """Update agent context data."""
        state = await self.get_by_agent(db, agent_id)
        if not state:
            return None

        # Merge with existing context
        current_context = state.current_context or {}
        current_context.update(context_updates)

        return await self.update(
            db, db_obj=state, obj_in={"current_context": current_context}
        )

    async def add_to_conversation_history(
        self,
        db: AsyncSession,
        agent_id: UUID,
        message: Dict[str, Any],
        max_history: int = 50,
    ) -> Optional[AgentState]:
        """Add message to agent's conversation history."""
        state = await self.get_by_agent(db, agent_id)
        if not state:
            return None

        history = state.conversation_history or []
        history.append({**message, "timestamp": datetime.now(timezone.utc).isoformat()})

        # Keep only last N messages
        if len(history) > max_history:
            history = history[-max_history:]

        return await self.update(
            db, db_obj=state, obj_in={"conversation_history": history}
        )

    async def lock_resource(
        self, db: AsyncSession, agent_id: UUID, resource_type: str, resource_id: str
    ) -> bool:
        """Lock a resource for an agent."""
        state = await self.get_by_agent(db, agent_id)
        if not state:
            return False

        locked_resources = state.locked_resources or []
        resource_key = f"{resource_type}:{resource_id}"

        if resource_key in locked_resources:
            return True  # Already locked

        locked_resources.append(resource_key)

        await self.update(
            db, db_obj=state, obj_in={"locked_resources": locked_resources}
        )

        return True

    async def unlock_resource(
        self, db: AsyncSession, agent_id: UUID, resource_type: str, resource_id: str
    ) -> bool:
        """Unlock a resource for an agent."""
        state = await self.get_by_agent(db, agent_id)
        if not state:
            return False

        locked_resources = state.locked_resources or []
        resource_key = f"{resource_type}:{resource_id}"

        if resource_key in locked_resources:
            locked_resources.remove(resource_key)

            await self.update(
                db, db_obj=state, obj_in={"locked_resources": locked_resources}
            )

        return True

    async def start_task(
        self, db: AsyncSession, agent_id: UUID, task_description: str
    ) -> Optional[AgentState]:
        """Start a task for an agent."""
        state = await self.get_by_agent(db, agent_id)
        if not state:
            return None

        return await self.update(
            db,
            db_obj=state,
            obj_in={
                "current_task": task_description,
                "task_start_time": datetime.now(timezone.utc),
            },
        )

    async def complete_task(
        self, db: AsyncSession, agent_id: UUID
    ) -> Optional[AgentState]:
        """Complete current task for an agent."""
        state = await self.get_by_agent(db, agent_id)
        if not state:
            return None

        return await self.update(
            db, db_obj=state, obj_in={"current_task": None, "task_start_time": None}
        )
