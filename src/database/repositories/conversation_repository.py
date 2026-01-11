# src/database/repositories/conversation_repository.py
"""
Repository for conversation and message operations.
"""

from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional, Tuple
from uuid import UUID

from sqlalchemy import and_, asc, desc, distinct, func, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import joinedload

from src.config.logging import get_logger
from src.database.core.models import (
    Agent,
    Conversation,
    Customer,
    Message,
    PriorityLevel,
)
from src.database.crud.base_crud import CRUDBase

logger = get_logger(__name__)


class ConversationRepository(CRUDBase[Conversation]):
    """Repository for conversation operations."""

    def __init__(self):
        super().__init__(Conversation)
        self.message_crud = CRUDBase(Message)
        self.customer_crud = CRUDBase(Customer)
        self.agent_crud = CRUDBase(Agent)

    async def get_by_session_id(
        self, db: AsyncSession, session_id: str
    ) -> Optional[Conversation]:
        """Get conversation by session ID."""
        return await self.get_by(db, session_id=session_id)

    async def get_conversation_with_messages(
        self, db: AsyncSession, conversation_id: UUID, limit_messages: int = 100
    ) -> Optional[Dict[str, Any]]:
        """Get conversation with its messages."""
        conversation = await self.get(db, conversation_id)
        if not conversation:
            return None

        # Get messages
        messages_query = (
            select(Message)
            .where(Message.conversation_id == conversation_id)
            .order_by(Message.sequence_number)
            .limit(limit_messages)
        )

        messages_result = await db.execute(messages_query)
        messages = messages_result.scalars().all()

        # Get customer
        customer = None
        if conversation.customer_id:
            customer = await self.customer_crud.get(db, conversation.customer_id)

        # Get assigned agent
        agent = None
        if conversation.assigned_agent_id:
            agent = await self.agent_crud.get(db, conversation.assigned_agent_id)

        return {
            "conversation": conversation,
            "customer": customer,
            "assigned_agent": agent,
            "messages": messages,
            "message_count": len(messages),
        }

    async def create_conversation(
        self,
        db: AsyncSession,
        initial_message: str,
        customer_id: Optional[UUID] = None,
        topic: Optional[str] = None,
        channel: str = "web",
        **kwargs,
    ) -> Conversation:
        """Create a new conversation with initial message."""
        conversation_data = {
            "initial_query": initial_message,
            "customer_id": customer_id,
            "topic": topic,
            "channel": channel,
            "message_count": 1,
            **kwargs,
        }

        conversation = await self.create(db, conversation_data, commit=False)

        # Create initial message
        message_data = {
            "conversation_id": conversation.id,
            "sequence_number": 1,
            "sender_type": "user",
            "sender_id": str(customer_id) if customer_id else "anonymous",
            "content": initial_message,
            "timestamp": datetime.now(timezone.utc),
        }

        message = Message(**message_data)
        db.add(message)

        await db.commit()
        await db.refresh(conversation)

        logger.info(
            f"Created conversation {conversation.session_id} with customer {customer_id}"
        )
        return conversation

    async def add_message_to_conversation(
        self,
        db: AsyncSession,
        conversation_id: UUID,
        sender_type: str,
        content: str,
        sender_id: Optional[str] = None,
        sender_name: Optional[str] = None,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> Tuple[Message, Conversation]:
        """Add a message to a conversation."""
        conversation = await self.get(db, conversation_id)
        if not conversation:
            raise ValueError(f"Conversation not found: {conversation_id}")

        # Get next sequence number
        max_seq_query = select(func.max(Message.sequence_number)).where(
            Message.conversation_id == conversation_id
        )
        max_seq_result = await db.execute(max_seq_query)
        max_seq = max_seq_result.scalar() or 0

        # Create message
        message_data = {
            "conversation_id": conversation_id,
            "sequence_number": max_seq + 1,
            "sender_type": sender_type,
            "sender_id": sender_id,
            "sender_name": sender_name,
            "content": content,
            "metadata": metadata or {},
            "timestamp": datetime.now(timezone.utc),
        }

        if sender_type == "agent":
            message_data["processed_by_agent"] = True
            message_data["delivered_at"] = datetime.now(timezone.utc)

        message = await self.message_crud.create(db, message_data, commit=False)

        # Update conversation
        conversation.message_count += 1
        conversation.updated_at = datetime.now(timezone.utc)

        await db.commit()
        await db.refresh(conversation)
        await db.refresh(message)

        logger.debug(f"Added message to conversation {conversation.session_id}")
        return message, conversation

    async def get_active_conversations(
        self,
        db: AsyncSession,
        assigned_agent_id: Optional[UUID] = None,
        priority: Optional[PriorityLevel] = None,
        limit: int = 50,
    ) -> List[Conversation]:
        """Get active conversations."""
        filters = {"status": "active"}

        if assigned_agent_id:
            filters["assigned_agent_id"] = assigned_agent_id

        if priority:
            filters["priority"] = priority

        return await self.get_multi(
            db, filters=filters, limit=limit, order_by="created_at", descending=True
        )

    async def get_unassigned_conversations(
        self, db: AsyncSession, hours_old: int = 1, limit: int = 20
    ) -> List[Conversation]:
        """Get conversations that have been unassigned for too long."""
        cutoff_time = datetime.now(timezone.utc) - timedelta(hours=hours_old)

        query = (
            select(Conversation)
            .where(
                and_(
                    Conversation.status == "active",
                    Conversation.assigned_agent_id.is_(None),
                    Conversation.created_at < cutoff_time,
                )
            )
            .order_by(Conversation.priority.desc(), Conversation.created_at)
            .limit(limit)
        )

        result = await db.execute(query)
        return result.scalars().all()

    async def assign_conversation_to_agent(
        self,
        db: AsyncSession,
        conversation_id: UUID,
        agent_id: UUID,
        reason: Optional[str] = None,
    ) -> Optional[Conversation]:
        """Assign a conversation to an agent."""
        conversation = await self.get(db, conversation_id)
        if not conversation:
            return None

        agent = await self.agent_crud.get(db, agent_id)
        if not agent:
            raise ValueError(f"Agent not found: {agent_id}")

        # Add system message about assignment
        await self.add_message_to_conversation(
            db,
            conversation_id,
            sender_type="system",
            content=f"Conversation assigned to {agent.name} ({reason or 'auto-assignment'})",
            sender_id="system",
            sender_name="System",
        )

        # Update conversation
        update_data = {
            "assigned_agent_id": agent_id,
            "updated_at": datetime.now(timezone.utc),
        }

        return await self.update(db, db_obj=conversation, obj_in=update_data)

    async def escalate_conversation(
        self,
        db: AsyncSession,
        conversation_id: UUID,
        reason: str,
        target_priority: PriorityLevel = PriorityLevel.HIGH,
    ) -> Optional[Conversation]:
        """Escalate a conversation to higher priority."""
        conversation = await self.get(db, conversation_id)
        if not conversation:
            return None

        # Add system message about escalation
        await self.add_message_to_conversation(
            db,
            conversation_id,
            sender_type="system",
            content=f"Conversation escalated: {reason}",
            sender_id="system",
            sender_name="System",
        )

        # Update conversation
        update_data = {
            "priority": target_priority,
            "status": "escalated",
            "updated_at": datetime.now(timezone.utc),
        }

        return await self.update(db, db_obj=conversation, obj_in=update_data)

    async def resolve_conversation(
        self,
        db: AsyncSession,
        conversation_id: UUID,
        summary: Optional[str] = None,
        satisfaction_score: Optional[int] = None,
    ) -> Optional[Conversation]:
        """Mark a conversation as resolved."""
        conversation = await self.get(db, conversation_id)
        if not conversation:
            return None

        # Calculate resolution time
        resolution_time = None
        if conversation.created_at:
            resolution_time = (
                datetime.now(timezone.utc) - conversation.created_at
            ).total_seconds()

        # Add system message about resolution
        await self.add_message_to_conversation(
            db,
            conversation_id,
            sender_type="system",
            content="Conversation marked as resolved",
            sender_id="system",
            sender_name="System",
        )

        # Update conversation
        update_data = {
            "status": "resolved",
            "summary": summary,
            "customer_satisfaction": satisfaction_score,
            "resolution_time": resolution_time,
            "resolved_at": datetime.now(timezone.utc),
            "updated_at": datetime.now(timezone.utc),
        }

        return await self.update(db, db_obj=conversation, obj_in=update_data)

    async def get_conversation_analytics(
        self,
        db: AsyncSession,
        start_date: Optional[datetime] = None,
        end_date: Optional[datetime] = None,
    ) -> Dict[str, Any]:
        """Get conversation analytics for a period."""
        # Default to last 30 days
        if not end_date:
            end_date = datetime.now(timezone.utc)
        if not start_date:
            start_date = end_date - timedelta(days=30)

        # Total conversations
        total_query = select(
            func.count(Conversation.id).label("total_conversations"),
            func.count(distinct(Conversation.customer_id)).label("unique_customers"),
            func.avg(Conversation.resolution_time).label("avg_resolution_time"),
        ).where(
            and_(
                Conversation.created_at >= start_date,
                Conversation.created_at <= end_date,
            )
        )

        total_result = await db.execute(total_query)
        total_stats = total_result.first()

        # Conversations by status
        status_query = (
            select(Conversation.status, func.count(Conversation.id).label("count"))
            .where(
                and_(
                    Conversation.created_at >= start_date,
                    Conversation.created_at <= end_date,
                )
            )
            .group_by(Conversation.status)
        )

        status_result = await db.execute(status_query)
        status_stats = {row.status: row.count for row in status_result.all()}

        # Conversations by priority
        priority_query = (
            select(Conversation.priority, func.count(Conversation.id).label("count"))
            .where(
                and_(
                    Conversation.created_at >= start_date,
                    Conversation.created_at <= end_date,
                )
            )
            .group_by(Conversation.priority)
        )

        priority_result = await db.execute(priority_query)
        priority_stats = {
            row.priority.value: row.count for row in priority_result.all()
        }

        # Conversations by channel
        channel_query = (
            select(Conversation.channel, func.count(Conversation.id).label("count"))
            .where(
                and_(
                    Conversation.created_at >= start_date,
                    Conversation.created_at <= end_date,
                )
            )
            .group_by(Conversation.channel)
        )

        channel_result = await db.execute(channel_query)
        channel_stats = {row.channel: row.count for row in channel_result.all()}

        # Agent performance
        agent_query = (
            select(
                Conversation.assigned_agent_id,
                Agent.name,
                func.count(Conversation.id).label("conversation_count"),
                func.avg(Conversation.resolution_time).label("avg_resolution_time"),
                func.avg(Conversation.customer_satisfaction).label("avg_satisfaction"),
            )
            .join(Agent, Agent.id == Conversation.assigned_agent_id)
            .where(
                and_(
                    Conversation.created_at >= start_date,
                    Conversation.created_at <= end_date,
                    Conversation.assigned_agent_id.is_not(None),
                    Conversation.status == "resolved",
                )
            )
            .group_by(Conversation.assigned_agent_id, Agent.name)
        )

        agent_result = await db.execute(agent_query)
        agent_stats = [
            {
                "agent_id": str(row.assigned_agent_id),
                "agent_name": row.name,
                "conversation_count": row.conversation_count,
                "avg_resolution_time": round(row.avg_resolution_time or 0, 2),
                "avg_satisfaction": round(row.avg_satisfaction or 0, 2),
            }
            for row in agent_result.all()
        ]

        # Daily trends
        daily_query = (
            select(
                func.date(Conversation.created_at).label("conversation_date"),
                func.count(Conversation.id).label("conversation_count"),
                func.avg(Conversation.resolution_time).label("avg_resolution_time"),
            )
            .where(
                and_(
                    Conversation.created_at >= start_date,
                    Conversation.created_at <= end_date,
                )
            )
            .group_by(func.date(Conversation.created_at))
            .order_by(func.date(Conversation.created_at))
        )

        daily_result = await db.execute(daily_query)
        daily_trends = [
            {
                "date": row.conversation_date.isoformat(),
                "conversation_count": row.conversation_count,
                "avg_resolution_time": round(row.avg_resolution_time or 0, 2),
            }
            for row in daily_result.all()
        ]

        return {
            "period": {
                "start_date": start_date.isoformat(),
                "end_date": end_date.isoformat(),
            },
            "overall_metrics": {
                "total_conversations": total_stats.total_conversations or 0,
                "unique_customers": total_stats.unique_customers or 0,
                "avg_resolution_time": round(total_stats.avg_resolution_time or 0, 2),
            },
            "status_distribution": status_stats,
            "priority_distribution": priority_stats,
            "channel_distribution": channel_stats,
            "agent_performance": agent_stats,
            "daily_trends": daily_trends,
        }

    async def analyze_conversation_sentiment(
        self, db: AsyncSession, conversation_id: UUID
    ) -> Dict[str, Any]:
        """Analyze sentiment of messages in a conversation."""
        messages_query = (
            select(Message)
            .where(
                and_(
                    Message.conversation_id == conversation_id,
                    Message.sentiment_score.is_not(None),
                )
            )
            .order_by(Message.sequence_number)
        )

        messages_result = await db.execute(messages_query)
        messages = messages_result.scalars().all()

        if not messages:
            return {
                "conversation_id": str(conversation_id),
                "message_count": 0,
                "sentiment_analysis": "No sentiment data available",
            }

        # Calculate sentiment metrics
        sentiment_scores = [
            msg.sentiment_score for msg in messages if msg.sentiment_score is not None
        ]

        avg_sentiment = (
            sum(sentiment_scores) / len(sentiment_scores) if sentiment_scores else 0
        )

        # Categorize sentiment
        if avg_sentiment > 0.3:
            overall_sentiment = "positive"
        elif avg_sentiment < -0.3:
            overall_sentiment = "negative"
        else:
            overall_sentiment = "neutral"

        # Track sentiment trend
        sentiment_trend = []
        for i, msg in enumerate(messages[:10]):  # Last 10 messages
            if msg.sentiment_score is not None:
                sentiment_trend.append(
                    {
                        "message_number": msg.sequence_number,
                        "sentiment": msg.sentiment_score,
                        "sender": msg.sender_type,
                    }
                )

        # Identify key phrases/intents
        intents = {}
        for msg in messages:
            if msg.intent:
                intents[msg.intent] = intents.get(msg.intent, 0) + 1

        return {
            "conversation_id": str(conversation_id),
            "message_count": len(messages),
            "sentiment_analysis": {
                "average_sentiment": round(avg_sentiment, 3),
                "overall_sentiment": overall_sentiment,
                "sentiment_range": {
                    "min": min(sentiment_scores) if sentiment_scores else 0,
                    "max": max(sentiment_scores) if sentiment_scores else 0,
                },
            },
            "sentiment_trend": sentiment_trend,
            "common_intents": [
                {"intent": intent, "count": count}
                for intent, count in sorted(
                    intents.items(), key=lambda x: x[1], reverse=True
                )[:5]
            ],
        }

    async def get_conversation_summary(
        self, db: AsyncSession, conversation_id: UUID, max_messages: int = 50
    ) -> Dict[str, Any]:
        """Generate a summary of a conversation."""
        conversation_data = await self.get_conversation_with_messages(
            db, conversation_id, max_messages
        )

        if not conversation_data:
            return {"error": "Conversation not found"}

        conversation = conversation_data["conversation"]
        messages = conversation_data["messages"]

        # Extract key information
        user_messages = [msg for msg in messages if msg.sender_type == "user"]
        agent_messages = [msg for msg in messages if msg.sender_type == "agent"]

        # Identify main topics from message intents
        topics = {}
        for msg in messages:
            if msg.intent:
                topics[msg.intent] = topics.get(msg.intent, 0) + 1

        # Extract key entities
        entities = {}
        for msg in messages:
            if msg.entities:
                for entity in msg.entities:
                    entity_type = entity.get("type")
                    entity_value = entity.get("value")
                    if entity_type and entity_value:
                        if entity_type not in entities:
                            entities[entity_type] = []
                        if entity_value not in entities[entity_type]:
                            entities[entity_type].append(entity_value)

        # Generate summary points
        summary_points = []

        if conversation.topic:
            summary_points.append(f"Topic: {conversation.topic}")

        if topics:
            main_topic = max(topics.items(), key=lambda x: x[1])[0]
            summary_points.append(f"Main intent: {main_topic}")

        if conversation.resolution_time:
            summary_points.append(
                f"Resolved in {conversation.resolution_time:.0f} seconds"
            )

        if conversation.customer_satisfaction:
            summary_points.append(
                f"Customer satisfaction: {conversation.customer_satisfaction}/5"
            )

        return {
            "conversation_id": str(conversation_id),
            "session_id": conversation.session_id,
            "status": conversation.status,
            "priority": conversation.priority.value,
            "created_at": conversation.created_at.isoformat(),
            "duration_seconds": conversation.resolution_time,
            "summary": {
                "total_messages": len(messages),
                "user_messages": len(user_messages),
                "agent_messages": len(agent_messages),
                "main_topics": [
                    {"topic": topic, "count": count}
                    for topic, count in sorted(
                        topics.items(), key=lambda x: x[1], reverse=True
                    )[:3]
                ],
                "key_entities": entities,
                "summary_points": summary_points,
            },
            "customer": {
                "id": (
                    str(conversation.customer_id) if conversation.customer_id else None
                ),
                "name": (
                    conversation_data["customer"].full_name
                    if conversation_data["customer"]
                    else None
                ),
            },
            "assigned_agent": {
                "id": (
                    str(conversation.assigned_agent_id)
                    if conversation.assigned_agent_id
                    else None
                ),
                "name": (
                    conversation_data["assigned_agent"].name
                    if conversation_data["assigned_agent"]
                    else None
                ),
            },
        }

    async def close_stale_conversations(
        self, db: AsyncSession, days_inactive: int = 7
    ) -> int:
        """Close conversations that have been inactive for too long."""
        cutoff_date = datetime.now(timezone.utc) - timedelta(days=days_inactive)

        # Find stale conversations
        stale_query = select(Conversation).where(
            and_(Conversation.status == "active", Conversation.updated_at < cutoff_date)
        )

        stale_result = await db.execute(stale_query)
        stale_conversations = stale_result.scalars().all()

        closed_count = 0

        for conversation in stale_conversations:
            # Add system message
            await self.add_message_to_conversation(
                db,
                conversation.id,
                sender_type="system",
                content=f"Conversation automatically closed due to {days_inactive} days of inactivity",
                sender_id="system",
                sender_name="System",
            )

            # Update conversation status
            await self.update(
                db,
                db_obj=conversation,
                obj_in={
                    "status": "archived",
                    "summary": f"Auto-closed after {days_inactive} days of inactivity",
                },
            )

            closed_count += 1

        logger.info(f"Closed {closed_count} stale conversations")
        return closed_count
