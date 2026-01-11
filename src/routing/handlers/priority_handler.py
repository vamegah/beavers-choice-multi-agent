# src/routing/handlers/__init__.py
"""
Handlers for special routing cases
"""

import re
from datetime import datetime

# src/routing/handlers/priority_handler.py
from typing import Any, Dict, List, Optional

from src.config.logging import get_logger
from src.config.settings import settings

logger = get_logger(__name__)


class PriorityHandler:
    """Handles priority determination for routing"""

    def __init__(self):
        self.priority_keywords = self._load_priority_keywords()
        self.customer_tiers = {}  # Would be loaded from database
        self.priority_history = {}

    def _load_priority_keywords(self) -> Dict[str, Dict[str, Any]]:
        """Load priority-related keywords"""
        return {
            "critical": {
                "keywords": [
                    "emergency",
                    "urgent",
                    "asap",
                    "immediately",
                    "now",
                    "critical",
                ],
                "weight": 5,
                "time_limit_minutes": 15,
            },
            "high": {
                "keywords": ["important", "priority", "need soon", "time sensitive"],
                "weight": 4,
                "time_limit_minutes": 60,
            },
            "medium": {
                "keywords": ["question", "inquiry", "when", "how"],
                "weight": 3,
                "time_limit_minutes": 240,
            },
            "low": {
                "keywords": ["general", "info", "curious", "just wondering"],
                "weight": 2,
                "time_limit_minutes": 480,
            },
        }

    async def determine_priority(
        self, content: str, intent: str, sentiment: str, user_id: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        Determine priority level for a request
        """
        # Start with base priority based on intent
        base_priority = self._get_intent_priority(intent)

        # Adjust based on content keywords
        keyword_priority = self._analyze_keywords(content)

        # Adjust based on sentiment
        sentiment_adjustment = self._adjust_for_sentiment(sentiment)

        # Adjust for customer tier
        customer_adjustment = await self._adjust_for_customer_tier(user_id)

        # Calculate final priority
        final_priority = (
            base_priority
            + keyword_priority
            + sentiment_adjustment
            + customer_adjustment
        )

        # Ensure within bounds
        final_priority = max(1, min(5, final_priority))

        # Determine urgency level
        urgency = self._determine_urgency(final_priority, intent, sentiment)

        # Calculate time limit
        time_limit = self._calculate_time_limit(final_priority, urgency)

        result = {
            "priority": final_priority,
            "urgency": urgency,
            "time_limit_minutes": time_limit,
            "components": {
                "base_priority": base_priority,
                "keyword_priority": keyword_priority,
                "sentiment_adjustment": sentiment_adjustment,
                "customer_adjustment": customer_adjustment,
            },
            "recommended_actions": self._get_recommended_actions(final_priority),
        }

        # Log priority determination
        await self._log_priority_determination(
            user_id, content[:50], final_priority, urgency
        )

        return result

    def _get_intent_priority(self, intent: str) -> int:
        """Get base priority based on intent"""
        intent_priorities = {
            "emergency": 5,
            "complaint": 4,
            "technical_support": 4,
            "return_request": 3,
            "billing": 3,
            "order_status": 3,
            "product_inquiry": 2,
            "pricing": 2,
            "inventory_check": 2,
            "shipping": 2,
            "unknown": 1,
        }

        return intent_priorities.get(intent, 1)

    def _analyze_keywords(self, content: str) -> int:
        """Analyze content for priority keywords"""
        content_lower = content.lower()
        priority_score = 0

        for level, data in self.priority_keywords.items():
            weight = data["weight"]
            for keyword in data["keywords"]:
                if re.search(rf"\b{keyword}\b", content_lower):
                    priority_score += weight
                    break  # Only count each level once

        # Normalize to 0-2 range
        return min(priority_score / 5, 2)

    def _adjust_for_sentiment(self, sentiment: str) -> float:
        """Adjust priority based on sentiment"""
        sentiment_adjustments = {
            "very_negative": 1.5,
            "negative": 1.0,
            "neutral": 0.0,
            "positive": -0.5,
            "very_positive": -1.0,
        }

        return sentiment_adjustments.get(sentiment, 0.0)

    async def _adjust_for_customer_tier(self, user_id: Optional[str]) -> float:
        """Adjust priority based on customer tier"""
        if not user_id:
            return 0.0

        # In production, this would query a database
        # For now, use mock data
        customer_tiers = {
            "premium": 1.0,
            "gold": 0.5,
            "silver": 0.0,
            "bronze": -0.5,
            "new": 0.0,
        }

        # Mock: Determine tier based on user_id pattern
        tier = "silver"  # Default
        if user_id and "premium" in user_id:
            tier = "premium"
        elif user_id and "gold" in user_id:
            tier = "gold"

        return customer_tiers.get(tier, 0.0)

    def _determine_urgency(self, priority: int, intent: str, sentiment: str) -> str:
        """Determine urgency level"""
        if priority >= 5:
            return "critical"
        elif priority >= 4:
            return "high"
        elif priority >= 3:
            return "medium"
        else:
            return "low"

    def _calculate_time_limit(self, priority: int, urgency: str) -> int:
        """Calculate time limit for response"""
        time_limits = {
            "critical": 15,  # 15 minutes
            "high": 60,  # 1 hour
            "medium": 240,  # 4 hours
            "low": 480,  # 8 hours
        }

        return time_limits.get(urgency, 480)

    def _get_recommended_actions(self, priority: int) -> List[str]:
        """Get recommended actions based on priority"""
        actions = []

        if priority >= 5:
            actions.extend(
                [
                    "Immediate agent assignment",
                    "Supervisor notification",
                    "Escalation protocol activated",
                    "Priority queue placement",
                ]
            )
        elif priority >= 4:
            actions.extend(
                [
                    "High-priority queue",
                    "Experienced agent assignment",
                    "Monitor response time",
                ]
            )
        elif priority >= 3:
            actions.extend(["Standard queue", "Monitor for escalation"])
        else:
            actions.extend(["Normal processing", "Batch if appropriate"])

        return actions

    async def assess_priority(
        self, content: str, context: Dict[str, Any], user_id: Optional[str] = None
    ) -> Dict[str, Any]:
        """Public method to assess priority"""
        intent = context.get("intent", "unknown")
        sentiment = context.get("sentiment", "neutral")

        return await self.determine_priority(content, intent, sentiment, user_id)

    async def _log_priority_determination(
        self, user_id: Optional[str], content_preview: str, priority: int, urgency: str
    ):
        """Log priority determination for analytics"""
        log_entry = {
            "timestamp": datetime.now().isoformat(),
            "user_id": user_id,
            "content_preview": content_preview,
            "priority": priority,
            "urgency": urgency,
        }

        # Store in history (in production, this would go to a database)
        key = f"{user_id}_{datetime.now().strftime('%Y%m%d')}"
        if key not in self.priority_history:
            self.priority_history[key] = []

        self.priority_history[key].append(log_entry)

        # Keep history size limited
        if len(self.priority_history[key]) > 100:
            self.priority_history[key] = self.priority_history[key][-100:]

    def get_priority_stats(self, user_id: Optional[str] = None) -> Dict[str, Any]:
        """Get priority determination statistics"""
        if user_id:
            # Get user-specific stats
            user_entries = []
            for key, entries in self.priority_history.items():
                if key.startswith(user_id):
                    user_entries.extend(entries)

            if not user_entries:
                return {"user_id": user_id, "total_decisions": 0}

            priorities = [entry["priority"] for entry in user_entries]

            return {
                "user_id": user_id,
                "total_decisions": len(user_entries),
                "average_priority": sum(priorities) / len(priorities),
                "priority_distribution": {
                    f"level_{i}": priorities.count(i) for i in range(1, 6)
                },
            }
        else:
            # Get global stats
            all_entries = []
            for entries in self.priority_history.values():
                all_entries.extend(entries)

            if not all_entries:
                return {"total_decisions": 0}

            priorities = [entry["priority"] for entry in all_entries]

            return {
                "total_decisions": len(all_entries),
                "average_priority": sum(priorities) / len(priorities),
                "unique_users": len(self.priority_history),
                "priority_distribution": {
                    f"level_{i}": priorities.count(i) for i in range(1, 6)
                },
            }
