# src/state_management/manager/state_manager.py
"""
State Manager for coordinating agent states across the system.
"""
import asyncio
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional, Set

from src.config.logging import get_logger
from src.core.domain.message import Message
from src.core.exceptions import StateManagerError
from src.core.schemas import AgentState
from src.state_management.store.state_store import StateStore, StateType

logger = get_logger(__name__)


class StateManager:
    """
    Manages agent states with support for state synchronization, conflict resolution,
    and state propagation across the multi-agent system.
    """

    def __init__(self, state_store: StateStore):
        self.state_store = state_store
        self.agent_states: Dict[str, AgentState] = {}
        self.state_listeners: Dict[str, List[callable]] = {}
        self.state_updates_queue = asyncio.Queue()
        self._processing_task = None

    async def initialize(self):
        """Initialize state manager"""
        if not self.state_store.connected:
            await self.state_store.connect()

        # Start background processing
        self._processing_task = asyncio.create_task(self._process_state_updates())
        logger.info("State Manager initialized")

    async def shutdown(self):
        """Shutdown state manager"""
        if self._processing_task:
            self._processing_task.cancel()
            try:
                await self._processing_task
            except asyncio.CancelledError:
                pass

        await self.state_store.disconnect()
        logger.info("State Manager shutdown")

    async def register_agent_state(self, agent_id: str, initial_state: AgentState):
        """Register an agent's state with the manager"""
        try:
            self.agent_states[agent_id] = initial_state

            # Save to persistent store
            await self.state_store.save_agent_state(
                agent_id, initial_state.model_dump(), ttl=7200  # 2 hours
            )

            logger.info(f"Registered state for agent: {agent_id}")
            return True

        except Exception as e:
            logger.error(f"Failed to register agent state for {agent_id}: {e}")
            return False

    async def update_agent_state(
        self, agent_id: str, updates: Dict[str, Any], propagate: bool = True
    ) -> bool:
        """Update agent state with atomic operations"""
        try:
            if agent_id not in self.agent_states:
                raise StateManagerError(f"Agent {agent_id} not registered")

            # Get current state
            current_state = self.agent_states[agent_id]

            # Apply updates
            for key, value in updates.items():
                if hasattr(current_state, key):
                    setattr(current_state, key, value)
                else:
                    current_state.context[key] = value

            current_state.last_updated = datetime.now(timezone.utc)

            # Update in-memory cache
            self.agent_states[agent_id] = current_state

            # Queue for background persistence
            await self.state_updates_queue.put(
                {
                    "operation": "update",
                    "agent_id": agent_id,
                    "state": current_state.model_dump(),
                    "timestamp": datetime.now(timezone.utc).isoformat(),
                }
            )

            # Notify listeners if propagation is enabled
            if propagate:
                await self._notify_state_change(agent_id, current_state)

            logger.debug(f"Updated state for agent: {agent_id}")
            return True

        except Exception as e:
            logger.error(f"Failed to update agent state for {agent_id}: {e}")
            return False

    async def get_agent_state(self, agent_id: str) -> Optional[AgentState]:
        """Get agent state, loading from store if not in cache"""
        try:
            # Check in-memory cache first
            if agent_id in self.agent_states:
                return self.agent_states[agent_id]

            # Load from persistent store
            state_data = await self.state_store.get_agent_state(agent_id)
            if state_data:
                state = AgentState(**state_data)
                self.agent_states[agent_id] = state
                return state

            return None

        except Exception as e:
            logger.error(f"Failed to get agent state for {agent_id}: {e}")
            return None

    async def add_state_listener(self, agent_id: str, callback: callable):
        """Add a listener for state changes"""
        if agent_id not in self.state_listeners:
            self.state_listeners[agent_id] = []

        self.state_listeners[agent_id].append(callback)
        logger.debug(f"Added state listener for agent: {agent_id}")

    async def remove_state_listener(self, agent_id: str, callback: callable):
        """Remove a state change listener"""
        if agent_id in self.state_listeners:
            if callback in self.state_listeners[agent_id]:
                self.state_listeners[agent_id].remove(callback)
                logger.debug(f"Removed state listener for agent: {agent_id}")

    async def synchronize_states(self, agent_ids: List[str]) -> Dict[str, bool]:
        """Synchronize states for multiple agents"""
        results = {}

        for agent_id in agent_ids:
            try:
                # Load from store
                state_data = await self.state_store.get_agent_state(agent_id)
                if state_data:
                    state = AgentState(**state_data)
                    self.agent_states[agent_id] = state
                    results[agent_id] = True
                else:
                    results[agent_id] = False
            except Exception as e:
                logger.error(f"Failed to synchronize state for {agent_id}: {e}")
                results[agent_id] = False

        return results

    async def batch_update_states(
        self, updates: Dict[str, Dict[str, Any]]
    ) -> Dict[str, bool]:
        """Batch update multiple agent states"""
        results = {}

        for agent_id, agent_updates in updates.items():
            success = await self.update_agent_state(agent_id, agent_updates)
            results[agent_id] = success

        return results

    async def get_state_summary(self) -> Dict[str, Any]:
        """Get summary of all managed states"""
        summary = {
            "total_agents": len(self.agent_states),
            "agents": {},
            "last_sync": datetime.now(timezone.utc).isoformat(),
        }

        for agent_id, state in self.agent_states.items():
            summary["agents"][agent_id] = {
                "status": state.status,
                "last_updated": (
                    state.last_updated.isoformat() if state.last_updated else None
                ),
                "context_keys": list(state.context.keys()),
                "has_listeners": agent_id in self.state_listeners
                and len(self.state_listeners[agent_id]) > 0,
            }

        return summary

    async def cleanup_inactive_states(self, max_age_hours: int = 24):
        """Clean up states for inactive agents"""
        try:
            cutoff = datetime.now(timezone.utc) - timedelta(hours=max_age_hours)
            inactive_agents = []

            for agent_id, state in self.agent_states.items():
                if state.last_updated and state.last_updated < cutoff:
                    inactive_agents.append(agent_id)

            for agent_id in inactive_agents:
                # Remove from memory but keep in persistent store
                del self.agent_states[agent_id]
                if agent_id in self.state_listeners:
                    del self.state_listeners[agent_id]

            logger.info(f"Cleaned up {len(inactive_agents)} inactive agent states")
            return len(inactive_agents)

        except Exception as e:
            logger.error(f"Failed to cleanup inactive states: {e}")
            return 0

    async def _process_state_updates(self):
        """Background task to process state updates"""
        while True:
            try:
                update = await self.state_updates_queue.get()

                if update["operation"] == "update":
                    # Persist to store
                    await self.state_store.save_agent_state(
                        update["agent_id"], update["state"], ttl=7200
                    )

                self.state_updates_queue.task_done()

            except asyncio.CancelledError:
                break
            except Exception as e:
                logger.error(f"Error processing state update: {e}")
                await asyncio.sleep(1)

    async def _notify_state_change(self, agent_id: str, new_state: AgentState):
        """Notify listeners of state change"""
        if agent_id in self.state_listeners:
            for callback in self.state_listeners[agent_id]:
                try:
                    await callback(agent_id, new_state)
                except Exception as e:
                    logger.error(f"Error in state change callback: {e}")
