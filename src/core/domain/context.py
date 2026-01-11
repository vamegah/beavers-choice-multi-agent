# src/core/domain/context.py
"""
Core domain model for context management
"""
import json
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional, Set

from ...config.logging import get_logger
from ..exceptions import ValidationError
from .message import Message, MessageHistory

logger = get_logger(__name__)


@dataclass
class Context:
    """Context for agent operations"""

    context_id: str
    conversation_id: str
    user_id: Optional[str] = None
    session_id: Optional[str] = None
    data: Dict[str, Any] = field(default_factory=dict)
    metadata: Dict[str, Any] = field(default_factory=dict)
    created_at: datetime = field(default_factory=datetime.now)
    updated_at: datetime = field(default_factory=datetime.now)
    ttl_seconds: Optional[int] = None
    active_agents: Set[str] = field(default_factory=set)
    message_history: Optional[MessageHistory] = None

    def __post_init__(self):
        """Initialize message history if not provided"""
        if self.message_history is None:
            self.message_history = MessageHistory()

    def is_expired(self) -> bool:
        """Check if context is expired"""
        if self.ttl_seconds is None:
            return False

        expiry_time = self.updated_at + timedelta(seconds=self.ttl_seconds)
        return datetime.now() > expiry_time

    def update(self, updates: Dict[str, Any], merge: bool = True):
        """Update context data"""
        if merge:
            self.data.update(updates)
        else:
            self.data = updates

        self.updated_at = datetime.now()

    def add_agent(self, agent_id: str):
        """Add agent to active agents"""
        self.active_agents.add(agent_id)

    def remove_agent(self, agent_id: str):
        """Remove agent from active agents"""
        self.active_agents.discard(agent_id)

    def add_message(self, message: Message):
        """Add message to history"""
        if self.message_history:
            self.message_history.add_message(message)
            self.updated_at = datetime.now()

    def get_recent_messages(self, count: int = 10) -> List[Message]:
        """Get recent messages"""
        if self.message_history:
            return self.message_history.get_recent_messages(count)
        return []

    def get_conversation_summary(self) -> Dict[str, Any]:
        """Get conversation summary"""
        if self.message_history:
            summary = self.message_history.get_conversation_summary()
            # Ensure message_count is present (map from total_messages)
            if "total_messages" in summary and "message_count" not in summary:
                summary["message_count"] = summary["total_messages"]
            return summary
        return {"message_count": 0, "conversation_id": self.conversation_id}

    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary"""
        return {
            "context_id": self.context_id,
            "conversation_id": self.conversation_id,
            "user_id": self.user_id,
            "session_id": self.session_id,
            "data": self.data,
            "metadata": self.metadata,
            "created_at": self.created_at.isoformat(),
            "updated_at": self.updated_at.isoformat(),
            "ttl_seconds": self.ttl_seconds,
            "active_agents": list(self.active_agents),
            "message_count": (
                len(self.message_history.messages) if self.message_history else 0
            ),
        }


class ContextManager:
    """Manages context for conversations and workflows"""

    def __init__(self):
        self.contexts: Dict[str, Context] = {}
        self.user_contexts: Dict[str, List[str]] = defaultdict(list)
        self.conversation_contexts: Dict[str, str] = {}  # conversation_id -> context_id

    async def create_context(
        self,
        conversation_id: str,
        user_id: Optional[str] = None,
        session_id: Optional[str] = None,
        initial_data: Optional[Dict[str, Any]] = None,
        ttl_seconds: Optional[int] = None,
    ) -> Context:
        """Create a new context"""
        import uuid

        context_id = f"ctx_{uuid.uuid4().hex[:16]}"

        context = Context(
            context_id=context_id,
            conversation_id=conversation_id,
            user_id=user_id,
            session_id=session_id,
            data=initial_data or {},
            ttl_seconds=ttl_seconds,
        )

        self.contexts[context_id] = context
        self.conversation_contexts[conversation_id] = context_id

        if user_id:
            self.user_contexts[user_id].append(context_id)

        logger.info(f"Created context {context_id} for conversation {conversation_id}")
        return context

    async def get_context(self, context_id: str) -> Optional[Context]:
        """Get context by ID"""
        context = self.contexts.get(context_id)

        if context and context.is_expired():
            await self.delete_context(context_id)
            return None

        return context

    async def get_context_by_conversation(
        self, conversation_id: str
    ) -> Optional[Context]:
        """Get context by conversation ID"""
        context_id = self.conversation_contexts.get(conversation_id)
        if context_id:
            return await self.get_context(context_id)
        return None

    async def get_user_contexts(self, user_id: str) -> List[Context]:
        """Get all contexts for a user"""
        context_ids = self.user_contexts.get(user_id, [])
        contexts = []
        expired_ids = []

        for context_id in context_ids[:]:
            context = await self.get_context(context_id)
            if context:
                contexts.append(context)
            else:
                # Track expired context for removal
                expired_ids.append(context_id)

        # Remove expired contexts from original list
        for expired_id in expired_ids:
            if expired_id in context_ids:
                context_ids.remove(expired_id)

        return contexts

    async def update_context(
        self, context_id: str, updates: Dict[str, Any], merge: bool = True
    ) -> Optional[Context]:
        """Update context data"""
        context = await self.get_context(context_id)
        if not context:
            return None

        context.update(updates, merge)
        return context

    async def add_message_to_context(self, context_id: str, message: Message) -> bool:
        """Add message to context"""
        context = await self.get_context(context_id)
        if not context:
            return False

        context.add_message(message)
        return True

    async def add_agent_to_context(self, context_id: str, agent_id: str) -> bool:
        """Add agent to context"""
        context = await self.get_context(context_id)
        if not context:
            return False

        context.add_agent(agent_id)
        return True

    async def remove_agent_from_context(self, context_id: str, agent_id: str) -> bool:
        """Remove agent from context"""
        context = await self.get_context(context_id)
        if not context:
            return False

        context.remove_agent(agent_id)
        return True

    async def delete_context(self, context_id: str) -> bool:
        """Delete context"""
        context = self.contexts.pop(context_id, None)
        if not context:
            return False

        # Remove from conversation mapping
        if context.conversation_id in self.conversation_contexts:
            del self.conversation_contexts[context.conversation_id]

        # Remove from user mapping
        if context.user_id and context.user_id in self.user_contexts:
            user_contexts = self.user_contexts[context.user_id]
            if context_id in user_contexts:
                user_contexts.remove(context_id)

        logger.info(f"Deleted context {context_id}")
        return True

    async def cleanup_expired(self) -> int:
        """Cleanup expired contexts"""
        expired_ids = []

        for context_id, context in self.contexts.items():
            if context.is_expired():
                expired_ids.append(context_id)

        for context_id in expired_ids:
            await self.delete_context(context_id)

        return len(expired_ids)

    async def get_context_summary(self, context_id: str) -> Optional[Dict[str, Any]]:
        """Get context summary"""
        context = await self.get_context(context_id)
        if not context:
            return None

        return {
            **context.to_dict(),
            "conversation_summary": context.get_conversation_summary(),
        }
