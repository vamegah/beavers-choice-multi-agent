# src/core/domain/state.py
"""
Core domain model for state management
"""
import asyncio
import json
from abc import ABC, abstractmethod
from contextlib import asynccontextmanager
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional, Set

from ...config.logging import get_logger
from ..exceptions import StateConflictError, StateError, StateNotFoundError

logger = get_logger(__name__)


@dataclass
class State:
    """State data container"""

    key: str
    data: Dict[str, Any] = field(default_factory=dict)
    version: int = 1
    created_at: datetime = field(default_factory=datetime.now)
    updated_at: datetime = field(default_factory=datetime.now)
    ttl_seconds: Optional[int] = None
    metadata: Dict[str, Any] = field(default_factory=dict)

    def is_expired(self) -> bool:
        """Check if state is expired"""
        if self.ttl_seconds is None:
            return False

        expiry_time = self.updated_at + timedelta(seconds=self.ttl_seconds)
        return datetime.now() > expiry_time

    def update(self, new_data: Dict[str, Any], increment_version: bool = True):
        """Update state data"""
        self.data.update(new_data)
        self.updated_at = datetime.now()
        if increment_version:
            self.version += 1

    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary"""
        return {
            "key": self.key,
            "data": self.data,
            "version": self.version,
            "created_at": self.created_at.isoformat(),
            "updated_at": self.updated_at.isoformat(),
            "ttl_seconds": self.ttl_seconds,
            "metadata": self.metadata,
        }


class StateStore(ABC):
    """Abstract base class for state stores"""

    @abstractmethod
    async def get(self, key: str) -> Optional[State]:
        """Get state by key"""
        pass

    @abstractmethod
    async def set(self, state: State) -> bool:
        """Set state"""
        pass

    @abstractmethod
    async def delete(self, key: str) -> bool:
        """Delete state by key"""
        pass

    @abstractmethod
    async def exists(self, key: str) -> bool:
        """Check if state exists"""
        pass

    @abstractmethod
    async def list_keys(self, pattern: str = "*") -> List[str]:
        """List state keys matching pattern"""
        pass


class StateManager:
    """Manages state with conflict resolution and locking"""

    def __init__(self, store: StateStore):
        self.store = store
        self.locks: Dict[str, asyncio.Lock] = {}
        self._lock = asyncio.Lock()

    @asynccontextmanager
    async def acquire_lock(self, key: str, timeout: float = 10.0):
        """Acquire lock for state key"""
        async with self._lock:
            if key not in self.locks:
                self.locks[key] = asyncio.Lock()

        lock = self.locks[key]

        try:
            # Try to acquire lock with timeout
            await asyncio.wait_for(lock.acquire(), timeout=timeout)
            yield
        except asyncio.TimeoutError:
            raise StateError(f"Timeout acquiring lock for state key: {key}")
        finally:
            if lock.locked():
                lock.release()

    async def get_state(self, key: str, create_if_missing: bool = False) -> State:
        """Get state with optional creation"""
        async with self.acquire_lock(key):
            state = await self.store.get(key)

            if state is None and create_if_missing:
                state = State(key=key)
                await self.store.set(state)

            if state is None:
                raise StateNotFoundError(key)

            return state

    async def update_state(
        self,
        key: str,
        updates: Dict[str, Any],
        expected_version: Optional[int] = None,
        merge_strategy: str = "merge",
    ) -> State:
        """Update state with version checking"""
        async with self.acquire_lock(key):
            state = await self.store.get(key)

            if state is None:
                # Create new state
                state = State(key=key, data=updates)
                await self.store.set(state)
                return state

            # Check version if expected_version is provided
            if expected_version is not None and state.version != expected_version:
                raise StateConflictError(
                    key, [f"Expected version {expected_version}, got {state.version}"]
                )

            # Apply updates based on merge strategy
            if merge_strategy == "replace":
                state.data = updates
            elif merge_strategy == "merge":
                state.update(updates)
            elif merge_strategy == "deep_merge":
                self._deep_merge(state.data, updates)
            else:
                raise StateError(f"Unknown merge strategy: {merge_strategy}")

            await self.store.set(state)
            return state

    def _deep_merge(self, target: Dict[str, Any], source: Dict[str, Any]):
        """Deep merge two dictionaries"""
        for key, value in source.items():
            if (
                key in target
                and isinstance(target[key], dict)
                and isinstance(value, dict)
            ):
                self._deep_merge(target[key], value)
            else:
                target[key] = value

    async def delete_state(self, key: str) -> bool:
        """Delete state"""
        async with self.acquire_lock(key):
            return await self.store.delete(key)

    async def state_exists(self, key: str) -> bool:
        """Check if state exists"""
        return await self.store.exists(key)

    async def list_states(self, pattern: str = "*") -> List[str]:
        """List state keys matching pattern"""
        return await self.store.list_keys(pattern)

    async def get_state_with_metadata(self, key: str) -> Dict[str, Any]:
        """Get state with metadata"""
        state = await self.get_state(key)
        return state.to_dict()

    async def batch_update(
        self, updates: Dict[str, Dict[str, Any]]
    ) -> Dict[str, State]:
        """Batch update multiple states"""
        results = {}

        for key, data in updates.items():
            try:
                state = await self.update_state(key, data)
                results[key] = state
            except Exception as e:
                logger.error(f"Failed to update state {key}: {e}")
                results[key] = None

        return results

    async def cleanup_expired(self) -> int:
        """Cleanup expired states"""
        keys = await self.list_states()
        cleaned = 0

        for key in keys:
            try:
                async with self.acquire_lock(key, timeout=1.0):
                    state = await self.store.get(key)
                    if state and state.is_expired():
                        await self.store.delete(key)
                        cleaned += 1
            except (StateError, asyncio.TimeoutError):
                # Skip if we can't acquire lock
                continue

        return cleaned
