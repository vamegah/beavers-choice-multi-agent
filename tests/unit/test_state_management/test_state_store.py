# tests/unit/test_state_management/test_state_store.py
import json
from datetime import datetime
from unittest.mock import AsyncMock, patch

import pytest

from src.core.schemas import AgentState
from src.state_management.store.redis_store import RedisStateStore


class TestRedisStore:
    """Test Redis store functionality"""

    @pytest.fixture
    def redis_store(self, mock_redis):
        """Create Redis store with mocked Redis client"""
        store = RedisStateStore()

        # Replace redis_pool with mock and mark as connected
        store.redis_pool = mock_redis
        store.connected = True

        # Configure AsyncMock methods for redis operations
        mock_redis.setex = AsyncMock(return_value=True)
        mock_redis.get = AsyncMock(return_value=None)
        mock_redis.set = AsyncMock(return_value=True)
        mock_redis.delete = AsyncMock(return_value=1)
        mock_redis.ping = AsyncMock(return_value=True)
        mock_redis.eval = AsyncMock(return_value=1)  # For Lua script execution

        # Mock pipeline for atomic operations
        mock_pipe = AsyncMock()
        mock_pipe.set = AsyncMock()
        mock_pipe.expire = AsyncMock()
        mock_pipe.execute = AsyncMock(return_value=[True, True])
        mock_pipe.__aenter__ = AsyncMock(return_value=mock_pipe)
        mock_pipe.__aexit__ = AsyncMock(return_value=None)

        # pipeline() should return the mock_pipe directly (not wrapped in AsyncMock)
        # This allows 'async with redis_pool.pipeline()' to work correctly
        mock_redis.pipeline = lambda *args, **kwargs: mock_pipe

        return store

    @pytest.mark.asyncio
    async def test_save_agent_state(self, redis_store, sample_agent_state):
        """Test saving agent state"""
        success = await redis_store.save_agent_state(
            sample_agent_state.agent_id, sample_agent_state.dict()
        )

        assert success is True
        # State was saved successfully if success is True

    @pytest.mark.asyncio
    async def test_get_agent_state(self, redis_store, sample_agent_state):
        """Test retrieving agent state"""
        # Mock Redis response - need to wrap in metadata structure like save_state does
        from datetime import datetime, timezone

        # Convert AgentState to dict properly, handling Enum serialization
        state_dict = sample_agent_state.dict()
        # Convert role enum to its value
        if hasattr(state_dict.get("role"), "value"):
            state_dict["role"] = state_dict["role"].value
        # Convert status enum to its value
        if hasattr(state_dict.get("status"), "value"):
            state_dict["status"] = state_dict["status"].value

        metadata = {
            "data": state_dict,
            "version": 1,
            "last_updated": datetime.now(timezone.utc).isoformat(),
            "state_type": "agent_state",
        }
        metadata_json = json.dumps(metadata, default=str)
        redis_store.redis_pool.get = AsyncMock(
            return_value=metadata_json.encode("utf-8")
        )

        state = await redis_store.get_agent_state(sample_agent_state.agent_id)

        assert state is not None
        assert state["agent_id"] == sample_agent_state.agent_id
        assert state["role"] == sample_agent_state.role.value

    @pytest.mark.asyncio
    async def test_get_nonexistent_state(self, redis_store):
        """Test retrieving non-existent state"""
        redis_store.redis_pool.get = AsyncMock(return_value=None)

        state = await redis_store.get_agent_state("nonexistent")

        assert state is None

    @pytest.mark.asyncio
    async def test_save_conversation(self, redis_store):
        """Test saving conversation"""
        messages = [
            {"role": "user", "content": "Hello"},
            {"role": "agent", "content": "Hi there"},
        ]

        success = await redis_store.save_conversation("session_123", messages)

        assert success is True
        # State was saved successfully if success is True

    @pytest.mark.asyncio
    async def test_lock_resource(self, redis_store):
        """Test resource locking"""
        redis_store.redis_pool.set = AsyncMock(return_value=True)

        success = await redis_store.acquire_lock(
            "inventory_item_456", "agent_789", ttl=30
        )

        assert success is True
        # Check that set was called with correct parameters for lock acquisition
        redis_store.redis_pool.set.assert_called_once()

    @pytest.mark.asyncio
    async def test_lock_resource_failure(self, redis_store):
        """Test resource locking when already locked"""
        redis_store.redis_pool.set = AsyncMock(
            return_value=False
        )  # Lock already exists

        success = await redis_store.acquire_lock("inventory_item_456", "agent_789")

        assert success is False

    @pytest.mark.asyncio
    async def test_release_resource(self, redis_store):
        """Test resource release"""
        # Mock eval (used by release_lock for atomic check-and-delete)
        redis_store.redis_pool.eval = AsyncMock(return_value=1)  # Successfully deleted

        success = await redis_store.release_lock("inventory_item_456", "agent_789")

        assert success is True
        redis_store.redis_pool.eval.assert_called_once()

    @pytest.mark.asyncio
    async def test_release_resource_wrong_holder(self, redis_store):
        """Test resource release when wrong agent tries to release"""
        # Mock eval returning 0 (lock not owned by this agent)
        redis_store.redis_pool.eval = AsyncMock(return_value=0)

        success = await redis_store.release_lock("inventory_item_456", "agent_789")

        assert success is False
        redis_store.redis_pool.eval.assert_called_once()
