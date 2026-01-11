# src/state_management/coordination/locks.py
"""
Distributed lock management for multi-agent coordination.
"""
import asyncio
import uuid
from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional

from src.config.logging import get_logger
from src.core.exceptions import LockError, LockTimeoutError
from src.state_management.store.state_store import StateStore

logger = get_logger(__name__)


class ResourceLock:
    """Represents a distributed lock on a resource"""

    def __init__(
        self, resource: str, owner: str, acquired_at: datetime, expires_at: datetime
    ):
        self.resource = resource
        self.owner = owner
        self.acquired_at = acquired_at
        self.expires_at = expires_at
        self.is_held = True

    def is_expired(self) -> bool:
        """Check if lock is expired"""
        return datetime.now(timezone.utc) >= self.expires_at

    def time_remaining(self) -> float:
        """Get time remaining until lock expires in seconds"""
        remaining = (self.expires_at - datetime.now(timezone.utc)).total_seconds()
        return max(0, remaining)

    def to_dict(self) -> Dict[str, Any]:
        """Convert lock to dictionary"""
        return {
            "resource": self.resource,
            "owner": self.owner,
            "acquired_at": self.acquired_at.isoformat(),
            "expires_at": self.expires_at.isoformat(),
            "is_held": self.is_held,
        }


class DistributedLockManager:
    """
    Manages distributed locks for coordinating access to shared resources.
    Supports lock hierarchies, timeouts, and deadlock detection.
    """

    def __init__(
        self,
        state_store: StateStore,
        default_timeout: int = 30,
        retry_interval: float = 0.1,
        max_retries: int = 100,
    ):
        self.state_store = state_store
        self.default_timeout = default_timeout
        self.retry_interval = retry_interval
        self.max_retries = max_retries
        self.held_locks: Dict[str, ResourceLock] = {}
        self.lock_waiters: Dict[str, List[asyncio.Event]] = {}

    async def acquire(
        self,
        resource: str,
        owner: Optional[str] = None,
        timeout: Optional[int] = None,
        wait: bool = True,
    ) -> Optional[ResourceLock]:
        """
        Acquire a lock on a resource.

        Args:
            resource: Resource identifier
            owner: Owner identifier (default: generated UUID)
            timeout: Lock timeout in seconds (default: self.default_timeout)
            wait: Whether to wait if lock is already held

        Returns:
            ResourceLock if acquired, None if not acquired and wait=False
        """
        owner_id = owner or f"lock_owner_{uuid.uuid4().hex[:8]}"
        timeout_seconds = timeout or self.default_timeout

        try:
            if wait:
                return await self._acquire_with_wait(
                    resource, owner_id, timeout_seconds
                )
            else:
                return await self._try_acquire(resource, owner_id, timeout_seconds)

        except Exception as e:
            logger.error(f"Failed to acquire lock for {resource}: {e}")
            raise LockError(f"Failed to acquire lock for {resource}: {e}")

    async def _acquire_with_wait(
        self, resource: str, owner: str, timeout: int
    ) -> ResourceLock:
        """Acquire lock with waiting and retry logic"""
        start_time = datetime.now(timezone.utc)
        retry_count = 0

        while retry_count < self.max_retries:
            # Check if we've exceeded overall timeout
            elapsed = (datetime.now(timezone.utc) - start_time).total_seconds()
            if elapsed > timeout:
                raise LockTimeoutError(f"Timeout waiting for lock on {resource}")

            # Try to acquire lock
            lock = await self._try_acquire(resource, owner, timeout)
            if lock:
                return lock

            # Wait before retrying
            await asyncio.sleep(self.retry_interval)
            retry_count += 1

        raise LockTimeoutError(f"Max retries exceeded for lock on {resource}")

    async def _try_acquire(
        self, resource: str, owner: str, timeout: int
    ) -> Optional[ResourceLock]:
        """Try to acquire lock once"""
        try:
            # Check if we already hold this lock
            if resource in self.held_locks:
                lock = self.held_locks[resource]
                if lock.owner == owner and not lock.is_expired():
                    # Refresh the lock
                    lock.expires_at = datetime.now(timezone.utc) + timedelta(
                        seconds=timeout
                    )
                    return lock

            # Try to acquire lock in state store
            acquired = await self.state_store.acquire_lock(resource, owner, timeout)
            if acquired:
                lock = ResourceLock(
                    resource=resource,
                    owner=owner,
                    acquired_at=datetime.now(timezone.utc),
                    expires_at=datetime.now(timezone.utc) + timedelta(seconds=timeout),
                )
                self.held_locks[resource] = lock
                logger.debug(f"Acquired lock for {resource} by {owner}")
                return lock

            return None

        except Exception as e:
            logger.error(f"Error trying to acquire lock for {resource}: {e}")
            return None

    async def release(self, resource: str, owner: str) -> bool:
        """Release a lock on a resource"""
        try:
            # Check if we hold this lock
            if resource in self.held_locks:
                lock = self.held_locks[resource]
                if lock.owner == owner:
                    # Release in state store
                    released = await self.state_store.release_lock(resource, owner)
                    if released:
                        del self.held_locks[resource]
                        logger.debug(f"Released lock for {resource} by {owner}")

                        # Notify waiters
                        await self._notify_waiters(resource)
                        return True

            # Try to release anyway (might be held by someone else)
            return await self.state_store.release_lock(resource, owner)

        except Exception as e:
            logger.error(f"Failed to release lock for {resource}: {e}")
            return False

    async def check(self, resource: str) -> Optional[Dict[str, Any]]:
        """Check lock status"""
        try:
            owner = await self.state_store.check_lock(resource)
            if owner:
                return {"resource": resource, "owner": owner, "locked": True}
            return {"resource": resource, "locked": False}
        except Exception as e:
            logger.error(f"Failed to check lock for {resource}: {e}")
            return None

    async def acquire_many(
        self,
        resources: List[str],
        owner: Optional[str] = None,
        timeout: Optional[int] = None,
        acquire_order: Optional[List[str]] = None,
    ) -> List[ResourceLock]:
        """
        Acquire locks on multiple resources.

        Args:
            resources: List of resource identifiers
            owner: Owner identifier
            timeout: Lock timeout in seconds
            acquire_order: Optional specific order to acquire locks (prevents deadlocks)

        Returns:
            List of acquired ResourceLocks
        """
        owner_id = owner or f"lock_owner_{uuid.uuid4().hex[:8]}"
        timeout_seconds = timeout or self.default_timeout

        # Sort resources to prevent deadlocks (unless specific order provided)
        if acquire_order:
            resources_to_acquire = acquire_order
        else:
            resources_to_acquire = sorted(resources)

        acquired_locks = []

        try:
            for resource in resources_to_acquire:
                lock = await self.acquire(
                    resource, owner_id, timeout_seconds, wait=True
                )
                if lock:
                    acquired_locks.append(lock)
                else:
                    # Release all acquired locks if any fail
                    for acquired in acquired_locks:
                        await self.release(acquired.resource, owner_id)
                    raise LockError(f"Failed to acquire lock for {resource}")

            return acquired_locks

        except Exception as e:
            logger.error(f"Failed to acquire multiple locks: {e}")
            # Cleanup any acquired locks
            for lock in acquired_locks:
                await self.release(lock.resource, owner_id)
            raise

    async def release_all(self, owner: str) -> int:
        """Release all locks held by an owner"""
        released_count = 0

        # Get copy of held locks to avoid modification during iteration
        held_resources = list(self.held_locks.keys())

        for resource in held_resources:
            if resource in self.held_locks:
                lock = self.held_locks[resource]
                if lock.owner == owner:
                    if await self.release(resource, owner):
                        released_count += 1

        logger.info(f"Released {released_count} locks for owner {owner}")
        return released_count

    async def get_held_locks(self, owner: Optional[str] = None) -> List[ResourceLock]:
        """Get all locks currently held (optionally filtered by owner)"""
        if owner:
            return [lock for lock in self.held_locks.values() if lock.owner == owner]
        return list(self.held_locks.values())

    async def cleanup_expired_locks(self) -> int:
        """Clean up expired locks from local cache"""
        expired_count = 0
        now = datetime.now(timezone.utc)

        expired_resources = []
        for resource, lock in self.held_locks.items():
            if lock.expires_at <= now:
                expired_resources.append(resource)

        for resource in expired_resources:
            del self.held_locks[resource]
            expired_count += 1

        if expired_count > 0:
            logger.debug(f"Cleaned up {expired_count} expired locks from cache")

        return expired_count

    async def _notify_waiters(self, resource: str):
        """Notify any waiters that a lock has been released"""
        if resource in self.lock_waiters:
            for event in self.lock_waiters[resource]:
                event.set()
            self.lock_waiters[resource].clear()

    @asynccontextmanager
    async def lock_context(
        self, resource: str, owner: Optional[str] = None, timeout: Optional[int] = None
    ):
        """
        Context manager for acquiring and automatically releasing a lock.

        Usage:
            async with lock_manager.lock_context("resource_id") as lock:
                # Do work while lock is held
                pass
        """
        lock = None
        try:
            lock = await self.acquire(resource, owner, timeout, wait=True)
            yield lock
        finally:
            if lock:
                await self.release(resource, lock.owner)
