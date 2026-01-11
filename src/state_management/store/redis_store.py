# src/state_management/store/redis_store.py
"""
Redis-based state store implementation.
"""
import json
import pickle
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional

import redis.asyncio as redis

from src.config.logging import get_logger
from src.core.exceptions import StateStoreError

from .state_store import StateStore, StateType

logger = get_logger(__name__)


class RedisStateStore(StateStore):
    """
    Redis implementation of StateStore.
    Provides high-performance distributed state management.
    """

    def __init__(
        self,
        redis_url: str = "redis://localhost:6379/0",
        namespace: str = "beavers_choice",
        max_connections: int = 10,
        use_pickle: bool = False,
    ):
        super().__init__(namespace)
        self.redis_url = redis_url
        self.max_connections = max_connections
        self.use_pickle = use_pickle
        self.redis_pool: Optional[redis.Redis] = None

    async def connect(self) -> bool:
        """Connect to Redis with connection pooling"""
        try:
            self.redis_pool = redis.from_url(
                self.redis_url,
                max_connections=self.max_connections,
                decode_responses=False,  # We'll handle encoding/decoding
            )

            # Test connection
            await self.redis_pool.ping()
            self.connected = True
            logger.info(f"Connected to Redis store at {self.redis_url}")
            return True

        except Exception as e:
            logger.error(f"Failed to connect to Redis: {e}")
            self.connected = False
            return False

    async def disconnect(self) -> bool:
        """Disconnect from Redis"""
        try:
            if self.redis_pool:
                await self.redis_pool.close()
                self.connected = False
                logger.info("Disconnected from Redis store")
            return True
        except Exception as e:
            logger.error(f"Failed to disconnect from Redis: {e}")
            return False

    def _serialize(self, data: Dict[str, Any]) -> bytes:
        """Serialize data for storage"""
        if self.use_pickle:
            return pickle.dumps(data)
        else:
            return json.dumps(data, default=str).encode("utf-8")

    def _deserialize(self, data: bytes) -> Optional[Dict[str, Any]]:
        """Deserialize data from storage"""
        if not data:
            return None
        try:
            if self.use_pickle:
                return pickle.loads(data)
            else:
                return json.loads(data.decode("utf-8"))
        except (json.JSONDecodeError, pickle.PickleError) as e:
            logger.error(f"Failed to deserialize data: {e}")
            return None

    def _build_key(self, state_type: StateType, key: str) -> str:
        """Build namespaced key"""
        return f"{self.namespace}:{state_type.value}:{key}"

    async def save_state(
        self,
        state_type: StateType,
        key: str,
        state: Dict[str, Any],
        ttl: Optional[int] = None,
        version: Optional[int] = None,
    ) -> bool:
        """Save state to Redis"""
        if not self.connected:
            raise StateStoreError("Not connected to Redis")

        try:
            redis_key = self._build_key(state_type, key)
            serialized_state = self._serialize(state)

            # Add metadata
            metadata = {
                "data": state,
                "version": version or 1,
                "last_updated": datetime.now(timezone.utc).isoformat(),
                "state_type": state_type.value,
            }

            serialized_metadata = self._serialize(metadata)

            # Use transaction for atomic operations
            async with self.redis_pool.pipeline(transaction=True) as pipe:
                pipe.set(redis_key, serialized_metadata)
                if ttl:
                    pipe.expire(redis_key, ttl)
                await pipe.execute()

            logger.debug(f"Saved state: {redis_key}")
            return True

        except Exception as e:
            logger.error(f"Failed to save state {key}: {e}")
            return False

    async def get_state(
        self, state_type: StateType, key: str
    ) -> Optional[Dict[str, Any]]:
        """Get state from Redis"""
        if not self.connected:
            raise StateStoreError("Not connected to Redis")

        try:
            redis_key = self._build_key(state_type, key)
            data = await self.redis_pool.get(redis_key)

            if data:
                metadata = self._deserialize(data)
                if metadata and "data" in metadata:
                    return metadata["data"]

            return None

        except Exception as e:
            logger.error(f"Failed to get state {key}: {e}")
            return None

    async def delete_state(self, state_type: StateType, key: str) -> bool:
        """Delete state from Redis"""
        if not self.connected:
            raise StateStoreError("Not connected to Redis")

        try:
            redis_key = self._build_key(state_type, key)
            result = await self.redis_pool.delete(redis_key)
            logger.debug(f"Deleted state: {redis_key}")
            return result > 0

        except Exception as e:
            logger.error(f"Failed to delete state {key}: {e}")
            return False

    async def list_keys(self, state_type: StateType, pattern: str = "*") -> List[str]:
        """List keys matching pattern"""
        if not self.connected:
            raise StateStoreError("Not connected to Redis")

        try:
            redis_pattern = self._build_key(state_type, pattern)
            keys = await self.redis_pool.keys(redis_pattern)

            # Remove namespace and state type prefix
            prefix = f"{self.namespace}:{state_type.value}:"
            return [key.decode("utf-8").replace(prefix, "") for key in keys]

        except Exception as e:
            logger.error(f"Failed to list keys with pattern {pattern}: {e}")
            return []

    async def acquire_lock(self, resource: str, owner: str, ttl: int = 30) -> bool:
        """Acquire distributed lock using Redis SETNX"""
        if not self.connected:
            raise StateStoreError("Not connected to Redis")

        try:
            lock_key = self._build_key(StateType.RESOURCE_STATE, f"lock:{resource}")

            # Try to acquire lock with SETNX
            acquired = await self.redis_pool.set(lock_key, owner, ex=ttl, nx=True)

            if acquired:
                logger.debug(f"Lock acquired for {resource} by {owner}")
                return True
            else:
                # Check current owner
                current_owner = await self.redis_pool.get(lock_key)
                logger.debug(f"Lock for {resource} already held by {current_owner}")
                return False

        except Exception as e:
            logger.error(f"Failed to acquire lock for {resource}: {e}")
            return False

    async def release_lock(self, resource: str, owner: str) -> bool:
        """Release distributed lock"""
        if not self.connected:
            raise StateStoreError("Not connected to Redis")

        try:
            lock_key = self._build_key(StateType.RESOURCE_STATE, f"lock:{resource}")

            # Use Lua script for atomic check-and-delete
            lua_script = """
            if redis.call("GET", KEYS[1]) == ARGV[1] then
                return redis.call("DEL", KEYS[1])
            else
                return 0
            end
            """

            result = await self.redis_pool.eval(lua_script, 1, lock_key, owner)

            if result:
                logger.debug(f"Lock released for {resource} by {owner}")
                return True
            else:
                logger.warning(
                    f"Failed to release lock for {resource}: not owned by {owner}"
                )
                return False

        except Exception as e:
            logger.error(f"Failed to release lock for {resource}: {e}")
            return False

    async def check_lock(self, resource: str) -> Optional[str]:
        """Check who owns a lock"""
        if not self.connected:
            raise StateStoreError("Not connected to Redis")

        try:
            lock_key = self._build_key(StateType.RESOURCE_STATE, f"lock:{resource}")
            owner = await self.redis_pool.get(lock_key)
            return owner.decode("utf-8") if owner else None

        except Exception as e:
            logger.error(f"Failed to check lock for {resource}: {e}")
            return None

    async def bulk_save(self, states: List[tuple]) -> bool:
        """Save multiple states in bulk"""
        if not self.connected:
            raise StateStoreError("Not connected to Redis")

        try:
            async with self.redis_pool.pipeline(transaction=True) as pipe:
                for state_type, key, state, ttl in states:
                    redis_key = self._build_key(state_type, key)
                    metadata = {
                        "data": state,
                        "version": 1,
                        "last_updated": datetime.now(timezone.utc).isoformat(),
                        "state_type": state_type.value,
                    }
                    serialized = self._serialize(metadata)
                    pipe.set(redis_key, serialized)
                    if ttl:
                        pipe.expire(redis_key, ttl)

                await pipe.execute()
                logger.debug(f"Bulk saved {len(states)} states")
                return True

        except Exception as e:
            logger.error(f"Bulk save failed: {e}")
            return False

    async def get_stats(self) -> Dict[str, Any]:
        """Get Redis store statistics"""
        if not self.connected:
            raise StateStoreError("Not connected to Redis")

        try:
            info = await self.redis_pool.info()
            stats = {
                "connected": self.connected,
                "namespace": self.namespace,
                "redis_version": info.get("redis_version", "unknown"),
                "used_memory": info.get("used_memory_human", "unknown"),
                "connected_clients": info.get("connected_clients", 0),
                "total_keys": await self.redis_pool.dbsize(),
                "uptime": info.get("uptime_in_seconds", 0),
            }
            return stats
        except Exception as e:
            logger.error(f"Failed to get Redis stats: {e}")
            return {"connected": self.connected, "error": str(e)}

    async def clear_cache(self, state_type: Optional[StateType] = None) -> bool:
        """Clear cache entries, optionally filtered by state type"""
        if not self.connected:
            raise StateStoreError("Not connected to Redis")

        try:
            if state_type:
                # Clear only keys for specific state type
                pattern = self._build_key(state_type, "*")
                keys = await self.redis_pool.keys(pattern)
            else:
                # Clear all keys in namespace
                pattern = f"{self.namespace}:*"
                keys = await self.redis_pool.keys(pattern)

            if keys:
                deleted = await self.redis_pool.delete(*keys)
                logger.info(f"Cleared {deleted} cache entries")
                return True
            else:
                logger.info("No cache entries to clear")
                return True

        except Exception as e:
            logger.error(f"Failed to clear cache: {e}")
            return False
