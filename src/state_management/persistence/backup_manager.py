# src/state_management/persistence/backup_manager.py
"""
State backup and recovery management.
"""
import asyncio
import gzip
import json
import os
from datetime import datetime, timedelta, timezone
from enum import Enum
from typing import Any, Dict, List, Optional

from src.config.logging import get_logger
from src.core.exceptions import BackupError, RestoreError
from src.state_management.store.state_store import StateStore, StateType

logger = get_logger(__name__)


class BackupStrategy(Enum):
    """Backup strategies"""

    FULL = "full"
    INCREMENTAL = "incremental"
    DIFFERENTIAL = "differential"


class BackupMetadata:
    """Metadata for a backup"""

    def __init__(
        self,
        backup_id: str,
        timestamp: datetime,
        strategy: BackupStrategy,
        size_bytes: int,
        state_types: List[StateType],
        checksum: Optional[str] = None,
    ):
        self.backup_id = backup_id
        self.timestamp = timestamp
        self.strategy = strategy
        self.size_bytes = size_bytes
        self.state_types = state_types
        self.checksum = checksum

    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary"""
        return {
            "backup_id": self.backup_id,
            "timestamp": self.timestamp.isoformat(),
            "strategy": self.strategy.value,
            "size_bytes": self.size_bytes,
            "state_types": [st.value for st in self.state_types],
            "checksum": self.checksum,
        }


class StateBackupManager:
    """
    Manages backup and restore operations for state data.
    Supports different backup strategies and compression.
    """

    def __init__(
        self,
        state_store: StateStore,
        backup_dir: str = "./backups",
        retention_days: int = 30,
        compression: bool = True,
    ):
        self.state_store = state_store
        self.backup_dir = backup_dir
        self.retention_days = retention_days
        self.compression = compression

        # Ensure backup directory exists
        os.makedirs(self.backup_dir, exist_ok=True)

        self.backup_metadata: Dict[str, BackupMetadata] = {}
        self._load_metadata()

    def _load_metadata(self):
        """Load backup metadata from disk"""
        metadata_file = os.path.join(self.backup_dir, "backup_metadata.json")
        if os.path.exists(metadata_file):
            try:
                with open(metadata_file, "r") as f:
                    data = json.load(f)
                    for backup_id, backup_data in data.items():
                        metadata = BackupMetadata(
                            backup_id=backup_id,
                            timestamp=datetime.fromisoformat(backup_data["timestamp"]),
                            strategy=BackupStrategy(backup_data["strategy"]),
                            size_bytes=backup_data["size_bytes"],
                            state_types=[
                                StateType(st) for st in backup_data["state_types"]
                            ],
                            checksum=backup_data.get("checksum"),
                        )
                        self.backup_metadata[backup_id] = metadata
            except Exception as e:
                logger.error(f"Failed to load backup metadata: {e}")

    def _save_metadata(self):
        """Save backup metadata to disk"""
        metadata_file = os.path.join(self.backup_dir, "backup_metadata.json")
        try:
            data = {k: v.to_dict() for k, v in self.backup_metadata.items()}
            with open(metadata_file, "w") as f:
                json.dump(data, f, indent=2)
        except Exception as e:
            logger.error(f"Failed to save backup metadata: {e}")

    async def get_backup_status(self) -> Dict[str, Any]:
        """Get current backup status and health information"""
        try:
            stats = await self.get_backup_stats()
            backups = await self.list_backups(include_expired=False)

            # Find most recent backup
            most_recent = None
            if backups:
                most_recent = backups[0]

            # Calculate time since last backup
            time_since_last = None
            if most_recent:
                last_backup_time = datetime.fromisoformat(most_recent["timestamp"])
            time_since_last = datetime.now(timezone.utc) - last_backup_time

            # Determine health status
            health_status = "healthy"
            warnings = []

            if not backups:
                health_status = "warning"
                warnings.append("No backups found")
            elif time_since_last and time_since_last.days > 7:
                health_status = "warning"
                warnings.append(f"Last backup was {time_since_last.days} days ago")

            if stats["expired_backups"] > 0:
                warnings.append(
                    f"{stats['expired_backups']} expired backups need cleanup"
                )

            return {
                "health_status": health_status,
                "warnings": warnings,
                "total_backups": stats["total_backups"],
                "total_size_mb": stats["total_size_mb"],
                "most_recent_backup": most_recent,
                "time_since_last_backup_hours": time_since_last.total_seconds() / 3600
                if time_since_last
                else None,
                "expired_backups": stats["expired_backups"],
                "retention_days": self.retention_days,
            }

        except Exception as e:
            logger.error(f"Failed to get backup status: {e}")
            return {
                "health_status": "error",
                "warnings": [f"Failed to get status: {str(e)}"],
                "error": str(e),
            }

    async def create_backup(
        self,
        strategy: BackupStrategy = BackupStrategy.FULL,
        state_types: Optional[List[StateType]] = None,
        description: Optional[str] = None,
    ) -> str:
        """Create a backup of state data"""
        backup_id = f"backup_{datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%S')}"

        try:
            logger.info(f"Starting backup {backup_id} with strategy {strategy.value}")

            # Determine which state types to backup
            if state_types is None:
                state_types = list(StateType)

            # Collect data
            backup_data = await self._collect_backup_data(strategy, state_types)

            # Create backup file
            backup_path = await self._write_backup_file(
                backup_id, backup_data, description
            )

            # Calculate checksum
            import hashlib

            with open(backup_path, "rb") as f:
                checksum = hashlib.md5(f.read()).hexdigest()

            # Create metadata
            metadata = BackupMetadata(
                backup_id=backup_id,
                timestamp=datetime.now(timezone.utc),
                strategy=strategy,
                size_bytes=os.path.getsize(backup_path),
                state_types=state_types,
                checksum=checksum,
            )

            # Save metadata
            self.backup_metadata[backup_id] = metadata
            self._save_metadata()

            logger.info(f"Created backup {backup_id} ({metadata.size_bytes} bytes)")
            return backup_id

        except Exception as e:
            logger.error(f"Failed to create backup {backup_id}: {e}")
            raise BackupError(f"Failed to create backup: {e}")

    async def _collect_backup_data(
        self, strategy: BackupStrategy, state_types: List[StateType]
    ) -> Dict[str, Any]:
        """Collect data for backup"""
        backup_data = {
            "strategy": strategy.value,
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "state_types": [st.value for st in state_types],
            "data": {},
        }

        for state_type in state_types:
            try:
                # Get all keys for this state type
                keys = await self.state_store.list_keys(state_type, "*")

                # Get data for each key
                state_data = {}
                for key in keys:
                    data = await self.state_store.get_state(state_type, key)
                    if data:
                        state_data[key] = data

                backup_data["data"][state_type.value] = state_data

                logger.debug(
                    f"Collected {len(state_data)} entries for {state_type.value}"
                )

            except Exception as e:
                logger.error(f"Failed to collect data for {state_type.value}: {e}")
                # Continue with other state types

        return backup_data

    async def _write_backup_file(
        self, backup_id: str, data: Dict[str, Any], description: Optional[str] = None
    ) -> str:
        """Write backup data to file"""
        if description:
            data["description"] = description

        # Determine file extension
        extension = ".json.gz" if self.compression else ".json"
        backup_filename = f"{backup_id}{extension}"
        backup_path = os.path.join(self.backup_dir, backup_filename)

        try:
            if self.compression:
                with gzip.open(backup_path, "wt", encoding="utf-8") as f:
                    json.dump(data, f, indent=2)
            else:
                with open(backup_path, "w") as f:
                    json.dump(data, f, indent=2)

            return backup_path

        except Exception as e:
            logger.error(f"Failed to write backup file {backup_path}: {e}")
            raise BackupError(f"Failed to write backup file: {e}")

    async def restore_backup(
        self,
        backup_id: str,
        state_types: Optional[List[StateType]] = None,
        overwrite: bool = True,
    ) -> bool:
        """Restore state from a backup"""
        try:
            # Check if backup exists
            if backup_id not in self.backup_metadata:
                raise RestoreError(f"Backup {backup_id} not found")

            metadata = self.backup_metadata[backup_id]

            # Load backup data
            backup_data = await self._load_backup_file(backup_id)
            if not backup_data:
                raise RestoreError(f"Failed to load backup data for {backup_id}")

            logger.info(f"Starting restore from backup {backup_id}")

            # Determine which state types to restore
            restore_state_types = state_types or metadata.state_types

            # Restore data
            restored_count = 0
            for state_type_value, state_data in backup_data.get("data", {}).items():
                state_type = StateType(state_type_value)

                if state_type in restore_state_types:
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

            logger.info(f"Restored {restored_count} entries from backup {backup_id}")
            return True

        except Exception as e:
            logger.error(f"Failed to restore backup {backup_id}: {e}")
            return False

    async def _load_backup_file(self, backup_id: str) -> Optional[Dict[str, Any]]:
        """Load backup data from file"""
        # Try compressed first
        compressed_path = os.path.join(self.backup_dir, f"{backup_id}.json.gz")
        uncompressed_path = os.path.join(self.backup_dir, f"{backup_id}.json")

        try:
            if os.path.exists(compressed_path):
                with gzip.open(compressed_path, "rt", encoding="utf-8") as f:
                    return json.load(f)
            elif os.path.exists(uncompressed_path):
                with open(uncompressed_path, "r") as f:
                    return json.load(f)
            else:
                logger.error(f"Backup file not found for {backup_id}")
                return None

        except Exception as e:
            logger.error(f"Failed to load backup file for {backup_id}: {e}")
            return None

    async def list_backups(self, include_expired: bool = False) -> List[Dict[str, Any]]:
        """List all available backups"""
        backups = []
        now = datetime.now(timezone.utc)

        for backup_id, metadata in self.backup_metadata.items():
            age = now - metadata.timestamp

            if not include_expired and age.days > self.retention_days:
                continue

            backup_info = metadata.to_dict()
            backup_info["age_days"] = age.days
            backup_info["expired"] = age.days > self.retention_days

            backups.append(backup_info)

        return sorted(backups, key=lambda x: x["timestamp"], reverse=True)

    async def cleanup_old_backups(self) -> int:
        """Remove backups older than retention period"""
        deleted_count = 0
        now = datetime.now(timezone.utc)

        expired_backups = []
        for backup_id, metadata in self.backup_metadata.items():
            age = now - metadata.timestamp
            if age.days > self.retention_days:
                expired_backups.append(backup_id)

        for backup_id in expired_backups:
            if await self.delete_backup(backup_id):
                deleted_count += 1

        if deleted_count > 0:
            logger.info(f"Cleaned up {deleted_count} old backups")

        return deleted_count

    async def delete_backup(self, backup_id: str) -> bool:
        """Delete a specific backup"""
        try:
            # Delete backup file(s)
            compressed_path = os.path.join(self.backup_dir, f"{backup_id}.json.gz")
            uncompressed_path = os.path.join(self.backup_dir, f"{backup_id}.json")

            if os.path.exists(compressed_path):
                os.remove(compressed_path)
            elif os.path.exists(uncompressed_path):
                os.remove(uncompressed_path)

            # Remove from metadata
            if backup_id in self.backup_metadata:
                del self.backup_metadata[backup_id]
                self._save_metadata()

            logger.info(f"Deleted backup {backup_id}")
            return True

        except Exception as e:
            logger.error(f"Failed to delete backup {backup_id}: {e}")
            return False

    async def verify_backup(self, backup_id: str) -> Dict[str, Any]:
        """Verify backup integrity"""
        try:
            if backup_id not in self.backup_metadata:
                return {"valid": False, "error": "Backup not found"}

            metadata = self.backup_metadata[backup_id]

            # Check if file exists
            compressed_path = os.path.join(self.backup_dir, f"{backup_id}.json.gz")
            uncompressed_path = os.path.join(self.backup_dir, f"{backup_id}.json")

            if not os.path.exists(compressed_path) and not os.path.exists(
                uncompressed_path
            ):
                return {"valid": False, "error": "Backup file not found"}

            # Verify checksum if available
            if metadata.checksum:
                import hashlib

                file_path = (
                    compressed_path
                    if os.path.exists(compressed_path)
                    else uncompressed_path
                )
                with open(file_path, "rb") as f:
                    current_checksum = hashlib.md5(f.read()).hexdigest()

                checksum_valid = current_checksum == metadata.checksum
            else:
                checksum_valid = None

            # Verify data can be loaded
            data = await self._load_backup_file(backup_id)
            data_valid = data is not None

            result = {
                "valid": data_valid and (checksum_valid is None or checksum_valid),
                "backup_id": backup_id,
                "file_exists": True,
                "checksum_valid": checksum_valid,
                "data_valid": data_valid,
                "metadata": metadata.to_dict(),
            }

            return result

        except Exception as e:
            logger.error(f"Failed to verify backup {backup_id}: {e}")
            return {"valid": False, "error": str(e)}

    async def get_backup_stats(self) -> Dict[str, Any]:
        """Get backup manager statistics"""
        total_size = sum(m.size_bytes for m in self.backup_metadata.values())
        now = datetime.now(timezone.utc)

        # Count by strategy
        strategy_counts = {}
        for metadata in self.backup_metadata.values():
            strategy_counts[metadata.strategy.value] = (
                strategy_counts.get(metadata.strategy.value, 0) + 1
            )

        # Count expired
        expired_count = sum(
            1
            for m in self.backup_metadata.values()
            if (now - m.timestamp).days > self.retention_days
        )

        return {
            "total_backups": len(self.backup_metadata),
            "total_size_bytes": total_size,
            "total_size_mb": total_size / (1024 * 1024),
            "retention_days": self.retention_days,
            "expired_backups": expired_count,
            "backups_by_strategy": strategy_counts,
            "compression_enabled": self.compression,
            "backup_dir": self.backup_dir,
        }
