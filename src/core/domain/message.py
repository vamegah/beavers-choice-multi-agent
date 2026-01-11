# src/core/domain/message.py
"""
Core domain model for messages
"""
import uuid
from collections import deque
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Deque, Dict, List, Optional

from src.utils.llm.prompt_templates import AgentRole

from ..constants import MessageType, Priority
from ..schemas import Message as MessageSchema


@dataclass
class Message:
    """Domain model for a message"""

    id: str = field(default_factory=lambda: str(uuid.uuid4()))
    content: str = ""
    message_type: MessageType = MessageType.USER_INPUT
    sender_id: Optional[str] = None
    sender_role: Optional[AgentRole] = None
    receiver_id: Optional[str] = None
    receiver_role: Optional[AgentRole] = None
    conversation_id: Optional[str] = None
    metadata: Dict[str, Any] = field(default_factory=dict)
    priority: Priority = Priority.MEDIUM
    requires_response: bool = True
    created_at: datetime = field(default_factory=datetime.now)

    def __post_init__(self):
        """Validate message after initialization"""
        if not self.content.strip():
            raise ValueError("Message content cannot be empty")

        if len(self.content) > 10000:
            raise ValueError("Message content too long")

    def to_schema(self) -> MessageSchema:
        """Convert to Pydantic schema"""
        return MessageSchema(
            id=uuid.UUID(self.id),
            content=self.content,
            message_type=self.message_type,
            sender_id=self.sender_id,
            sender_role=self.sender_role,
            receiver_id=self.receiver_id,
            receiver_role=self.receiver_role,
            conversation_id=self.conversation_id,
            metadata=self.metadata,
            priority=self.priority,
            requires_response=self.requires_response,
            created_at=self.created_at,
            updated_at=datetime.now(),
        )

    @classmethod
    def from_schema(cls, schema: MessageSchema) -> "Message":
        """Create from Pydantic schema"""
        return cls(
            id=str(schema.id),
            content=schema.content,
            message_type=schema.message_type,
            sender_id=schema.sender_id,
            sender_role=schema.sender_role,
            receiver_id=schema.receiver_id,
            receiver_role=schema.receiver_role,
            conversation_id=schema.conversation_id,
            metadata=schema.metadata,
            priority=schema.priority,
            requires_response=schema.requires_response,
            created_at=schema.created_at,
        )

    def is_high_priority(self) -> bool:
        """Check if message is high priority"""
        return self.priority in [Priority.HIGH, Priority.CRITICAL, Priority.EMERGENCY]

    def is_system_message(self) -> bool:
        """Check if message is a system message"""
        return self.message_type == MessageType.SYSTEM

    def get_response_recipient(self) -> Optional[str]:
        """Get the recipient for a response"""
        if self.requires_response and self.sender_id:
            return self.sender_id
        return None


@dataclass
class MessageHistory:
    """Manages message history for conversations"""

    def __init__(self, max_history: int = 50):
        self.max_history = max_history
        self.messages: Deque[Message] = deque(maxlen=max_history)
        self.conversation_id: Optional[str] = None

    def add_message(self, message: Message):
        """Add a message to history"""
        if self.conversation_id is None and message.conversation_id:
            self.conversation_id = message.conversation_id

        self.messages.append(message)

    def get_recent_messages(self, count: int = 10) -> List[Message]:
        """Get recent messages"""
        return list(self.messages)[-count:]

    def get_messages_by_type(self, message_type: MessageType) -> List[Message]:
        """Get messages by type"""
        return [msg for msg in self.messages if msg.message_type == message_type]

    def get_messages_by_sender(self, sender_id: str) -> List[Message]:
        """Get messages by sender"""
        return [msg for msg in self.messages if msg.sender_id == sender_id]

    def get_messages_by_receiver(self, receiver_id: str) -> List[Message]:
        """Get messages by receiver"""
        return [msg for msg in self.messages if msg.receiver_id == receiver_id]

    def get_conversation_summary(self) -> Dict[str, Any]:
        """Get conversation summary"""
        if not self.messages:
            return {}

        return {
            "conversation_id": self.conversation_id,
            "total_messages": len(self.messages),
            "first_message": self.messages[0].content[:100] if self.messages else "",
            "last_message": self.messages[-1].content[:100] if self.messages else "",
            "participants": self._get_participants(),
            "last_active": self.messages[-1].created_at if self.messages else None,
        }

    def _get_participants(self) -> List[str]:
        """Get unique participants"""
        participants = set()
        for msg in self.messages:
            if msg.sender_id:
                participants.add(msg.sender_id)
            if msg.receiver_id:
                participants.add(msg.receiver_id)
        return list(participants)

    def clear(self):
        """Clear message history"""
        self.messages.clear()
        self.conversation_id = None
