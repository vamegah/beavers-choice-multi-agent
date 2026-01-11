# src/state_management/store/memory_store.py
"""
In-memory state store implementation for development and testing.
"""
import asyncio
import threading
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional

from src.config.logging import get_logger
from src.core.exceptions import StateStoreError

from .state_store import StateStore, StateType

logger = get_logger(__name__)


class InMemoryStateStore(StateStore):
    """
    In-memory implementation of StateStore.
    Useful for development, testing, and single-instance deployments.
    """

    def __init__(self, namespace: str = "beavers_choice"):
        super().__init__(namespace)
        self._storage: Dict[str, Dict[str, Any]] = {}
        self._locks: Dict[str, Dict[str, Any]] = {}
        self._expirations: Dict[str, datetime] = {}
        self._lock = threading.RLock()
        self._cleanup_task = None

    async def connect(self) -> bool:
        """Initialize in-memory store"""
        try:
            self.connected = True
            # Start background cleanup task
            self._cleanup_task = asyncio.create_task(self._cleanup_expired())
            logger.info("Initialized in-memory state store")
            return True
        except Exception as e:
            logger.error(f"Failed to initialize in-memory store: {e}")
            return False

    async def disconnect(self) -> bool:
        """Cleanup in-memory store"""
        try:
            if self._cleanup_task:
                self._cleanup_task.cancel()
                try:
                    await self._cleanup_task
                except asyncio.CancelledError:
                    pass

            with self._lock:
                self._storage.clear()
                self._locks.clear()
                self._expirations.clear()

            self.connected = False
            logger.info("Cleaned up in-memory state store")
            return True
        except Exception as e:
            logger.error(f"Failed to disconnect in-memory store: {e}")
            return False

    def _build_key(self, state_type: StateType, key: str) -> str:
        """Build namespaced key"""
        return f"{self.namespace}:{state_type.value}:{key}"

    async def _cleanup_expired(self):
        """Background task to clean up expired entries"""
        while self.connected:
            try:
                await asyncio.sleep(60)  # Run every minute

                now = datetime.now(timezone.utc)
                expired_keys = []

                with self._lock:
                    for key, expiry in list(self._expirations.items()):
                        if expiry <= now:
                            expired_keys.append(key)

                    for key in expired_keys:
                        if key in self._storage:
                            del self._storage[key]
                        if key in self._expirations:
                            del self._expirations[key]

                if expired_keys:
                    logger.debug(f"Cleaned up {len(expired_keys)} expired entries")

            except asyncio.CancelledError:
                break
            except Exception as e:
                logger.error(f"Cleanup task error: {e}")
                await asyncio.sleep(60)

    async def save_state(
        self,
        state_type: StateType,
        key: str,
        state: Dict[str, Any],
        ttl: Optional[int] = None,
        version: Optional[int] = None,
    ) -> bool:
        """Save state to memory"""
        try:
            full_key = self._build_key(state_type, key)

            metadata = {
                "data": state,
                "version": version or 1,
                "last_updated": datetime.now(timezone.utc).isoformat(),
                "state_type": state_type.value,
            }

            with self._lock:
                self._storage[full_key] = metadata

                if ttl:
                    expiry = datetime.now(timezone.utc) + timedelta(seconds=ttl)
                    self._expirations[full_key] = expiry
                elif full_key in self._expirations:
                    del self._expirations[full_key]

            logger.debug(f"Saved state to memory: {full_key}")
            return True

        except Exception as e:
            logger.error(f"Failed to save state {key}: {e}")
            return False

    async def get_state(
        self, state_type: StateType, key: str
    ) -> Optional[Dict[str, Any]]:
        """Get state from memory"""
        try:
            full_key = self._build_key(state_type, key)

            with self._lock:
                # Check expiration
                if full_key in self._expirations:
                    if self._expirations[full_key] <= datetime.now(timezone.utc):
                        del self._storage[full_key]
                        del self._expirations[full_key]
                        return None

                metadata = self._storage.get(full_key)
                if metadata and "data" in metadata:
                    return metadata["data"]

            return None

        except Exception as e:
            logger.error(f"Failed to get state {key}: {e}")
            return None

    async def delete_state(self, state_type: StateType, key: str) -> bool:
        """Delete state from memory"""
        try:
            full_key = self._build_key(state_type, key)

            with self._lock:
                if full_key in self._storage:
                    del self._storage[full_key]
                    if full_key in self._expirations:
                        del self._expirations[full_key]
                    logger.debug(f"Deleted state from memory: {full_key}")
                    return True

            return False

        except Exception as e:
            logger.error(f"Failed to delete state {key}: {e}")
            return False

    async def list_keys(self, state_type: StateType, pattern: str = "*") -> List[str]:
        """List keys matching pattern"""
        try:
            full_pattern = self._build_key(state_type, pattern)
            prefix = f"{self.namespace}:{state_type.value}:"

            with self._lock:
                keys = []
                for key in self._storage.keys():
                    if key.startswith(prefix):
                        # Simple pattern matching (only supports * at end)
                        if pattern == "*" or key.startswith(
                            full_pattern.replace("*", "")
                        ):
                            keys.append(key.replace(prefix, ""))

            return keys

        except Exception as e:
            logger.error(f"Failed to list keys with pattern {pattern}: {e}")
            return []

    async def acquire_lock(self, resource: str, owner: str, ttl: int = 30) -> bool:
        """Acquire in-memory lock"""
        try:
            lock_key = self._build_key(StateType.RESOURCE_STATE, f"lock:{resource}")

            with self._lock:
                now = datetime.now(timezone.utc)

                # Check if lock exists and is expired
                if lock_key in self._locks:
                    lock_data = self._locks[lock_key]
                    if lock_data["expires_at"] <= now:
                        # Lock expired, can be acquired
                        del self._locks[lock_key]
                    else:
                        # Lock still valid
                        return False

                # Acquire lock
                self._locks[lock_key] = {
                    "owner": owner,
                    "acquired_at": now,
                    "expires_at": now + timedelta(seconds=ttl),
                }

            logger.debug(f"In-memory lock acquired for {resource} by {owner}")
            return True

        except Exception as e:
            logger.error(f"Failed to acquire in-memory lock for {resource}: {e}")
            return False

    async def release_lock(self, resource: str, owner: str) -> bool:
        """Release in-memory lock"""
        try:
            lock_key = self._build_key(StateType.RESOURCE_STATE, f"lock:{resource}")

            with self._lock:
                if lock_key in self._locks:
                    if self._locks[lock_key]["owner"] == owner:
                        del self._locks[lock_key]
                        logger.debug(
                            f"In-memory lock released for {resource} by {owner}"
                        )
                        return True
                    else:
                        logger.warning(
                            f"Failed to release lock for {resource}: owned by {self._locks[lock_key]['owner']}"
                        )
                        return False

            return False

        except Exception as e:
            logger.error(f"Failed to release in-memory lock for {resource}: {e}")
            return False

    async def check_lock(self, resource: str) -> Optional[str]:
        """Check who owns a lock"""
        try:
            lock_key = self._build_key(StateType.RESOURCE_STATE, f"lock:{resource}")

            with self._lock:
                now = datetime.now(timezone.utc)
                if lock_key in self._locks:
                    lock_data = self._locks[lock_key]
                    if lock_data["expires_at"] > now:
                        return lock_data["owner"]
                    else:
                        # Lock expired
                        del self._locks[lock_key]

            return None

        except Exception as e:
            logger.error(f"Failed to check in-memory lock for {resource}: {e}")
            return None

    async def get_stats(self) -> Dict[str, Any]:
        """Get memory store statistics"""
        with self._lock:
            stats = {
                "connected": self.connected,
                "namespace": self.namespace,
                "total_states": len(self._storage),
                "active_locks": len(self._locks),
                "expiring_states": len(self._expirations),
                "storage_size_bytes": sum(
                    len(str(v).encode("utf-8")) for v in self._storage.values()
                ),
            }
            return stats
