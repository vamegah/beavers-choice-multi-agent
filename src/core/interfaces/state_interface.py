# src/core/interfaces/state_interface.py
"""
Interfaces for state management
"""
from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Any, Dict, List, Optional

from ..domain.state import State
from ..exceptions import StateError


@dataclass
class StateConfig:
    """Configuration for state management"""

    ttl_seconds: Optional[int] = None
    max_size_bytes: int = 1024 * 1024  # 1 MB
    persist_on_complete: bool = True
    backup_enabled: bool = False
    backup_interval_seconds: int = 3600  # 1 hour


class StateStoreInterface(ABC):
    """Interface for state storage backends"""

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

    @abstractmethod
    async def clear(self) -> int:
        """Clear all states (returns number cleared)"""
        pass

    @abstractmethod
    async def get_stats(self) -> Dict[str, Any]:
        """Get storage statistics"""
        pass


class StateInterface(ABC):
    """High-level state management interface"""

    @abstractmethod
    async def get_state(self, key: str, create_if_missing: bool = False) -> State:
        """Get state with optional creation"""
        pass

    @abstractmethod
    async def update_state(
        self,
        key: str,
        updates: Dict[str, Any],
        expected_version: Optional[int] = None,
        merge_strategy: str = "merge",
    ) -> State:
        """Update state with version checking"""
        pass

    @abstractmethod
    async def delete_state(self, key: str) -> bool:
        """Delete state"""
        pass

    @abstractmethod
    async def state_exists(self, key: str) -> bool:
        """Check if state exists"""
        pass

    @abstractmethod
    async def list_states(self, pattern: str = "*") -> List[str]:
        """List state keys matching pattern"""
        pass

    @abstractmethod
    async def acquire_lock(self, key: str, timeout: float = 10.0):
        """Acquire lock for state key (context manager)"""
        pass

    @abstractmethod
    async def cleanup_expired(self) -> int:
        """Cleanup expired states"""
        pass

    @abstractmethod
    async def backup_state(self, key: str) -> Optional[str]:
        """Create backup of state"""
        pass

    @abstractmethod
    async def restore_state(self, key: str, backup_id: str) -> bool:
        """Restore state from backup"""
        pass
