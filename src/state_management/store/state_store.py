# src/state_management/store/state_store.py
"""
Abstract base class for state store implementations.
"""
import asyncio
import json
import uuid
from abc import ABC, abstractmethod
from datetime import datetime, timedelta, timezone
from enum import Enum
from typing import Any, Dict, List, Optional, Set

from src.config.logging import get_logger
from src.core.exceptions import LockAcquisitionError, StateStoreError

logger = get_logger(__name__)


class StateType(Enum):
    """Types of state that can be stored"""

    AGENT_STATE = "agent_state"
    SESSION_STATE = "session_state"
    CONVERSATION_STATE = "conversation_state"
    WORKFLOW_STATE = "workflow_state"
    RESOURCE_STATE = "resource_state"
    SYSTEM_STATE = "system_state"


class StateStore(ABC):
    """
    Abstract state store interface for multi-agent systems.
    Provides CRUD operations for agent states with support for locking and transactions.
    """

    def __init__(self, namespace: str = "default"):
        self.namespace = namespace
        self.connected = False

    @abstractmethod
    async def connect(self) -> bool:
        """Connect to the state store backend"""
        pass

    @abstractmethod
    async def disconnect(self) -> bool:
        """Disconnect from the state store backend"""
        pass

    @abstractmethod
    async def save_state(
        self,
        state_type: StateType,
        key: str,
        state: Dict[str, Any],
        ttl: Optional[int] = None,
        version: Optional[int] = None,
    ) -> bool:
        """Save state with optional TTL and version control"""
        pass

    @abstractmethod
    async def get_state(
        self, state_type: StateType, key: str
    ) -> Optional[Dict[str, Any]]:
        """Retrieve state by key"""
        pass

    @abstractmethod
    async def delete_state(self, state_type: StateType, key: str) -> bool:
        """Delete state by key"""
        pass

    @abstractmethod
    async def list_keys(self, state_type: StateType, pattern: str = "*") -> List[str]:
        """List keys matching pattern for a state type"""
        pass

    @abstractmethod
    async def acquire_lock(self, resource: str, owner: str, ttl: int = 30) -> bool:
        """Acquire a distributed lock on a resource"""
        pass

    @abstractmethod
    async def release_lock(self, resource: str, owner: str) -> bool:
        """Release a distributed lock on a resource"""
        pass

    @abstractmethod
    async def check_lock(self, resource: str) -> Optional[str]:
        """Check who owns a lock on a resource"""
        pass

    async def save_agent_state(
        self, agent_id: str, state: Dict[str, Any], ttl: Optional[int] = 3600
    ) -> bool:
        """Save agent state with proper namespacing"""
        key = f"agent:{agent_id}"
        return await self.save_state(StateType.AGENT_STATE, key, state, ttl)

    async def get_agent_state(self, agent_id: str) -> Optional[Dict[str, Any]]:
        """Get agent state"""
        key = f"agent:{agent_id}"
        return await self.get_state(StateType.AGENT_STATE, key)

    async def save_session(
        self, session_id: str, session_data: Dict[str, Any], ttl: Optional[int] = 86400
    ) -> bool:
        """Save session data"""
        key = f"session:{session_id}"
        return await self.save_state(StateType.SESSION_STATE, key, session_data, ttl)

    async def get_session(self, session_id: str) -> Optional[Dict[str, Any]]:
        """Get session data"""
        key = f"session:{session_id}"
        return await self.get_state(StateType.SESSION_STATE, key)

    async def save_conversation(
        self,
        conversation_id: str,
        messages: List[Dict[str, Any]],
        ttl: Optional[int] = 604800,  # 7 days
    ) -> bool:
        """Save conversation history"""
        key = f"conversation:{conversation_id}"
        state = {
            "messages": messages,
            "last_updated": datetime.now(timezone.utc).isoformat(),
            "message_count": len(messages),
        }
        return await self.save_state(StateType.CONVERSATION_STATE, key, state, ttl)

    async def append_to_conversation(
        self, conversation_id: str, message: Dict[str, Any]
    ) -> bool:
        """Append a message to conversation history"""
        conversation = await self.get_conversation(conversation_id)
        if conversation:
            conversation["messages"].append(message)
            conversation["last_updated"] = datetime.now(timezone.utc).isoformat()
            conversation["message_count"] = len(conversation["messages"])
        else:
            conversation = {
                "messages": [message],
                "last_updated": datetime.utcnow().isoformat(),
                "message_count": 1,
            }

        key = f"conversation:{conversation_id}"
        return await self.save_state(
            StateType.CONVERSATION_STATE, key, conversation, ttl=604800
        )

    async def save_workflow_execution(
        self,
        execution_id: str,
        execution_state: Dict[str, Any],
        ttl: Optional[int] = 86400,
    ) -> bool:
        """Save workflow execution state"""
        key = f"execution:{execution_id}"
        state = {
            **execution_state,
            "execution_id": execution_id,
            "last_updated": datetime.now(timezone.utc).isoformat(),
        }
        return await self.save_state(StateType.WORKFLOW_STATE, key, state, ttl)

    async def delete_workflow_execution(self, execution_id: str) -> bool:
        """Delete workflow execution state by ID"""
        key = f"execution:{execution_id}"
        return await self.delete_state(StateType.WORKFLOW_STATE, key)

    async def save_workflow_definition(
        self, workflow_id: str, definition: Dict[str, Any], ttl: Optional[int] = None
    ) -> bool:
        """Save workflow definition"""
        key = f"workflow:{workflow_id}"
        return await self.save_state(StateType.WORKFLOW_STATE, key, definition, ttl)

    async def get_workflow_definition(
        self, workflow_id: str
    ) -> Optional[Dict[str, Any]]:
        """Get workflow definition by ID"""
        key = f"workflow:{workflow_id}"
        return await self.get_state(StateType.WORKFLOW_STATE, key)

    async def list_workflows(self) -> List[str]:
        """List all workflow IDs"""
        keys = await self.list_keys(StateType.WORKFLOW_STATE, "workflow:*")
        return [key.replace("workflow:", "") for key in keys]

    async def get_workflow_execution(
        self, execution_id: str
    ) -> Optional[Dict[str, Any]]:
        """Get workflow execution state by ID"""
        key = f"execution:{execution_id}"
        return await self.get_state(StateType.WORKFLOW_STATE, key)

    async def delete_workflow_definition(self, workflow_id: str) -> bool:
        """Delete workflow definition by ID"""
        key = f"workflow:{workflow_id}"
        return await self.delete_state(StateType.WORKFLOW_STATE, key)

    async def get_conversation(self, conversation_id: str) -> Optional[Dict[str, Any]]:
        """Get conversation history"""
        key = f"conversation:{conversation_id}"
        return await self.get_state(StateType.CONVERSATION_STATE, key)

    async def increment_counter(self, counter_name: str, increment: int = 1) -> int:
        """Increment a counter atomically"""
        key = f"counter:{counter_name}"
        lock_key = f"lock:counter:{counter_name}"

        # Acquire lock
        lock_owner = str(uuid.uuid4())
        if not await self.acquire_lock(lock_key, lock_owner, ttl=10):
            raise LockAcquisitionError(
                f"Failed to acquire lock for counter: {counter_name}"
            )

        try:
            # Get current value
            state = await self.get_state(StateType.SYSTEM_STATE, key)
            current_value = state.get("value", 0) if state else 0

            # Increment
            new_value = current_value + increment
            await self.save_state(
                StateType.SYSTEM_STATE,
                key,
                {
                    "value": new_value,
                    "last_updated": datetime.now(timezone.utc).isoformat(),
                },
                ttl=86400,
            )

            return new_value
        finally:
            # Release lock
            await self.release_lock(lock_key, lock_owner)

    async def create_transaction(self) -> "StateTransaction":
        """Create a transaction for atomic operations"""
        return StateTransaction(self)

    async def ping(self) -> bool:
        """Check if store is reachable"""
        try:
            test_key = f"ping:{uuid.uuid4().hex[:8]}"
            await self.save_state(
                StateType.SYSTEM_STATE,
                test_key,
                {"ping": datetime.now(timezone.utc).isoformat()},
                ttl=10,
            )
            await self.get_state(StateType.SYSTEM_STATE, test_key)
            await self.delete_state(StateType.SYSTEM_STATE, test_key)
            return True
        except Exception as e:
            logger.error(f"State store ping failed: {e}")
            return False


class StateTransaction:
    """Transaction context for atomic state operations"""

    def __init__(self, store: StateStore):
        self.store = store
        self.operations: List[Dict[str, Any]] = []
        self.locks_acquired: List[tuple] = []

    async def __aenter__(self):
        return self

    async def __aexit__(self, exc_type, exc_val, exc_tb):
        if exc_type is not None:
            await self.rollback()
        else:
            await self.commit()

    def add_operation(self, operation: str, state_type: StateType, key: str, **kwargs):
        """Add an operation to the transaction"""
        self.operations.append(
            {"operation": operation, "state_type": state_type, "key": key, **kwargs}
        )

    async def acquire_lock_for_operation(self, resource: str, ttl: int = 30):
        """Acquire lock for a resource"""
        owner = f"transaction_{uuid.uuid4().hex[:8]}"
        if await self.store.acquire_lock(resource, owner, ttl):
            self.locks_acquired.append((resource, owner))
            return True
        return False

    async def commit(self) -> bool:
        """Commit all operations atomically"""
        try:
            # Execute all operations
            for op in self.operations:
                if op["operation"] == "save":
                    await self.store.save_state(
                        op["state_type"],
                        op["key"],
                        op["state"],
                        op.get("ttl"),
                        op.get("version"),
                    )
                elif op["operation"] == "delete":
                    await self.store.delete_state(op["state_type"], op["key"])

            # Release all locks
            for resource, owner in self.locks_acquired:
                await self.store.release_lock(resource, owner)

            self.operations.clear()
            self.locks_acquired.clear()
            return True

        except Exception as e:
            logger.error(f"Transaction commit failed: {e}")
            await self.rollback()
            return False

    async def rollback(self):
        """Rollback all operations"""
        # Release all locks
        for resource, owner in self.locks_acquired:
            try:
                await self.store.release_lock(resource, owner)
            except Exception as e:
                logger.error(f"Failed to release lock during rollback: {e}")

        self.operations.clear()
        self.locks_acquired.clear()
