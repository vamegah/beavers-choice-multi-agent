# src/state_management/coordination/conflict_resolver.py
"""
Conflict resolution for concurrent state modifications.
"""
import asyncio
from datetime import datetime, timezone
from enum import Enum
from typing import Any, Callable, Dict, List, Optional, Tuple

from src.config.logging import get_logger
from src.core.exceptions import ConflictError

logger = get_logger(__name__)


class ConflictResolutionStrategy(Enum):
    """Strategies for resolving conflicts"""

    LAST_WRITE_WINS = "last_write_wins"
    FIRST_WRITE_WINS = "first_write_wins"
    MERGE = "merge"
    MANUAL = "manual"
    REJECT = "reject"
    RETRY = "retry"


class Conflict:
    """Represents a conflict between state versions"""

    def __init__(
        self,
        resource: str,
        current_version: Dict[str, Any],
        incoming_version: Dict[str, Any],
        current_owner: str,
        incoming_owner: str,
        conflict_fields: List[str],
    ):
        self.resource = resource
        self.current_version = current_version
        self.incoming_version = incoming_version
        self.current_owner = current_owner
        self.incoming_owner = incoming_owner
        self.conflict_fields = conflict_fields
        self.timestamp = datetime.now(timezone.utc)
        self.resolved = False
        self.resolution: Optional[Dict[str, Any]] = None

    def to_dict(self) -> Dict[str, Any]:
        """Convert conflict to dictionary"""
        return {
            "resource": self.resource,
            "current_version": self.current_version,
            "incoming_version": self.incoming_version,
            "current_owner": self.current_owner,
            "incoming_owner": self.incoming_owner,
            "conflict_fields": self.conflict_fields,
            "timestamp": self.timestamp.isoformat(),
            "resolved": self.resolved,
            "resolution": self.resolution,
        }


class ConflictResolver:
    """
    Resolves conflicts between concurrent state modifications.
    Supports multiple resolution strategies and custom conflict handlers.
    """

    def __init__(
        self,
        default_strategy: ConflictResolutionStrategy = ConflictResolutionStrategy.LAST_WRITE_WINS,
    ):
        self.default_strategy = default_strategy
        self.custom_handlers: Dict[str, Callable] = {}
        self.conflict_history: List[Conflict] = []
        self.max_history = 1000

    async def resolve(
        self,
        resource: str,
        current_state: Dict[str, Any],
        incoming_state: Dict[str, Any],
        current_owner: str,
        incoming_owner: str,
        strategy: Optional[ConflictResolutionStrategy] = None,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> Tuple[Dict[str, Any], Conflict]:
        """
        Resolve conflict between current and incoming state.

        Returns:
            Tuple of (resolved_state, conflict_object)
        """
        # Detect conflicts
        conflict_fields = self._detect_conflicts(current_state, incoming_state)

        if not conflict_fields:
            # No conflict, incoming state wins
            return incoming_state, Conflict(
                resource=resource,
                current_version=current_state,
                incoming_version=incoming_state,
                current_owner=current_owner,
                incoming_owner=incoming_owner,
                conflict_fields=[],
            )

        # Create conflict object
        conflict = Conflict(
            resource=resource,
            current_version=current_state,
            incoming_version=incoming_state,
            current_owner=current_owner,
            incoming_owner=incoming_owner,
            conflict_fields=conflict_fields,
        )

        # Apply resolution strategy
        resolution_strategy = strategy or self.default_strategy
        resolved_state = await self._apply_strategy(
            resolution_strategy, conflict, metadata
        )

        conflict.resolved = True
        conflict.resolution = {
            "strategy": resolution_strategy.value,
            "resolved_state": resolved_state,
        }

        # Record in history
        self._record_conflict(conflict)

        logger.info(
            f"Resolved conflict for {resource} using {resolution_strategy.value}. "
            f"Conflicts in fields: {conflict_fields}"
        )

        return resolved_state, conflict

    def _detect_conflicts(
        self, current: Dict[str, Any], incoming: Dict[str, Any]
    ) -> List[str]:
        """Detect conflicting fields between two states"""
        conflict_fields = []

        # Check for fields present in both with different values
        for key in set(current.keys()) & set(incoming.keys()):
            if current[key] != incoming[key]:
                conflict_fields.append(key)

        return conflict_fields

    async def _apply_strategy(
        self,
        strategy: ConflictResolutionStrategy,
        conflict: Conflict,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        """Apply conflict resolution strategy"""
        if strategy == ConflictResolutionStrategy.LAST_WRITE_WINS:
            logger.debug(f"Applying LAST_WRITE_WINS for {conflict.resource}")
            return conflict.incoming_version

        elif strategy == ConflictResolutionStrategy.FIRST_WRITE_WINS:
            logger.debug(f"Applying FIRST_WRITE_WINS for {conflict.resource}")
            return conflict.current_version

        elif strategy == ConflictResolutionStrategy.MERGE:
            logger.debug(f"Applying MERGE strategy for {conflict.resource}")
            return await self._merge_states(
                conflict.current_version,
                conflict.incoming_version,
                conflict.conflict_fields,
                metadata,
            )

        elif strategy == ConflictResolutionStrategy.REJECT:
            logger.warning(f"Rejecting conflicting update for {conflict.resource}")
            raise ConflictError(
                f"Conflict detected for {conflict.resource}. "
                f"Conflicting fields: {conflict.conflict_fields}. "
                f"Current owner: {conflict.current_owner}, "
                f"Incoming owner: {conflict.incoming_owner}"
            )

        elif strategy == ConflictResolutionStrategy.RETRY:
            logger.info(f"RETRY strategy applied for {conflict.resource}")
            # Return incoming version and let the caller handle retry logic
            # Metadata can include retry_count and other retry-specific info
            retry_count = metadata.get("retry_count", 0) if metadata else 0
            max_retries = metadata.get("max_retries", 3) if metadata else 3

            if retry_count >= max_retries:
                logger.error(
                    f"Max retries ({max_retries}) reached for {conflict.resource}. "
                    f"Falling back to LAST_WRITE_WINS"
                )
                return conflict.incoming_version

            logger.debug(f"Retry attempt {retry_count + 1}/{max_retries}")
            return conflict.incoming_version

        elif strategy == ConflictResolutionStrategy.MANUAL:
            logger.warning(
                f"Manual resolution required for {conflict.resource}. "
                f"Conflicting fields: {conflict.conflict_fields}. "
                f"Current owner: {conflict.current_owner}, "
                f"Incoming owner: {conflict.incoming_owner}"
            )
            # Store conflict for manual review
            conflict.resolved = False
            # Return current state to maintain consistency until manual resolution
            return conflict.current_version

        else:
            logger.warning(
                f"Unknown strategy {strategy} for {conflict.resource}. "
                f"Defaulting to LAST_WRITE_WINS"
            )
            return conflict.incoming_version

    async def _merge_states(
        self,
        current: Dict[str, Any],
        incoming: Dict[str, Any],
        conflict_fields: List[str],
        metadata: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        """Merge two conflicting states"""
        merged = current.copy()
        merged.update(incoming)

        # For conflicting fields, apply merge logic
        for field in conflict_fields:
            # Try to use custom handler if registered
            if field in self.custom_handlers:
                handler = self.custom_handlers[field]
                try:
                    merged[field] = await handler(
                        current[field], incoming[field], metadata
                    )
                except Exception as e:
                    logger.error(f"Custom handler for {field} failed: {e}")
                    # Fall back to incoming value
                    merged[field] = incoming[field]
            else:
                # Default merge logic based on type
                merged[field] = self._default_merge(current[field], incoming[field])

        return merged

    def _default_merge(self, current_val: Any, incoming_val: Any) -> Any:
        """Default merge logic for different types"""
        # For lists, concatenate and deduplicate
        if isinstance(current_val, list) and isinstance(incoming_val, list):
            combined = current_val + incoming_val
            # Simple deduplication for primitive types
            if all(isinstance(x, (str, int, float, bool)) for x in combined):
                return list(dict.fromkeys(combined))
            return combined

        # For dicts, recursive merge
        elif isinstance(current_val, dict) and isinstance(incoming_val, dict):
            merged = current_val.copy()
            for key, val in incoming_val.items():
                if (
                    key in merged
                    and isinstance(merged[key], dict)
                    and isinstance(val, dict)
                ):
                    merged[key] = self._default_merge(merged[key], val)
                else:
                    merged[key] = val
            return merged

        # For sets, union
        elif isinstance(current_val, set) and isinstance(incoming_val, set):
            return current_val.union(incoming_val)

        # Default: incoming wins
        return incoming_val

    def register_handler(self, field: str, handler: Callable):
        """Register custom conflict handler for a specific field"""
        self.custom_handlers[field] = handler
        logger.debug(f"Registered custom conflict handler for field: {field}")

    def _record_conflict(self, conflict: Conflict):
        """Record conflict in history"""
        self.conflict_history.append(conflict)

        # Trim history if needed
        if len(self.conflict_history) > self.max_history:
            self.conflict_history = self.conflict_history[-self.max_history :]

    async def get_conflict_stats(self) -> Dict[str, Any]:
        """Get conflict resolution statistics"""
        total = len(self.conflict_history)
        resolved = sum(1 for c in self.conflict_history if c.resolved)

        # Count by strategy
        strategies = {}
        for conflict in self.conflict_history:
            if conflict.resolved and conflict.resolution:
                strategy = conflict.resolution.get("strategy", "unknown")
                strategies[strategy] = strategies.get(strategy, 0) + 1

        return {
            "total_conflicts": total,
            "resolved_conflicts": resolved,
            "unresolved_conflicts": total - resolved,
            "resolution_rate": resolved / total if total > 0 else 0,
            "strategies_used": strategies,
            "custom_handlers_registered": len(self.custom_handlers),
        }

    async def get_recent_conflicts(self, limit: int = 10) -> List[Dict[str, Any]]:
        """Get recent conflicts"""
        recent = self.conflict_history[-limit:] if self.conflict_history else []
        return [c.to_dict() for c in recent]
