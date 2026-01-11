# src/state_management/persistence/snapshot_manager.py
"""
State snapshot management for point-in-time recovery.
"""
import asyncio
import json
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional

from src.config.logging import get_logger
from src.core.exceptions import SnapshotError
from src.state_management.store.state_store import StateStore, StateType

logger = get_logger(__name__)


class Snapshot:
    """Represents a point-in-time state snapshot"""

    def __init__(
        self,
        snapshot_id: str,
        timestamp: datetime,
        description: Optional[str] = None,
        metadata: Optional[Dict[str, Any]] = None,
    ):
        self.snapshot_id = snapshot_id
        self.timestamp = timestamp
        self.description = description
        self.metadata = metadata or {}
        self.data: Dict[str, Any] = {}

    def add_state_data(self, state_type: StateType, key: str, data: Dict[str, Any]):
        """Add state data to snapshot"""
        if state_type.value not in self.data:
            self.data[state_type.value] = {}
        self.data[state_type.value][key] = data

    def to_dict(self) -> Dict[str, Any]:
        """Convert snapshot to dictionary"""
        return {
            "snapshot_id": self.snapshot_id,
            "timestamp": self.timestamp.isoformat(),
            "description": self.description,
            "metadata": self.metadata,
            "data": self.data,
        }


class StateSnapshotManager:
    """
    Manages state snapshots for point-in-time recovery and rollback.
    """

    def __init__(
        self,
        state_store: StateStore,
        max_snapshots: int = 100,
        auto_snapshot_interval: int = 3600,  # 1 hour
    ):
        self.state_store = state_store
        self.max_snapshots = max_snapshots
        self.auto_snapshot_interval = auto_snapshot_interval

        self.snapshots: Dict[str, Snapshot] = {}
        self.auto_snapshot_task: Optional[asyncio.Task] = None
        self.is_running = False

    async def create_snapshot(
        self,
        description: Optional[str] = None,
        state_types: Optional[List[StateType]] = None,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> str:
        """Create a new state snapshot"""
        snapshot_id = f"snapshot_{datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%S')}"

        try:
            logger.info(f"Creating snapshot {snapshot_id}")

            snapshot = Snapshot(
                snapshot_id=snapshot_id,
                timestamp=datetime.now(timezone.utc),
                description=description,
                metadata=metadata or {},
            )

            # Determine which state types to snapshot
            if state_types is None:
                state_types = list(StateType)

            # Collect snapshot data
            for state_type in state_types:
                try:
                    keys = await self.state_store.list_keys(state_type, "*")

                    for key in keys:
                        data = await self.state_store.get_state(state_type, key)
                        if data:
                            snapshot.add_state_data(state_type, key, data)

                    logger.debug(f"Snapshotted {len(keys)} keys for {state_type.value}")

                except Exception as e:
                    logger.error(f"Failed to snapshot {state_type.value}: {e}")

            # Store snapshot
            self.snapshots[snapshot_id] = snapshot

            # Enforce maximum snapshots
            await self._enforce_max_snapshots()

            logger.info(
                f"Created snapshot {snapshot_id} with {sum(len(d) for d in snapshot.data.values())} entries"
            )
            return snapshot_id

        except Exception as e:
            logger.error(f"Failed to create snapshot: {e}")
            raise SnapshotError(f"Failed to create snapshot: {e}")

    async def restore_snapshot(
        self,
        snapshot_id: str,
        state_types: Optional[List[StateType]] = None,
        overwrite: bool = True,
    ) -> bool:
        """Restore state from a snapshot"""
        try:
            if snapshot_id not in self.snapshots:
                raise SnapshotError(f"Snapshot {snapshot_id} not found")

            snapshot = self.snapshots[snapshot_id]

            logger.info(f"Restoring from snapshot {snapshot_id}")

            # Determine which state types to restore
            if state_types is None:
                state_types = [StateType(st) for st in snapshot.data.keys()]

            restored_count = 0
            for state_type_value, state_data in snapshot.data.items():
                state_type = StateType(state_type_value)

                if state_type in state_types:
                    for key, data in state_data.items():
                        try:
                            # Check if key already exists
                            existing = await self.state_store.get_state(state_type, key)

                            if existing and not overwrite:
                                logger.warning(
                                    f"Skipping existing key {key} for {state_type_value}"
                                )
                                continue

                            # Restore the state
                            await self.state_store.save_state(state_type, key, data)
                            restored_count += 1

                        except Exception as e:
                            logger.error(
                                f"Failed to restore {state_type_value}:{key}: {e}"
                            )

            logger.info(
                f"Restored {restored_count} entries from snapshot {snapshot_id}"
            )
            return True

        except Exception as e:
            logger.error(f"Failed to restore snapshot {snapshot_id}: {e}")
            return False

    async def delete_snapshot(self, snapshot_id: str) -> bool:
        """Delete a snapshot"""
        try:
            if snapshot_id in self.snapshots:
                del self.snapshots[snapshot_id]
                logger.info(f"Deleted snapshot {snapshot_id}")
                return True
            return False
        except Exception as e:
            logger.error(f"Failed to delete snapshot {snapshot_id}: {e}")
            return False

    async def list_snapshots(
        self, sort_by: str = "timestamp", descending: bool = True
    ) -> List[Dict[str, Any]]:
        """List all snapshots"""
        snapshots_list = []

        for snapshot_id, snapshot in self.snapshots.items():
            snapshot_info = snapshot.to_dict()
            snapshot_info["entry_count"] = sum(len(d) for d in snapshot.data.values())
            snapshots_list.append(snapshot_info)

        # Sort
        if sort_by == "timestamp":
            snapshots_list.sort(key=lambda x: x["timestamp"], reverse=descending)
        elif sort_by == "entry_count":
            snapshots_list.sort(key=lambda x: x["entry_count"], reverse=descending)

        return snapshots_list

    async def get_snapshot(self, snapshot_id: str) -> Optional[Dict[str, Any]]:
        """Get snapshot details"""
        if snapshot_id in self.snapshots:
            snapshot = self.snapshots[snapshot_id]
            info = snapshot.to_dict()
            info["entry_count"] = sum(len(d) for d in snapshot.data.values())
            return info
        return None

    async def start_auto_snapshots(self):
        """Start automatic snapshot creation"""
        if self.is_running:
            return

        self.is_running = True
        self.auto_snapshot_task = asyncio.create_task(self._auto_snapshot_loop())
        logger.info("Started automatic snapshot creation")

    async def stop_auto_snapshots(self):
        """Stop automatic snapshot creation"""
        self.is_running = False
        if self.auto_snapshot_task:
            self.auto_snapshot_task.cancel()
            try:
                await self.auto_snapshot_task
            except asyncio.CancelledError:
                pass
        logger.info("Stopped automatic snapshot creation")

    async def _auto_snapshot_loop(self):
        """Background task for automatic snapshots"""
        while self.is_running:
            try:
                await asyncio.sleep(self.auto_snapshot_interval)

                # Create automatic snapshot
                snapshot_id = await self.create_snapshot(
                    description="Automatic snapshot",
                    metadata={"auto": True, "interval": self.auto_snapshot_interval},
                )

                logger.debug(f"Created automatic snapshot: {snapshot_id}")

            except asyncio.CancelledError:
                break
            except Exception as e:
                logger.error(f"Error in auto-snapshot loop: {e}")
                await asyncio.sleep(60)

    async def _enforce_max_snapshots(self):
        """Enforce maximum number of snapshots"""
        if len(self.snapshots) > self.max_snapshots:
            # Sort by timestamp (oldest first)
            sorted_snapshots = sorted(
                self.snapshots.items(), key=lambda x: x[1].timestamp
            )

            # Delete oldest snapshots
            to_delete = len(self.snapshots) - self.max_snapshots
            for i in range(to_delete):
                snapshot_id, _ = sorted_snapshots[i]
                await self.delete_snapshot(snapshot_id)

            logger.info(
                f"Deleted {to_delete} old snapshots to enforce limit of {self.max_snapshots}"
            )

    async def find_snapshot_by_time(
        self, target_time: datetime, tolerance_seconds: int = 300
    ) -> Optional[str]:
        """Find snapshot closest to a specific time"""
        closest_snapshot = None
        closest_diff = None

        for snapshot_id, snapshot in self.snapshots.items():
            diff = abs((snapshot.timestamp - target_time).total_seconds())

            if diff <= tolerance_seconds:
                if closest_diff is None or diff < closest_diff:
                    closest_diff = diff
                    closest_snapshot = snapshot_id

        return closest_snapshot

    async def get_snapshot_stats(self) -> Dict[str, Any]:
        """Get snapshot manager statistics"""
        total_entries = sum(
            sum(len(d) for d in snapshot.data.values())
            for snapshot in self.snapshots.values()
        )

        return {
            "total_snapshots": len(self.snapshots),
            "max_snapshots": self.max_snapshots,
            "total_entries": total_entries,
            "auto_snapshot_enabled": self.is_running,
            "auto_snapshot_interval": self.auto_snapshot_interval,
            "oldest_snapshot": (
                min(s.timestamp for s in self.snapshots.values()).isoformat()
                if self.snapshots
                else None
            ),
            "newest_snapshot": (
                max(s.timestamp for s in self.snapshots.values()).isoformat()
                if self.snapshots
                else None
            ),
        }
