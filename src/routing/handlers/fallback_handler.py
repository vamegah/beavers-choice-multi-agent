# src/routing/handlers/fallback_handler.py
import random
from datetime import datetime
from typing import Any, Dict, List, Optional

from src.config.logging import get_logger
from src.core.schemas import AgentRole
from src.routing.core.route import Route

logger = get_logger(__name__)


class FallbackHandler:
    """Handles fallback routing when no suitable agents are found"""

    def __init__(self):
        self.fallback_strategies = self._load_fallback_strategies()
        self.fallback_history = []
        self.max_history_size = 500

    def _load_fallback_strategies(self) -> List[Dict[str, Any]]:
        """Load fallback routing strategies"""
        return [
            {
                "name": "general_assistance",
                "description": "Route to general assistance agents",
                "agent_roles": [AgentRole.CUSTOMER_SUPPORT, AgentRole.SALES],
                "confidence": 0.7,
                "conditions": ["unknown_intent", "general_inquiry"],
            },
            {
                "name": "escalation_to_human",
                "description": "Escalate to human agent",
                "agent_roles": [AgentRole.SUPERVISOR],
                "confidence": 0.8,
                "conditions": ["complex_query", "multiple_failures"],
            },
            {
                "name": "knowledge_base_search",
                "description": "Search knowledge base for answer",
                "agent_roles": [AgentRole.RAG_PRODUCT, AgentRole.RAG_POLICY],
                "confidence": 0.6,
                "conditions": ["information_request", "product_question"],
            },
            {
                "name": "multi_agent_attempt",
                "description": "Try multiple agents in sequence",
                "agent_roles": [
                    AgentRole.SALES,
                    AgentRole.CUSTOMER_SUPPORT,
                    AgentRole.RAG_PRODUCT,
                ],
                "confidence": 0.5,
                "conditions": ["ambiguous_request", "low_confidence"],
            },
        ]

    async def get_fallback_routes(
        self, content: str, intent: str, context
    ) -> List[Route]:
        """Get fallback routes for a request"""
        # Analyze why fallback is needed
        fallback_reason = await self._analyze_fallback_reason(content, intent, context)

        # Select appropriate strategy
        strategy = await self._select_fallback_strategy(fallback_reason, intent)

        # Create routes based on strategy
        routes = []
        for agent_role in strategy["agent_roles"]:
            route = Route(
                agent_role=agent_role,
                confidence=strategy["confidence"],
                reason=f"Fallback: {strategy['name']} - {fallback_reason}",
                required_capabilities=["general_assistance", "fallback_handling"],
                estimated_processing_time=2.0,  # Longer for fallback processing
            )
            routes.append(route)

        # Log fallback
        await self._log_fallback(
            content, intent, fallback_reason, strategy["name"], context
        )

        return routes

    async def _analyze_fallback_reason(self, content: str, intent: str, context) -> str:
        """Analyze why fallback routing is needed"""
        reasons = []

        if intent == "unknown":
            reasons.append("unknown_intent")

        if len(content.split()) < 3:
            reasons.append("insufficient_context")

        if context and context.get("previous_routes"):
            if len(context["previous_routes"]) >= 2:
                reasons.append("multiple_failures")

        # Check for ambiguity
        if any(word in content.lower() for word in ["and", "or", "but", "however"]):
            reasons.append("ambiguous_request")

        # Check for complexity
        if len(content.split()) > 50:
            reasons.append("complex_query")

        if not reasons:
            reasons.append("general_fallback")

        return ", ".join(reasons)

    async def _select_fallback_strategy(
        self, fallback_reason: str, intent: str
    ) -> Dict[str, Any]:
        """Select appropriate fallback strategy"""
        # Filter strategies by conditions
        suitable_strategies = []
        for strategy in self.fallback_strategies:
            conditions = strategy["conditions"]

            # Check if any condition matches
            for condition in conditions:
                if condition in fallback_reason or condition == intent:
                    suitable_strategies.append(strategy)
                    break

        if not suitable_strategies:
            # Default to general assistance
            for strategy in self.fallback_strategies:
                if strategy["name"] == "general_assistance":
                    return strategy

        # Select strategy with highest confidence
        suitable_strategies.sort(key=lambda x: x["confidence"], reverse=True)
        return suitable_strategies[0]

    async def _log_fallback(
        self, content: str, intent: str, reason: str, strategy: str, context
    ):
        """Log fallback routing"""
        log_entry = {
            "timestamp": datetime.now().isoformat(),
            "message_id": getattr(context.message, "id", "unknown"),
            "user_id": getattr(context, "user_id", "unknown"),
            "intent": intent,
            "fallback_reason": reason,
            "strategy_used": strategy,
            "content_preview": content[:100],
            "previous_routes": getattr(context, "previous_routes", []),
        }

        self.fallback_history.append(log_entry)

        # Keep history size limited
        if len(self.fallback_history) > self.max_history_size:
            self.fallback_history = self.fallback_history[-self.max_history_size :]

        logger.warning(f"Fallback routing used: {reason} -> {strategy}")

    def get_fallback_stats(self) -> Dict[str, Any]:
        """Get fallback routing statistics"""
        if not self.fallback_history:
            return {"total_fallbacks": 0}

        reasons = [entry["fallback_reason"] for entry in self.fallback_history]
        strategies = [entry["strategy_used"] for entry in self.fallback_history]

        return {
            "total_fallbacks": len(self.fallback_history),
            "common_reasons": {
                reason: reasons.count(reason) for reason in set(reasons)
            },
            "strategy_distribution": {
                strategy: strategies.count(strategy) for strategy in set(strategies)
            },
            "recent_fallbacks": self.fallback_history[-10:][::-1],
            "fallback_rate_percentage": (
                len(self.fallback_history) / max(len(self.fallback_history), 1) * 100
            ),
        }

    async def suggest_improvements(self) -> List[Dict[str, str]]:
        """Suggest improvements based on fallback analysis"""
        improvements = []

        stats = self.get_fallback_stats()

        # Analyze common reasons for fallbacks
        if "unknown_intent" in stats.get("common_reasons", {}):
            if stats["common_reasons"]["unknown_intent"] > 10:
                improvements.append(
                    {
                        "area": "Intent Classification",
                        "suggestion": "Improve intent classification model with more training data",
                        "priority": "high",
                    }
                )

        if "complex_query" in stats.get("common_reasons", {}):
            improvements.append(
                {
                    "area": "Agent Capabilities",
                    "suggestion": "Add specialized agents for complex query handling",
                    "priority": "medium",
                }
            )

        if stats.get("fallback_rate_percentage", 0) > 20:
            improvements.append(
                {
                    "area": "System Architecture",
                    "suggestion": "Review agent coverage and capability gaps",
                    "priority": "high",
                }
            )

        return improvements
