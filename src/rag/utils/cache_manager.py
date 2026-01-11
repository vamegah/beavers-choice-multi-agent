# src/rag/utils/cache_manager.py
"""
Cache management for RAG query results.
"""
import asyncio
import hashlib
import json
from datetime import datetime, timedelta, timezone
from enum import Enum
from typing import Any, Dict, List, Optional, Union

from src.config.logging import get_logger
from src.core.exceptions import CacheError
from src.state_management.store.memory_store import InMemoryStateStore
from src.state_management.store.redis_store import RedisStateStore

logger = get_logger(__name__)


class CacheLevel(Enum):
    """Cache level options"""

    NONE = "none"
    MEMORY = "memory"
    DISTRIBUTED = "distributed"
    PERSISTENT = "persistent"


class CacheStrategy(Enum):
    """Cache strategy options"""

    LRU = "lru"  # Least Recently Used
    LFU = "lfu"  # Least Frequently Used
    TTL = "ttl"  # Time To Live
    SIZE_BASED = "size_based"


class CacheEntry:
    """Represents a cache entry"""

    def __init__(
        self,
        key: str,
        value: Any,
        created_at: datetime,
        ttl: Optional[int] = None,
        access_count: int = 0,
        last_accessed: Optional[datetime] = None,
        metadata: Optional[Dict[str, Any]] = None,
    ):
        self.key = key
        self.value = value
        self.created_at = created_at
        self.ttl = ttl
        self.access_count = access_count
        self.last_accessed = last_accessed or created_at
        self.metadata = metadata or {}
        self.size = len(json.dumps(value)) if value else 0

    def is_expired(self) -> bool:
        """Check if cache entry is expired"""
        if not self.ttl:
            return False

        expiry_time = self.created_at + timedelta(seconds=self.ttl)
        return datetime.now(timezone.utc) > expiry_time

    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary"""
        return {
            "key": self.key,
            "value": self.value,
            "created_at": self.created_at.isoformat(),
            "ttl": self.ttl,
            "access_count": self.access_count,
            "last_accessed": self.last_accessed.isoformat(),
            "metadata": self.metadata,
            "size": self.size,
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "CacheEntry":
        """Create from dictionary"""
        return cls(
            key=data["key"],
            value=data["value"],
            created_at=datetime.fromisoformat(data["created_at"]),
            ttl=data.get("ttl"),
            access_count=data.get("access_count", 0),
            last_accessed=datetime.fromisoformat(data["last_accessed"]),
            metadata=data.get("metadata", {}),
        )


class CacheManager:
    """
    Manages caching for RAG query results and embeddings.
    Supports multiple cache levels and strategies.
    """

    def __init__(
        self,
        cache_level: CacheLevel = CacheLevel.MEMORY,
        cache_strategy: CacheStrategy = CacheStrategy.TTL,
        max_size_mb: int = 100,
        default_ttl: int = 3600,
        redis_url: Optional[str] = None,
    ):
        self.cache_level = cache_level
        self.cache_strategy = cache_strategy
        self.max_size_bytes = max_size_mb * 1024 * 1024
        self.default_ttl = default_ttl

        # Initialize cache stores
        self.memory_cache: Dict[str, CacheEntry] = {}
        self.distributed_cache: Optional[RedisStateStore] = None

        if cache_level == CacheLevel.DISTRIBUTED and redis_url:
            self.distributed_cache = RedisStateStore(
                redis_url=redis_url, namespace="rag_cache"
            )

        # Cache statistics
        self.stats = {
            "hits": 0,
            "misses": 0,
            "evictions": 0,
            "total_size": 0,
            "total_entries": 0,
        }

        # Background cleanup task
        self.cleanup_task: Optional[asyncio.Task] = None
        self.is_running = False

        logger.info(
            f"CacheManager initialized with level: {cache_level.value}, "
            f"strategy: {cache_strategy.value}"
        )

    async def initialize(self):
        """Initialize cache manager"""
        if self.distributed_cache:
            await self.distributed_cache.connect()

        # Start background cleanup
        self.is_running = True
        self.cleanup_task = asyncio.create_task(self._cleanup_loop())

        logger.info("CacheManager initialized")

    async def shutdown(self):
        """Shutdown cache manager"""
        self.is_running = False

        if self.cleanup_task:
            self.cleanup_task.cancel()
            try:
                await self.cleanup_task
            except asyncio.CancelledError:
                pass

        if self.distributed_cache:
            await self.distributed_cache.disconnect()

        logger.info("CacheManager shutdown")

    def generate_cache_key(
        self,
        query: str,
        context: Optional[Dict[str, Any]] = None,
        model_name: Optional[str] = None,
    ) -> str:
        """Generate cache key from query and context"""
        # Create hashable representation
        key_data = {
            "query": query,
            "context": context or {},
            "model": model_name or "default",
        }

        # Convert to JSON string
        key_json = json.dumps(key_data, sort_keys=True)

        # Generate MD5 hash
        key_hash = hashlib.md5(key_json.encode("utf-8")).hexdigest()

        return f"rag:{key_hash}"

    async def get(self, key: str, check_expired: bool = True) -> Optional[Any]:
        """
        Get value from cache.

        Args:
            key: Cache key
            check_expired: Whether to check if entry is expired

        Returns:
            Cached value or None if not found/expired
        """
        try:
            # Try memory cache first
            if self.cache_level in [
                CacheLevel.MEMORY,
                CacheLevel.DISTRIBUTED,
                CacheLevel.PERSISTENT,
            ]:
                entry = self.memory_cache.get(key)
                if entry:
                    if check_expired and entry.is_expired():
                        await self.delete(key)
                        self.stats["misses"] += 1
                        return None

                    # Update access stats
                    entry.access_count += 1
                    entry.last_accessed = datetime.now(timezone.utc)

                    self.stats["hits"] += 1
                    logger.debug(f"Cache hit (memory): {key}")
                    return entry.value

            # Try distributed cache
            if (
                self.cache_level in [CacheLevel.DISTRIBUTED, CacheLevel.PERSISTENT]
                and self.distributed_cache
            ):
                cache_data = await self.distributed_cache.get_state(
                    self.distributed_cache.StateType.SYSTEM_STATE, key
                )

                if cache_data:
                    try:
                        entry = CacheEntry.from_dict(cache_data)

                        if check_expired and entry.is_expired():
                            await self.delete(key)
                            self.stats["misses"] += 1
                            return None

                        # Update in memory cache for faster future access
                        self.memory_cache[key] = entry

                        # Update access stats
                        entry.access_count += 1
                        entry.last_accessed = datetime.utcnow()

                        self.stats["hits"] += 1
                        logger.debug(f"Cache hit (distributed): {key}")
                        return entry.value

                    except Exception as e:
                        logger.error(f"Error deserializing cache entry {key}: {e}")
                        await self.delete(key)

            # Cache miss
            self.stats["misses"] += 1
            logger.debug(f"Cache miss: {key}")
            return None

        except Exception as e:
            logger.error(f"Error getting from cache {key}: {e}")
            return None

    async def set(
        self,
        key: str,
        value: Any,
        ttl: Optional[int] = None,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> bool:
        """
        Set value in cache.

        Args:
            key: Cache key
            value: Value to cache
            ttl: Time to live in seconds (default: self.default_ttl)
            metadata: Additional metadata

        Returns:
            True if successful, False otherwise
        """
        try:
            # Determine TTL
            cache_ttl = ttl or self.default_ttl

            # Create cache entry
            entry = CacheEntry(
                key=key,
                value=value,
                created_at=datetime.now(timezone.utc),
                ttl=cache_ttl,
                metadata=metadata or {},
            )

            # Store in memory cache
            if self.cache_level in [
                CacheLevel.MEMORY,
                CacheLevel.DISTRIBUTED,
                CacheLevel.PERSISTENT,
            ]:
                # Check if we need to evict entries
                await self._enforce_cache_limits()

                self.memory_cache[key] = entry
                self.stats["total_size"] += entry.size
                self.stats["total_entries"] += 1

            # Store in distributed cache
            if (
                self.cache_level in [CacheLevel.DISTRIBUTED, CacheLevel.PERSISTENT]
                and self.distributed_cache
            ):
                await self.distributed_cache.save_state(
                    self.distributed_cache.StateType.SYSTEM_STATE,
                    key,
                    entry.to_dict(),
                    ttl=cache_ttl,
                )

            logger.debug(
                f"Cached value for key: {key}, TTL: {cache_ttl}s, Size: {entry.size} bytes"
            )
            return True

        except Exception as e:
            logger.error(f"Error setting cache entry {key}: {e}")
            return False

    async def delete(self, key: str) -> bool:
        """Delete entry from cache"""
        try:
            deleted = False

            # Delete from memory cache
            if key in self.memory_cache:
                entry = self.memory_cache[key]
                self.stats["total_size"] -= entry.size
                self.stats["total_entries"] -= 1
                del self.memory_cache[key]
                deleted = True

            # Delete from distributed cache
            if self.distributed_cache:
                await self.distributed_cache.delete_state(
                    self.distributed_cache.StateType.SYSTEM_STATE, key
                )
                deleted = True

            if deleted:
                logger.debug(f"Deleted cache entry: {key}")

            return deleted

        except Exception as e:
            logger.error(f"Error deleting cache entry {key}: {e}")
            return False

    async def clear(self, level: Optional[CacheLevel] = None) -> int:
        """Clear cache entries"""
        try:
            cleared_count = 0

            if level is None or level == CacheLevel.MEMORY:
                cleared_count += len(self.memory_cache)
                self.memory_cache.clear()
                self.stats["total_size"] = 0
                self.stats["total_entries"] = 0

            if (
                level is None or level == CacheLevel.DISTRIBUTED
            ) and self.distributed_cache:
                # Clear distributed cache (simplified - in production, use SCAN)
                keys = await self.distributed_cache.list_keys(
                    self.distributed_cache.StateType.SYSTEM_STATE, "rag:*"
                )

                for key in keys:
                    await self.distributed_cache.delete_state(
                        self.distributed_cache.StateType.SYSTEM_STATE, key
                    )
                    cleared_count += 1

            logger.info(f"Cleared {cleared_count} cache entries")
            return cleared_count

        except Exception as e:
            logger.error(f"Error clearing cache: {e}")
            raise CacheError(f"Failed to clear cache: {str(e)}")

    async def cache_query_result(
        self,
        query: str,
        result: Dict[str, Any],
        context: Optional[Dict[str, Any]] = None,
        ttl: Optional[int] = None,
        model_name: Optional[str] = None,
    ) -> str:
        """Cache RAG query result"""
        cache_key = self.generate_cache_key(query, context, model_name)

        metadata = {
            "query": query,
            "model": model_name,
            "context_keys": list(context.keys()) if context else [],
            "result_type": type(result).__name__,
            "cached_at": datetime.now(timezone.utc).isoformat(),
        }

        await self.set(cache_key, result, ttl, metadata)

        return cache_key

    async def get_cached_query_result(
        self,
        query: str,
        context: Optional[Dict[str, Any]] = None,
        model_name: Optional[str] = None,
    ) -> Optional[Dict[str, Any]]:
        """Get cached RAG query result"""
        cache_key = self.generate_cache_key(query, context, model_name)
        return await self.get(cache_key)

    async def _enforce_cache_limits(self):
        """Enforce cache size limits based on strategy"""
        current_size = self.stats["total_size"]

        if current_size <= self.max_size_bytes:
            return

        logger.info(
            f"Cache size ({current_size} bytes) exceeds limit ({self.max_size_bytes} bytes). Evicting entries."
        )

        # Select entries to evict based on strategy
        entries_to_evict = self._select_entries_to_evict()

        # Evict selected entries
        for key in entries_to_evict:
            await self.delete(key)
            self.stats["evictions"] += 1

        logger.info(f"Evicted {len(entries_to_evict)} cache entries")

    def _select_entries_to_evict(self) -> List[str]:
        """Select entries to evict based on cache strategy"""
        entries = list(self.memory_cache.items())

        if self.cache_strategy == CacheStrategy.LRU:
            # Least Recently Used
            entries.sort(key=lambda x: x[1].last_accessed)

        elif self.cache_strategy == CacheStrategy.LFU:
            # Least Frequently Used
            entries.sort(key=lambda x: x[1].access_count)

        elif self.cache_strategy == CacheStrategy.TTL:
            # Closest to expiry
            entries.sort(
                key=lambda x: (
                    x[1].created_at + timedelta(seconds=x[1].ttl or self.default_ttl)
                    if x[1].ttl
                    else datetime.max
                )
            )

        elif self.cache_strategy == CacheStrategy.SIZE_BASED:
            # Largest entries first
            entries.sort(key=lambda x: x[1].size, reverse=True)

        # Calculate how many entries to evict
        current_size = self.stats["total_size"]
        target_size = self.max_size_bytes * 0.8  # Target 80% of max size

        entries_to_evict = []
        evicted_size = 0

        for key, entry in entries:
            if current_size - evicted_size <= target_size:
                break

            entries_to_evict.append(key)
            evicted_size += entry.size

        return entries_to_evict

    async def _cleanup_loop(self):
        """Background task for cache cleanup"""
        while self.is_running:
            try:
                await asyncio.sleep(300)  # Run every 5 minutes

                # Cleanup expired entries
                expired_keys = []
                for key, entry in list(self.memory_cache.items()):
                    if entry.is_expired():
                        expired_keys.append(key)

                for key in expired_keys:
                    await self.delete(key)

                # Enforce size limits
                await self._enforce_cache_limits()

                if expired_keys:
                    logger.debug(
                        f"Cleaned up {len(expired_keys)} expired cache entries"
                    )

                # Sync memory cache with distributed cache (optional)
                await self._sync_caches()

            except asyncio.CancelledError:
                break
            except Exception as e:
                logger.error(f"Error in cache cleanup loop: {e}")
                await asyncio.sleep(60)

    async def _sync_caches(self):
        """Sync memory cache with distributed cache"""
        if not self.distributed_cache or self.cache_level != CacheLevel.PERSISTENT:
            return

        # This is a simplified sync implementation
        # In production, you'd implement proper synchronization logic
        try:
            # Check for inconsistencies
            memory_keys = set(self.memory_cache.keys())

            # Get distributed cache keys
            distributed_keys = set(
                await self.distributed_cache.list_keys(
                    self.distributed_cache.StateType.SYSTEM_STATE, "rag:*"
                )
            )

            # Find keys only in distributed cache
            missing_in_memory = distributed_keys - memory_keys

            # Load missing entries into memory
            for key in missing_in_memory:
                cache_data = await self.distributed_cache.get_state(
                    self.distributed_cache.StateType.SYSTEM_STATE, key
                )
                if cache_data:
                    try:
                        entry = CacheEntry.from_dict(cache_data)
                        if not entry.is_expired():
                            self.memory_cache[key] = entry
                    except Exception as e:
                        logger.error(f"Error loading cache entry {key}: {e}")

            logger.debug(
                f"Cache sync completed. Loaded {len(missing_in_memory)} entries into memory."
            )

        except Exception as e:
            logger.error(f"Error syncing caches: {e}")

    async def get_stats(self) -> Dict[str, Any]:
        """Get cache statistics"""
        hit_rate = 0
        if self.stats["hits"] + self.stats["misses"] > 0:
            hit_rate = self.stats["hits"] / (self.stats["hits"] + self.stats["misses"])

        return {
            "cache_level": self.cache_level.value,
            "cache_strategy": self.cache_strategy.value,
            "hits": self.stats["hits"],
            "misses": self.stats["misses"],
            "evictions": self.stats["evictions"],
            "hit_rate": round(hit_rate, 3),
            "total_entries": self.stats["total_entries"],
            "total_size_bytes": self.stats["total_size"],
            "total_size_mb": round(self.stats["total_size"] / (1024 * 1024), 2),
            "max_size_mb": self.max_size_bytes / (1024 * 1024),
            "memory_entries": len(self.memory_cache),
            "default_ttl": self.default_ttl,
            "is_running": self.is_running,
            "distributed_cache_connected": self.distributed_cache is not None
            and self.distributed_cache.connected,
            "timestamp": datetime.now(timezone.utc).isoformat(),
        }

    async def get_entry_info(self, key: str) -> Optional[Dict[str, Any]]:
        """Get detailed information about a cache entry"""
        entry = self.memory_cache.get(key)

        if not entry and self.distributed_cache:
            cache_data = await self.distributed_cache.get_state(
                self.distributed_cache.StateType.SYSTEM_STATE, key
            )
            if cache_data:
                entry = CacheEntry.from_dict(cache_data)

        if entry:
            info = entry.to_dict()
            info["is_expired"] = entry.is_expired()
            info["expires_at"] = None
            if entry.ttl:
                info["expires_at"] = (
                    entry.created_at + timedelta(seconds=entry.ttl)
                ).isoformat()

            return info

        return None

    async def search_entries(
        self,
        query: Optional[str] = None,
        min_access_count: Optional[int] = None,
        max_age_hours: Optional[int] = None,
        limit: int = 50,
    ) -> List[Dict[str, Any]]:
        """Search cache entries"""
        results = []

        for key, entry in self.memory_cache.items():
            # Apply filters
            if query and query.lower() not in str(entry.value).lower():
                continue

            if min_access_count and entry.access_count < min_access_count:
                continue

            if max_age_hours:
                age_hours = (
                    datetime.now(timezone.utc) - entry.created_at
                ).total_seconds() / 3600
                if age_hours > max_age_hours:
                    continue

            # Add to results
            info = entry.to_dict()
            info["is_expired"] = entry.is_expired()
            results.append(info)

            if len(results) >= limit:
                break

        # Sort by last accessed (most recent first)
        results.sort(key=lambda x: x["last_accessed"], reverse=True)

        return results
