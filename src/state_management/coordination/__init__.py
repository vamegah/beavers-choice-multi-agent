"""
Coordination components for managing distributed state.
"""

from .conflict_resolver import ConflictResolutionStrategy, ConflictResolver
from .consistency_checker import ConsistencyChecker, ConsistencyViolation
from .locks import DistributedLockManager, ResourceLock

__all__ = [
    "DistributedLockManager",
    "ResourceLock",
    "ConflictResolver",
    "ConflictResolutionStrategy",
    "ConsistencyChecker",
    "ConsistencyViolation",
]
