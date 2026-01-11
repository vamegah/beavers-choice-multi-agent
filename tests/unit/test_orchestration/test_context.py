import pytest
from datetime import datetime, timedelta
from unittest.mock import AsyncMock, MagicMock, patch
from src.core.domain.context import Context, ContextManager
from src.core.domain.message import Message, MessageHistory
from src.utils.llm.prompt_templates import AgentRole

# src/core/domain/test_context.py
"""
Tests for context management domain models
"""


@pytest.fixture
def sample_context():
    """Create a sample context for testing"""
    return Context(
        context_id="ctx_test123",
        conversation_id="conv_123",
        user_id="user_456",
        session_id="sess_789",
        data={"key": "value", "count": 1},
        metadata={"source": "test"},
        ttl_seconds=3600,
    )


@pytest.fixture
def sample_message():
    """Create a sample message"""
    return Message(
        content="Test message content",
        message_type="user_input",
        sender_role=AgentRole.GENERAL,
        metadata={"test": True},
    )


@pytest.fixture
def context_manager():
    """Create a context manager instance"""
    return ContextManager()


class TestContext:
    """Tests for Context class"""

    def test_context_initialization(self, sample_context):
        """Test context is initialized correctly"""
        assert sample_context.context_id == "ctx_test123"
        assert sample_context.conversation_id == "conv_123"
        assert sample_context.user_id == "user_456"
        assert sample_context.session_id == "sess_789"
        assert sample_context.data == {"key": "value", "count": 1}
        assert sample_context.metadata == {"source": "test"}
        assert sample_context.ttl_seconds == 3600
        assert len(sample_context.active_agents) == 0
        assert sample_context.message_history is not None

    def test_context_creates_message_history(self):
        """Test context creates message history if not provided"""
        context = Context(
            context_id="ctx_test",
            conversation_id="conv_test",
        )
        assert context.message_history is not None
        assert isinstance(context.message_history, MessageHistory)

    def test_is_expired_with_no_ttl(self, sample_context):
        """Test context never expires if no TTL set"""
        sample_context.ttl_seconds = None
        assert not sample_context.is_expired()

    def test_is_expired_within_ttl(self, sample_context):
        """Test context not expired within TTL"""
        sample_context.ttl_seconds = 3600
        sample_context.updated_at = datetime.now()
        assert not sample_context.is_expired()

    def test_is_expired_beyond_ttl(self, sample_context):
        """Test context expired beyond TTL"""
        sample_context.ttl_seconds = 1
        sample_context.updated_at = datetime.now() - timedelta(seconds=2)
        assert sample_context.is_expired()

    def test_update_with_merge(self, sample_context):
        """Test updating context with merge"""
        original_data = sample_context.data.copy()
        updates = {"new_key": "new_value", "count": 2}

        sample_context.update(updates, merge=True)

        assert sample_context.data["key"] == "value"  # Original preserved
        assert sample_context.data["new_key"] == "new_value"  # New added
        assert sample_context.data["count"] == 2  # Existing updated

    def test_update_without_merge(self, sample_context):
        """Test updating context without merge"""
        updates = {"new_key": "new_value"}

        sample_context.update(updates, merge=False)

        assert sample_context.data == {"new_key": "new_value"}
        assert "key" not in sample_context.data  # Original replaced

    def test_add_agent(self, sample_context):
        """Test adding agent to context"""
        sample_context.add_agent("agent_1")
        assert "agent_1" in sample_context.active_agents

        sample_context.add_agent("agent_2")
        assert len(sample_context.active_agents) == 2

    def test_remove_agent(self, sample_context):
        """Test removing agent from context"""
        sample_context.add_agent("agent_1")
        sample_context.add_agent("agent_2")

        sample_context.remove_agent("agent_1")
        assert "agent_1" not in sample_context.active_agents
        assert "agent_2" in sample_context.active_agents

    def test_remove_nonexistent_agent(self, sample_context):
        """Test removing nonexistent agent doesn't raise error"""
        sample_context.remove_agent("nonexistent_agent")
        # Should not raise exception

    def test_add_message(self, sample_context, sample_message):
        """Test adding message to context"""
        initial_update = sample_context.updated_at

        sample_context.add_message(sample_message)

        assert len(sample_context.message_history.messages) == 1
        assert sample_context.updated_at > initial_update

    def test_get_recent_messages(self, sample_context, sample_message):
        """Test getting recent messages"""
        for i in range(5):
            msg = Message(
                content=f"Message {i}",
                message_type="user_input",
                sender_role=AgentRole.GENERAL,
            )
            sample_context.add_message(msg)

        recent = sample_context.get_recent_messages(count=3)
        assert len(recent) == 3

    def test_get_recent_messages_empty(self, sample_context):
        """Test getting recent messages when empty"""
        recent = sample_context.get_recent_messages()
        assert recent == []

    def test_get_conversation_summary(self, sample_context, sample_message):
        """Test getting conversation summary"""
        sample_context.add_message(sample_message)

        summary = sample_context.get_conversation_summary()
        assert isinstance(summary, dict)
        assert "message_count" in summary

    def test_to_dict(self, sample_context):
        """Test converting context to dictionary"""
        context_dict = sample_context.to_dict()

        assert context_dict["context_id"] == "ctx_test123"
        assert context_dict["conversation_id"] == "conv_123"
        assert context_dict["user_id"] == "user_456"
        assert context_dict["session_id"] == "sess_789"
        assert context_dict["data"] == {"key": "value", "count": 1}
        assert isinstance(context_dict["created_at"], str)
        assert isinstance(context_dict["updated_at"], str)
        assert context_dict["ttl_seconds"] == 3600
        assert isinstance(context_dict["active_agents"], list)
        assert "message_count" in context_dict


class TestContextManager:
    """Tests for ContextManager class"""

    @pytest.mark.asyncio
    async def test_create_context(self, context_manager):
        """Test creating a new context"""
        context = await context_manager.create_context(
            conversation_id="conv_123",
            user_id="user_456",
            session_id="sess_789",
            initial_data={"test": "data"},
            ttl_seconds=3600,
        )

        assert context is not None
        assert context.conversation_id == "conv_123"
        assert context.user_id == "user_456"
        assert context.session_id == "sess_789"
        assert context.data == {"test": "data"}
        assert context.ttl_seconds == 3600
        assert context.context_id in context_manager.contexts

    @pytest.mark.asyncio
    async def test_create_context_minimal(self, context_manager):
        """Test creating context with minimal parameters"""
        context = await context_manager.create_context(conversation_id="conv_123")

        assert context is not None
        assert context.conversation_id == "conv_123"
        assert context.user_id is None
        assert context.data == {}

    @pytest.mark.asyncio
    async def test_get_context(self, context_manager):
        """Test getting context by ID"""
        created = await context_manager.create_context(conversation_id="conv_123")

        retrieved = await context_manager.get_context(created.context_id)

        assert retrieved is not None
        assert retrieved.context_id == created.context_id

    @pytest.mark.asyncio
    async def test_get_nonexistent_context(self, context_manager):
        """Test getting nonexistent context returns None"""
        retrieved = await context_manager.get_context("nonexistent_id")
        assert retrieved is None

    @pytest.mark.asyncio
    async def test_get_expired_context(self, context_manager):
        """Test getting expired context returns None and cleans up"""
        context = await context_manager.create_context(
            conversation_id="conv_123",
            ttl_seconds=1,
        )

        # Manually expire context
        context.updated_at = datetime.now() - timedelta(seconds=2)

        retrieved = await context_manager.get_context(context.context_id)

        assert retrieved is None
        assert context.context_id not in context_manager.contexts

    @pytest.mark.asyncio
    async def test_get_context_by_conversation(self, context_manager):
        """Test getting context by conversation ID"""
        created = await context_manager.create_context(conversation_id="conv_123")

        retrieved = await context_manager.get_context_by_conversation("conv_123")

        assert retrieved is not None
        assert retrieved.context_id == created.context_id

    @pytest.mark.asyncio
    async def test_get_context_by_nonexistent_conversation(self, context_manager):
        """Test getting context by nonexistent conversation ID"""
        retrieved = await context_manager.get_context_by_conversation("nonexistent")
        assert retrieved is None

    @pytest.mark.asyncio
    async def test_get_user_contexts(self, context_manager):
        """Test getting all contexts for a user"""
        await context_manager.create_context(
            conversation_id="conv_1",
            user_id="user_123",
        )
        await context_manager.create_context(
            conversation_id="conv_2",
            user_id="user_123",
        )
        await context_manager.create_context(
            conversation_id="conv_3",
            user_id="user_456",
        )

        user_contexts = await context_manager.get_user_contexts("user_123")

        assert len(user_contexts) == 2
        assert all(ctx.user_id == "user_123" for ctx in user_contexts)

    @pytest.mark.asyncio
    async def test_get_user_contexts_with_expired(self, context_manager):
        """Test getting user contexts filters out expired ones"""
        ctx1 = await context_manager.create_context(
            conversation_id="conv_1",
            user_id="user_123",
            ttl_seconds=3600,
        )
        ctx2 = await context_manager.create_context(
            conversation_id="conv_2",
            user_id="user_123",
            ttl_seconds=1,
        )

        # Expire second context
        ctx2.updated_at = datetime.now() - timedelta(seconds=2)

        user_contexts = await context_manager.get_user_contexts("user_123")

        assert len(user_contexts) == 1
        assert user_contexts[0].context_id == ctx1.context_id

    @pytest.mark.asyncio
    async def test_update_context(self, context_manager):
        """Test updating context data"""
        context = await context_manager.create_context(
            conversation_id="conv_123",
            initial_data={"key": "value"},
        )

        updated = await context_manager.update_context(
            context.context_id,
            {"new_key": "new_value"},
            merge=True,
        )

        assert updated is not None
        assert updated.data["key"] == "value"
        assert updated.data["new_key"] == "new_value"

    @pytest.mark.asyncio
    async def test_update_nonexistent_context(self, context_manager):
        """Test updating nonexistent context returns None"""
        updated = await context_manager.update_context(
            "nonexistent_id",
            {"key": "value"},
        )
        assert updated is None

    @pytest.mark.asyncio
    async def test_add_message_to_context(self, context_manager, sample_message):
        """Test adding message to context"""
        context = await context_manager.create_context(conversation_id="conv_123")

        success = await context_manager.add_message_to_context(
            context.context_id,
            sample_message,
        )

        assert success is True
        assert len(context.message_history.messages) == 1

    @pytest.mark.asyncio
    async def test_add_message_to_nonexistent_context(
        self, context_manager, sample_message
    ):
        """Test adding message to nonexistent context returns False"""
        success = await context_manager.add_message_to_context(
            "nonexistent_id",
            sample_message,
        )
        assert success is False

    @pytest.mark.asyncio
    async def test_add_agent_to_context(self, context_manager):
        """Test adding agent to context"""
        context = await context_manager.create_context(conversation_id="conv_123")

        success = await context_manager.add_agent_to_context(
            context.context_id,
            "agent_1",
        )

        assert success is True
        assert "agent_1" in context.active_agents

    @pytest.mark.asyncio
    async def test_add_agent_to_nonexistent_context(self, context_manager):
        """Test adding agent to nonexistent context returns False"""
        success = await context_manager.add_agent_to_context(
            "nonexistent_id",
            "agent_1",
        )
        assert success is False

    @pytest.mark.asyncio
    async def test_remove_agent_from_context(self, context_manager):
        """Test removing agent from context"""
        context = await context_manager.create_context(conversation_id="conv_123")
        context.add_agent("agent_1")

        success = await context_manager.remove_agent_from_context(
            context.context_id,
            "agent_1",
        )

        assert success is True
        assert "agent_1" not in context.active_agents

    @pytest.mark.asyncio
    async def test_remove_agent_from_nonexistent_context(self, context_manager):
        """Test removing agent from nonexistent context returns False"""
        success = await context_manager.remove_agent_from_context(
            "nonexistent_id",
            "agent_1",
        )
        assert success is False

    @pytest.mark.asyncio
    async def test_delete_context(self, context_manager):
        """Test deleting context"""
        context = await context_manager.create_context(
            conversation_id="conv_123",
            user_id="user_456",
        )

        success = await context_manager.delete_context(context.context_id)

        assert success is True
        assert context.context_id not in context_manager.contexts
        assert "conv_123" not in context_manager.conversation_contexts
        assert context.context_id not in context_manager.user_contexts["user_456"]

    @pytest.mark.asyncio
    async def test_delete_nonexistent_context(self, context_manager):
        """Test deleting nonexistent context returns False"""
        success = await context_manager.delete_context("nonexistent_id")
        assert success is False

    @pytest.mark.asyncio
    async def test_cleanup_expired(self, context_manager):
        """Test cleaning up expired contexts"""
        # Create valid context
        await context_manager.create_context(
            conversation_id="conv_1",
            ttl_seconds=3600,
        )

        # Create expired contexts
        ctx2 = await context_manager.create_context(
            conversation_id="conv_2",
            ttl_seconds=1,
        )
        ctx2.updated_at = datetime.now() - timedelta(seconds=2)

        ctx3 = await context_manager.create_context(
            conversation_id="conv_3",
            ttl_seconds=1,
        )
        ctx3.updated_at = datetime.now() - timedelta(seconds=2)

        cleaned = await context_manager.cleanup_expired()

        assert cleaned == 2
        assert len(context_manager.contexts) == 1

    @pytest.mark.asyncio
    async def test_get_context_summary(self, context_manager, sample_message):
        """Test getting context summary"""
        context = await context_manager.create_context(
            conversation_id="conv_123",
            user_id="user_456",
        )
        context.add_message(sample_message)

        summary = await context_manager.get_context_summary(context.context_id)

        assert summary is not None
        assert "context_id" in summary
        assert "conversation_summary" in summary
        assert summary["user_id"] == "user_456"

    @pytest.mark.asyncio
    async def test_get_summary_nonexistent_context(self, context_manager):
        """Test getting summary of nonexistent context returns None"""
        summary = await context_manager.get_context_summary("nonexistent_id")
        assert summary is None
