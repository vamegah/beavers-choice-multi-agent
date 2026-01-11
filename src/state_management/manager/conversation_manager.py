# src/state_management/manager/conversation_manager.py
"""
Conversation Manager for handling message history and context.
"""
import uuid
from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional, Tuple

from src.config.logging import get_logger
from src.core.domain.message import Message
from src.core.exceptions import ConversationError
from src.state_management.store.state_store import StateStore

logger = get_logger(__name__)


class ConversationManager:
    """
    Manages conversation histories across sessions and agents.
    Provides message storage, retrieval, and context management.
    """

    def __init__(self, state_store: StateStore, max_messages: int = 100):
        self.state_store = state_store
        self.max_messages = max_messages
        self.conversation_cache: Dict[str, List[Message]] = {}

    async def initialize(self):
        """Initialize conversation manager"""
        if not self.state_store.connected:
            await self.state_store.connect()

        logger.info("Conversation Manager initialized")

    async def add_message(
        self, conversation_id: str, message: Message, session_id: Optional[str] = None
    ) -> bool:
        """Add a message to conversation"""
        try:
            # Get existing conversation or create new
            conversation = await self.get_conversation(conversation_id)
            if not conversation:
                conversation = []

            # Add message
            conversation.append(message)

            # Trim if exceeding max messages
            if len(conversation) > self.max_messages:
                conversation = conversation[-self.max_messages :]

            # Update cache
            self.conversation_cache[conversation_id] = conversation

            # Save to persistent store
            messages_data = [msg.dict() for msg in conversation]
            await self.state_store.save_conversation(
                conversation_id, messages_data, ttl=604800  # 7 days
            )

            logger.debug(f"Added message to conversation {conversation_id}")
            return True

        except Exception as e:
            logger.error(
                f"Failed to add message to conversation {conversation_id}: {e}"
            )
            return False

    async def get_conversation(
        self, conversation_id: str, limit: Optional[int] = None, offset: int = 0
    ) -> Optional[List[Message]]:
        """Get conversation messages"""
        try:
            # Check cache first
            if conversation_id in self.conversation_cache:
                messages = self.conversation_cache[conversation_id]
                if limit:
                    return messages[offset : offset + limit]
                return messages[offset:]

            # Load from persistent store
            conversation_data = await self.state_store.get_conversation(conversation_id)
            if conversation_data and "messages" in conversation_data:
                messages = [Message(**msg) for msg in conversation_data["messages"]]
                self.conversation_cache[conversation_id] = messages

                if limit:
                    return messages[offset : offset + limit]
                return messages[offset:]

            return None

        except Exception as e:
            logger.error(f"Failed to get conversation {conversation_id}: {e}")
            return None

    async def get_conversation_summary(
        self, conversation_id: str
    ) -> Optional[Dict[str, Any]]:
        """Get conversation summary"""
        try:
            conversation = await self.get_conversation(conversation_id)
            if not conversation:
                return None

            summary = {
                "conversation_id": conversation_id,
                "total_messages": len(conversation),
                "first_message": (
                    conversation[0].timestamp.isoformat() if conversation else None
                ),
                "last_message": (
                    conversation[-1].timestamp.isoformat() if conversation else None
                ),
                "participants": set(),
                "message_types": {},
            }

            for msg in conversation:
                summary["participants"].add(msg.role)
                summary["message_types"][msg.role] = (
                    summary["message_types"].get(msg.role, 0) + 1
                )

            summary["participants"] = list(summary["participants"])

            return summary

        except Exception as e:
            logger.error(f"Failed to get conversation summary {conversation_id}: {e}")
            return None

    async def search_conversation(
        self, conversation_id: str, query: str, case_sensitive: bool = False
    ) -> List[Tuple[int, Message]]:
        """Search for messages in conversation"""
        try:
            conversation = await self.get_conversation(conversation_id)
            if not conversation:
                return []

            results = []
            query_lower = query if case_sensitive else query.lower()

            for i, message in enumerate(conversation):
                content = message.content if case_sensitive else message.content.lower()
                if query_lower in content:
                    results.append((i, message))

            return results

        except Exception as e:
            logger.error(f"Failed to search conversation {conversation_id}: {e}")
            return []

    async def get_recent_messages(
        self, conversation_id: str, count: int = 10
    ) -> List[Message]:
        """Get recent messages from conversation"""
        try:
            conversation = await self.get_conversation(conversation_id)
            if not conversation:
                return []

            return conversation[-count:]

        except Exception as e:
            logger.error(f"Failed to get recent messages from {conversation_id}: {e}")
            return []

    async def clear_conversation(
        self, conversation_id: str, keep_last_n: int = 0
    ) -> bool:
        """Clear conversation, optionally keeping last N messages"""
        try:
            if keep_last_n > 0:
                conversation = await self.get_conversation(conversation_id)
                if conversation and len(conversation) > keep_last_n:
                    # Keep last N messages
                    conversation = conversation[-keep_last_n:]
                    self.conversation_cache[conversation_id] = conversation

                    messages_data = [msg.dict() for msg in conversation]
                    await self.state_store.save_conversation(
                        conversation_id, messages_data, ttl=604800
                    )
                else:
                    # Nothing to clear or already <= keep_last_n
                    return True
            else:
                # Clear completely
                if conversation_id in self.conversation_cache:
                    del self.conversation_cache[conversation_id]

                await self.state_store.delete_state(
                    self.state_store.StateType.CONVERSATION_STATE,
                    f"conversation:{conversation_id}",
                )

            logger.info(
                f"Cleared conversation {conversation_id}, kept last {keep_last_n} messages"
            )
            return True

        except Exception as e:
            logger.error(f"Failed to clear conversation {conversation_id}: {e}")
            return False

    async def merge_conversations(self, source_id: str, target_id: str) -> bool:
        """Merge two conversations"""
        try:
            source_conv = await self.get_conversation(source_id)
            target_conv = await self.get_conversation(target_id)

            if not source_conv:
                return False

            if not target_conv:
                target_conv = []

            # Merge messages, preserving order by timestamp
            merged = sorted(source_conv + target_conv, key=lambda x: x.timestamp)

            # Trim if exceeding max messages
            if len(merged) > self.max_messages:
                merged = merged[-self.max_messages :]

            # Update target conversation
            self.conversation_cache[target_id] = merged
            messages_data = [msg.dict() for msg in merged]
            await self.state_store.save_conversation(
                target_id, messages_data, ttl=604800
            )

            # Clear source conversation
            await self.clear_conversation(source_id, 0)

            logger.info(f"Merged conversation {source_id} into {target_id}")
            return True

        except Exception as e:
            logger.error(
                f"Failed to merge conversations {source_id} -> {target_id}: {e}"
            )
            return False

    async def cleanup_old_conversations(self, max_age_days: int = 30) -> bool:
        """Clean up old conversations older than max_age_days"""
        try:
            cutoff_date = datetime.now() - timedelta(days=max_age_days)
            cleaned_count = 0

            # Get all conversation IDs from cache
            cached_ids = list(self.conversation_cache.keys())

            for conversation_id in cached_ids:
                conversation = await self.get_conversation(conversation_id)

                if not conversation:
                    continue

                # Check if last message is older than cutoff
                last_message = conversation[-1]
                if last_message.timestamp < cutoff_date:
                    # Delete old conversation
                    await self.clear_conversation(conversation_id, keep_last_n=0)
                    cleaned_count += 1

            logger.info(
                f"Cleaned up {cleaned_count} conversations older than {max_age_days} days"
            )
            return True

        except Exception as e:
            logger.error(f"Failed to cleanup old conversations: {e}")
            return False

    async def get_conversation_stats(self) -> Dict[str, Any]:
        """Get conversation manager statistics"""
        stats = {
            "cached_conversations": len(self.conversation_cache),
            "max_messages": self.max_messages,
            "total_messages_cached": sum(
                len(conv) for conv in self.conversation_cache.values()
            ),
            "conversation_sizes": {},
        }

        for conv_id, messages in self.conversation_cache.items():
            size = len(messages)
            stats["conversation_sizes"][size] = (
                stats["conversation_sizes"].get(size, 0) + 1
            )

        return stats
