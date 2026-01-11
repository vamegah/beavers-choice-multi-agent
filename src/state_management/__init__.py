"""
State Management Module for Beaver's Choice Paper Company Multi-Agent System
Provides distributed state management, coordination, and persistence for agents.
"""

from .coordination.conflict_resolver import ConflictResolver
from .coordination.consistency_checker import ConsistencyChecker
from .coordination.locks import DistributedLockManager
from .manager.conversation_manager import ConversationManager
from .manager.session_manager import SessionManager
from .manager.state_manager import StateManager
from .persistence.backup_manager import StateBackupManager
from .persistence.snapshot_manager import StateSnapshotManager
from .store.memory_store import InMemoryStateStore
from .store.redis_store import RedisStateStore
from .store.state_store import StateStore

__version__ = "1.0.0"
__all__ = [
    "StateStore",
    "RedisStateStore",
    "InMemoryStateStore",
    "StateManager",
    "SessionManager",
    "ConversationManager",
    "DistributedLockManager",
    "ConflictResolver",
    "ConsistencyChecker",
    "StateBackupManager",
    "StateSnapshotManager",
]
