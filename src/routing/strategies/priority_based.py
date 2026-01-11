# src/routing/strategies/priority_based.py
import heapq
from datetime import datetime
from typing import Any, Dict, List, Optional

from src.config.logging import get_logger
from src.core.schemas import AgentRole
from src.routing.core.route import Route

logger = get_logger(__name__)


class PriorityBasedStrategy:
    """Priority-based routing strategy"""

    def __init__(self):
        self.priority_weights = self._load_priority_weights()
        self.selection_history = []

    def _load_priority_weights(self) -> Dict[str, float]:
        """Load weights for different priority factors"""
        return {
            "confidence": 0.4,  # Agent confidence score
            "agent_expertise": 0.3,  # Agent expertise in domain
            "load_factor": 0.2,  # Current agent load
            "response_time": 0.1,  # Estimated response time
            "historical_success": 0.05,  # Historical success rate
        }

    async def select_routes(
        self,
        candidate_routes: List[Route],
        agent_load: Dict[AgentRole, int],
        context: Any,
    ) -> List[Route]:
        """
        Select routes based on priority scoring
        """
        if not candidate_routes:
            return []

        # Score each route
        scored_routes = []
        for route in candidate_routes:
            score = await self._calculate_route_score(route, agent_load, context)
            scored_routes.append((score, route))

        # Sort by score (descending)
        scored_routes.sort(key=lambda x: x[0], reverse=True)

        # Select top routes based on context
        max_routes = self._determine_max_routes(context)
        selected_routes = [route for score, route in scored_routes[:max_routes]]

        # Log selection
        await self._log_selection(selected_routes, context)

        logger.debug(f"Priority-based selected {len(selected_routes)} routes")
        return selected_routes

    async def _calculate_route_score(
        self, route: Route, agent_load: Dict[AgentRole, int], context: Any
    ) -> float:
        """Calculate priority score for a route"""
        score = 0.0

        # 1. Confidence factor
        confidence_score = route.confidence * self.priority_weights["confidence"]
        score += confidence_score

        # 2. Agent expertise factor
        expertise_score = self._calculate_expertise_score(route, context)
        score += expertise_score * self.priority_weights["agent_expertise"]

        # 3. Load factor (inverse - lower load is better)
        load = agent_load.get(route.agent_role, 0)
        load_score = max(0, 1.0 - (load / 20))  # Normalize load
        score += load_score * self.priority_weights["load_factor"]

        # 4. Response time factor (faster is better)
        time_score = max(0, 1.0 - (route.estimated_processing_time / 10))
        score += time_score * self.priority_weights["response_time"]

        # 5. Historical success factor
        historical_score = await self._get_historical_success_rate(route.agent_role)
        score += historical_score * self.priority_weights["historical_success"]

        # 6. Contextual adjustments
        context_adjustment = self._apply_contextual_adjustments(route, context)
        score += context_adjustment

        return max(0.0, min(1.0, score))

    def _calculate_expertise_score(self, route: Route, context: Any) -> float:
        """Calculate expertise score based on route capabilities and context"""

        # Define comprehensive expertise mapping for each agent role
        expertise_map = {
            AgentRole.SALES: {
                "product_inquiry": 0.9,
                "pricing": 0.95,
                "quote": 0.9,
                "discount": 0.85,
                "order": 0.8,
                "catalog": 0.85,
            },
            AgentRole.INVENTORY: {
                "inventory_check": 0.95,
                "stock": 0.95,
                "availability": 0.9,
                "warehouse": 0.85,
                "restock": 0.8,
            },
            AgentRole.CUSTOMER_SUPPORT: {
                "technical_support": 0.9,
                "complaint": 0.95,
                "issue": 0.9,
                "problem": 0.9,
                "help": 0.85,
                "question": 0.8,
            },
            AgentRole.LOGISTICS: {
                "shipping": 0.95,
                "delivery": 0.95,
                "tracking": 0.9,
                "transport": 0.85,
                "warehouse": 0.75,
            },
            AgentRole.BILLING: {
                "billing": 0.95,
                "invoice": 0.95,
                "payment": 0.9,
                "charge": 0.85,
                "refund": 0.8,
                "account": 0.8,
            },
            AgentRole.RAG_PRODUCT: {
                "product_inquiry": 0.9,
                "specification": 0.95,
                "feature": 0.9,
                "comparison": 0.85,
                "catalog": 0.8,
            },
            AgentRole.RAG_POLICY: {
                "return_request": 0.95,
                "policy": 0.95,
                "warranty": 0.9,
                "terms": 0.85,
                "compliance": 0.8,
            },
        }

        # Extract intent from context
        intent = self._extract_intent_from_context(context)

        # Get agent expertise for the detected intent
        agent_expertise = expertise_map.get(route.agent_role, {})
        expertise_score = agent_expertise.get(intent, 0.5)

        # Apply boosting factors
        if hasattr(route, "metadata"):
            # Boost if route has specific capabilities matching the intent
            if route.metadata.get("specializations") and intent in route.metadata.get(
                "specializations", []
            ):
                expertise_score = min(1.0, expertise_score * 1.1)

            # Consider agent's training level
            training_level = route.metadata.get("training_level", "standard")
            if training_level == "expert":
                expertise_score = min(1.0, expertise_score * 1.05)

        return expertise_score

    def _extract_intent_from_context(self, context: Any) -> str:
        """Extract intent from context message"""
        if not hasattr(context, "message") or not hasattr(context.message, "content"):
            return "general"

        content_lower = context.message.content.lower()

        # Define intent keywords with priority (more specific first)
        intent_keywords = {
            "inventory_check": [
                "stock",
                "available",
                "in stock",
                "availability",
                "inventory",
            ],
            "shipping": ["ship", "delivery", "tracking", "deliver", "transport"],
            "billing": ["invoice", "bill", "payment", "charge", "account"],
            "return_request": ["return", "refund", "exchange", "warranty"],
            "pricing": ["price", "cost", "quote", "discount", "how much"],
            "technical_support": [
                "problem",
                "issue",
                "not working",
                "broken",
                "error",
                "help",
            ],
            "complaint": ["complaint", "unhappy", "dissatisfied", "poor"],
            "specification": [
                "specification",
                "spec",
                "feature",
                "detail",
                "technical",
            ],
            "order": ["order", "purchase", "buy"],
            "policy": ["policy", "terms", "conditions", "compliance"],
        }

        # Check for intent matches
        for intent, keywords in intent_keywords.items():
            if any(keyword in content_lower for keyword in keywords):
                return intent

        return "product_inquiry"  # Default intent

    async def _get_historical_success_rate(self, agent_role: AgentRole) -> float:
        """Get historical success rate for an agent role based on selection history"""
        if not self.selection_history:
            # Default success rates when no history available
            default_rates = {
                AgentRole.SALES: 0.85,
                AgentRole.INVENTORY: 0.90,
                AgentRole.CUSTOMER_SUPPORT: 0.80,
                AgentRole.LOGISTICS: 0.88,
                AgentRole.BILLING: 0.82,
                AgentRole.RAG_PRODUCT: 0.75,
                AgentRole.RAG_POLICY: 0.78,
            }
            return default_rates.get(agent_role, 0.70)

        # Calculate success rate from historical selections
        total_selections = 0
        successful_selections = 0

        for entry in self.selection_history:
            for agent_info in entry["selected_agents"]:
                if agent_info["role"] == agent_role.value:
                    total_selections += 1
                    # Consider selection successful if confidence was high
                    # and score was above threshold
                    if (
                        agent_info.get("confidence", 0) > 0.7
                        and agent_info.get("score", 0) > 0.6
                    ):
                        successful_selections += 1

        if total_selections == 0:
            # Fall back to default if agent hasn't been selected
            default_rates = {
                AgentRole.SALES: 0.85,
                AgentRole.INVENTORY: 0.90,
                AgentRole.CUSTOMER_SUPPORT: 0.80,
                AgentRole.LOGISTICS: 0.88,
                AgentRole.BILLING: 0.82,
                AgentRole.RAG_PRODUCT: 0.75,
                AgentRole.RAG_POLICY: 0.78,
            }
            return default_rates.get(agent_role, 0.70)

        # Calculate success rate with smoothing factor to prevent extreme values
        success_rate = successful_selections / total_selections

        # Apply exponential moving average with recent history weighted more
        recent_entries = self.selection_history[-100:]  # Last 100 selections
        recent_total = 0
        recent_successful = 0

        for entry in recent_entries:
            for agent_info in entry["selected_agents"]:
                if agent_info["role"] == agent_role.value:
                    recent_total += 1
                    if (
                        agent_info.get("confidence", 0) > 0.7
                        and agent_info.get("score", 0) > 0.6
                    ):
                        recent_successful += 1

        if recent_total > 0:
            recent_rate = recent_successful / recent_total
            # Weight recent performance more heavily (70% recent, 30% all-time)
            success_rate = 0.7 * recent_rate + 0.3 * success_rate

        # Clamp between reasonable bounds
        return max(0.5, min(0.95, success_rate))

    def _apply_contextual_adjustments(self, route: Route, context: Any) -> float:
        """Apply contextual adjustments to score"""
        adjustment = 0.0

        # Priority boost for high-priority requests
        if hasattr(context, "priority") and context.priority >= 4:
            adjustment += 0.1

        # Urgency boost
        if hasattr(context, "urgency") and context.urgency == "critical":
            adjustment += 0.15

        # Penalty for recently failed routes
        if hasattr(context, "previous_routes"):
            if route.agent_role in context.previous_routes:
                adjustment -= 0.2

        return adjustment

    def _determine_max_routes(self, context: Any) -> int:
        """Determine maximum number of routes to select"""
        base_max = 2

        # Adjust based on priority
        if hasattr(context, "priority"):
            if context.priority >= 4:
                base_max = 3  # More agents for high priority
            elif context.priority <= 2:
                base_max = 1  # Fewer agents for low priority

        # Adjust based on complexity
        if hasattr(context, "message") and hasattr(context.message, "content"):
            content = context.message.content
            if len(content.split()) > 30:
                base_max = min(base_max + 1, 3)

        return base_max

    async def _log_selection(self, selected_routes: List[Route], context: Any):
        """Log selection details"""
        log_entry = {
            "timestamp": datetime.now().isoformat(),
            "selected_count": len(selected_routes),
            "selected_agents": [
                {
                    "role": route.agent_role.value,
                    "confidence": route.confidence,
                    "score": await self._calculate_route_score(
                        route, getattr(context, "agent_load", {}), context
                    ),
                }
                for route in selected_routes
            ],
            "context_priority": getattr(context, "priority", 1),
            "context_urgency": getattr(context, "urgency", "normal"),
        }

        self.selection_history.append(log_entry)

        # Keep history size limited
        if len(self.selection_history) > 1000:
            self.selection_history = self.selection_history[-1000:]

    def get_strategy_stats(self) -> Dict[str, Any]:
        """Get strategy statistics"""
        if not self.selection_history:
            return {"total_selections": 0}

        total_selections = len(self.selection_history)

        # Calculate average agents per selection
        avg_agents = (
            sum(entry["selected_count"] for entry in self.selection_history)
            / total_selections
        )

        # Get most frequently selected agents
        agent_counts = {}
        for entry in self.selection_history:
            for agent_info in entry["selected_agents"]:
                agent_role = agent_info["role"]
                agent_counts[agent_role] = agent_counts.get(agent_role, 0) + 1

        return {
            "total_selections": total_selections,
            "average_agents_per_selection": avg_agents,
            "agent_selection_frequency": agent_counts,
            "recent_selections": self.selection_history[-10:][::-1],
        }
