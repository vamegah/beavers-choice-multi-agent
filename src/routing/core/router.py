# src/routing/core/__init__.py
"""
Core routing components
"""

# src/routing/core/router.py
import asyncio
import json
from dataclasses import dataclass
from datetime import datetime
from enum import Enum
from typing import Any, Dict, List, Optional, Tuple

from src.config.logging import get_logger
from src.config.settings import settings
from src.core.domain.message import Message
from src.core.schemas import AgentState
from src.routing.analyzers.content_analyzer import ContentAnalyzer
from src.routing.analyzers.intent_classifier import IntentClassifier
from src.routing.analyzers.sentiment_analyzer import SentimentAnalyzer
from src.routing.core.route import Route
from src.routing.handlers.emergency_handler import EmergencyHandler
from src.routing.handlers.fallback_handler import FallbackHandler
from src.routing.handlers.priority_handler import PriorityHandler
from src.routing.strategies.priority_based import PriorityBasedStrategy
from src.utils.llm.prompt_templates import AgentRole

logger = get_logger(__name__)


class RoutingDecision(str, Enum):
    """Possible routing decisions"""

    SINGLE_AGENT = "single_agent"
    MULTI_AGENT = "multi_agent"
    WORKFLOW = "workflow"
    FALLBACK = "fallback"
    EMERGENCY = "emergency"


@dataclass
class RoutingContext:
    """Context for routing decisions"""

    message: Message
    user_id: Optional[str] = None
    session_id: Optional[str] = None
    priority: int = 1
    urgency: str = "normal"
    previous_routes: List[str] = None
    agent_availability: Dict[str, bool] = None

    def __post_init__(self):
        if self.previous_routes is None:
            self.previous_routes = []
        if self.agent_availability is None:
            self.agent_availability = {}


@dataclass
class Router:
    """Main router coordinating all routing decisions"""

    def __init__(
        self,
        intent_classifier=None,
        content_analyzer=None,
        sentiment_analyzer=None,
        priority_handler=None,
        emergency_handler=None,
        fallback_handler=None,
        strategy=None,
    ):
        self.intent_classifier = intent_classifier or IntentClassifier()
        self.content_analyzer = content_analyzer or ContentAnalyzer()
        self.sentiment_analyzer = sentiment_analyzer or SentimentAnalyzer()
        self.priority_handler = priority_handler or PriorityHandler()
        self.emergency_handler = emergency_handler or EmergencyHandler()
        self.fallback_handler = fallback_handler or FallbackHandler()
        self.strategy = strategy or PriorityBasedStrategy()

        # Agent registry
        self.agents: Dict[AgentRole, Dict[str, Any]] = {}
        self.agent_load: Dict[AgentRole, int] = {}
        self.agent_capabilities: Dict[AgentRole, List[str]] = {}

        # Routing history for learning
        self.routing_history: List[Dict[str, Any]] = []
        self.max_history_size = 1000

        logger.info("Router initialized")

    def register_agent(
        self,
        agent_role: AgentRole,
        capabilities: List[str],
        load: int = 0,
        metadata: Dict[str, Any] = None,
    ):
        """Register an agent with the router"""
        self.agents[agent_role] = {
            "capabilities": capabilities,
            "load": load,
            "metadata": metadata or {},
            "last_seen": datetime.now().isoformat(),
        }
        self.agent_capabilities[agent_role] = capabilities
        self.agent_load[agent_role] = load

        logger.info(
            f"Registered agent: {agent_role.value} with capabilities: {capabilities}"
        )

    def register_agent_capabilities(
        self, agent_role: AgentRole, capabilities: List[str]
    ):
        """Convenience method for registering agent capabilities (for testing)"""
        self.register_agent(agent_role, capabilities)

    def update_agent_load(self, agent_role: AgentRole, load: int):
        """Update agent load information"""
        if agent_role in self.agents:
            self.agents[agent_role]["load"] = load
            self.agent_load[agent_role] = load

    def _select_agents(
        self, agent_scores: Dict[AgentRole, Dict[str, Any]], threshold: float = 0.7
    ) -> List[AgentRole]:
        """Select agents based on scores - helper for testing"""
        selected = []
        for role, scores in agent_scores.items():
            if scores.get("total", 0) / 3.0 >= threshold:  # Normalize to 0-1 scale
                selected.append(role)
        return selected

    async def route(
        self, context: RoutingContext
    ) -> Tuple[RoutingDecision, List[Route]]:
        """
        Main routing method that coordinates all routing decisions
        """
        logger.info(f"Routing request from {context.user_id or 'unknown'}")

        try:
            # 1. Check for emergency situations
            if await self.emergency_handler.is_emergency(context.message.content):
                logger.warning(f"Emergency detected in message: {context.message.id}")
                return await self._handle_emergency(context)

            # 2. Analyze message
            intent_result = await self.intent_classifier.classify(
                context.message.content
            )
            content_analysis = await self.content_analyzer.analyze(
                context.message.content
            )
            sentiment_result = await self.sentiment_analyzer.analyze(
                context.message.content
            )

            # 3. Determine priority and urgency - extract string values from analysis results
            intent = (
                intent_result.get("intent", "unknown")
                if isinstance(intent_result, dict)
                else "unknown"
            )
            sentiment = (
                sentiment_result.get("sentiment", "neutral")
                if isinstance(sentiment_result, dict)
                else "neutral"
            )

            priority_info = await self.priority_handler.determine_priority(
                context.message.content, intent, sentiment, context.user_id
            )
            context.priority = priority_info["priority"]
            context.urgency = priority_info["urgency"]

            # 4. Find suitable agents
            candidate_routes = await self._find_candidate_routes(
                intent, content_analysis, context
            )

            if not candidate_routes:
                logger.warning(f"No suitable agents found for intent: {intent}")
                return await self._handle_fallback(context, intent)

            # 5. Apply routing strategy
            selected_routes = await self.strategy.select_routes(
                candidate_routes, self.agent_load, context
            )

            # 6. Determine routing decision type
            if len(selected_routes) == 1:
                decision = RoutingDecision.SINGLE_AGENT
            elif len(selected_routes) > 1:
                # Check if a workflow is needed
                if await self._requires_workflow(selected_routes, context):
                    decision = RoutingDecision.WORKFLOW
                else:
                    decision = RoutingDecision.MULTI_AGENT
            else:
                decision = RoutingDecision.FALLBACK

            # 7. Log routing decision
            await self._log_routing_decision(context, intent, selected_routes, decision)

            return decision, selected_routes

        except Exception as e:
            logger.error(f"Routing failed: {e}", exc_info=True)
            return await self._handle_fallback(context, "error")

    async def _find_candidate_routes(
        self, intent: str, content_analysis: Dict[str, Any], context: RoutingContext
    ) -> List[Route]:
        """Find all agents that could handle the request"""
        candidate_routes = []

        for agent_role, agent_info in self.agents.items():
            # Check if agent has required capabilities
            required_caps = self._determine_required_capabilities(
                intent, content_analysis
            )

            if self._agent_has_capabilities(agent_role, required_caps):
                # Calculate confidence score
                confidence = self._calculate_confidence(
                    agent_role, intent, content_analysis, context
                )

                if confidence >= settings.ROUTING_CONFIDENCE_THRESHOLD:
                    route = Route(
                        agent_role=agent_role,
                        confidence=confidence,
                        reason=f"Matches intent: {intent}",
                        required_capabilities=required_caps,
                        estimated_processing_time=self._estimate_processing_time(
                            agent_role, content_analysis
                        ),
                    )
                    candidate_routes.append(route)

        # Sort by confidence
        candidate_routes.sort(key=lambda x: x.confidence, reverse=True)
        return candidate_routes

    def _determine_required_capabilities(
        self, intent: str, content_analysis: Dict[str, Any]
    ) -> List[str]:
        """Determine required capabilities based on intent and content"""
        capabilities_map = {
            "product_inquiry": ["product_knowledge", "specifications"],
            "pricing": ["pricing_calculation", "discount_application"],
            "order_status": ["order_lookup", "tracking"],
            "inventory_check": ["inventory_access", "stock_levels"],
            "technical_support": ["troubleshooting", "technical_knowledge"],
            "billing": ["invoice_generation", "payment_processing"],
            "shipping": ["logistics", "delivery_tracking"],
            "complaint": ["conflict_resolution", "escalation"],
            "return_request": ["return_processing", "refund_calculation"],
        }

        base_caps = capabilities_map.get(intent, ["general_assistance"])

        # Add capabilities based on content keywords
        if "urgent" in content_analysis.get("keywords", []):
            base_caps.append("urgent_processing")
        if "complex" in content_analysis.get("keywords", []):
            base_caps.append("complex_processing")

        return list(set(base_caps))

    def _agent_has_capabilities(
        self, agent_role: AgentRole, required_caps: List[str]
    ) -> bool:
        """Check if agent has all required capabilities"""
        agent_caps = self.agent_capabilities.get(agent_role, [])
        return all(cap in agent_caps for cap in required_caps)

    def _calculate_confidence(
        self,
        agent_role: AgentRole,
        intent: str,
        content_analysis: Dict[str, Any],
        context: RoutingContext,
    ) -> float:
        """Calculate confidence score for routing to an agent"""
        confidence = 0.5  # Base confidence

        # Intent matching
        intent_scores = {
            AgentRole.SALES: {
                "product_inquiry": 0.9,
                "pricing": 0.8,
                "order_status": 0.7,
            },
            AgentRole.INVENTORY: {"inventory_check": 0.95, "product_inquiry": 0.6},
            AgentRole.CUSTOMER_SUPPORT: {
                "technical_support": 0.9,
                "complaint": 0.85,
                "return_request": 0.8,
            },
            AgentRole.LOGISTICS: {"shipping": 0.95, "order_status": 0.7},
            AgentRole.BILLING: {"billing": 0.95, "pricing": 0.6},
            AgentRole.RAG_PRODUCT: {"product_inquiry": 0.85, "technical_support": 0.7},
            AgentRole.RAG_POLICY: {"return_request": 0.8, "complaint": 0.75},
        }

        agent_intent_scores = intent_scores.get(agent_role, {})
        confidence += agent_intent_scores.get(intent, 0.0)

        # Content relevance
        keywords = content_analysis.get("keywords", [])
        keyword_boost = sum(
            0.05
            for keyword in keywords
            if keyword in self.agent_capabilities.get(agent_role, [])
        )
        confidence += min(keyword_boost, 0.2)

        # Load consideration
        load = self.agent_load.get(agent_role, 0)
        load_penalty = min(load * 0.1, 0.3)
        confidence -= load_penalty

        # Priority boost
        if context.priority >= 4:
            confidence += 0.1

        return max(0.0, min(1.0, confidence))

    def _estimate_processing_time(
        self, agent_role: AgentRole, content_analysis: Dict[str, Any]
    ) -> float:
        """Estimate processing time for an agent"""
        base_times = {
            AgentRole.SALES: 2.0,
            AgentRole.INVENTORY: 1.5,
            AgentRole.CUSTOMER_SUPPORT: 3.0,
            AgentRole.LOGISTICS: 1.0,
            AgentRole.BILLING: 2.5,
            AgentRole.RAG_PRODUCT: 1.0,
            AgentRole.RAG_POLICY: 1.5,
        }

        base_time = base_times.get(agent_role, 2.0)

        # Adjust based on content complexity
        complexity = content_analysis.get("complexity", "medium")
        complexity_multiplier = {
            "low": 0.7,
            "medium": 1.0,
            "high": 1.5,
            "very_high": 2.0,
        }

        return base_time * complexity_multiplier.get(complexity, 1.0)

    async def _requires_workflow(
        self, routes: List[Route], context: RoutingContext
    ) -> bool:
        """Determine if a workflow is needed instead of multi-agent"""
        if len(routes) > 3:
            return True

        # Check if agents need to work in sequence
        required_caps = set()
        for route in routes:
            required_caps.update(route.required_capabilities)

        # If multiple agents have overlapping capabilities, workflow might be better
        overlapping_agents = []
        for i, route1 in enumerate(routes):
            for route2 in routes[i + 1 :]:
                overlap = set(route1.required_capabilities) & set(
                    route2.required_capabilities
                )
                if len(overlap) > 2:
                    overlapping_agents.append((route1.agent_role, route2.agent_role))

        return len(overlapping_agents) > 0 or context.priority >= 4

    async def _handle_emergency(
        self, context: RoutingContext
    ) -> Tuple[RoutingDecision, List[Route]]:
        """Handle emergency routing"""
        emergency_routes = await self.emergency_handler.get_emergency_routes(context)

        # Log emergency
        logger.critical(f"Emergency routing for message: {context.message.id}")

        return RoutingDecision.EMERGENCY, emergency_routes

    async def _handle_fallback(
        self, context: RoutingContext, intent: str
    ) -> Tuple[RoutingDecision, List[Route]]:
        """Handle fallback routing when no suitable agents found"""
        fallback_routes = await self.fallback_handler.get_fallback_routes(
            context.message.content, intent, context
        )

        logger.warning(f"Using fallback routing for intent: {intent}")

        return RoutingDecision.FALLBACK, fallback_routes

    async def _log_routing_decision(
        self,
        context: RoutingContext,
        intent: str,
        routes: List[Route],
        decision: RoutingDecision,
    ):
        """Log routing decision for analysis and improvement"""
        log_entry = {
            "timestamp": datetime.now().isoformat(),
            "message_id": context.message.id,
            "user_id": context.user_id,
            "session_id": context.session_id,
            "content_preview": context.message.content[:100],
            "intent": intent,
            "priority": context.priority,
            "urgency": context.urgency,
            "decision": decision.value,
            "routes": [
                {
                    "agent_role": route.agent_role.value,
                    "confidence": route.confidence,
                    "reason": route.reason,
                }
                for route in routes
            ],
            "processing_time_estimate": sum(
                r.estimated_processing_time for r in routes
            ),
        }

        self.routing_history.append(log_entry)

        # Keep history size limited
        if len(self.routing_history) > self.max_history_size:
            self.routing_history = self.routing_history[-self.max_history_size :]

        logger.info(f"Routing decision: {decision.value} for intent: {intent}")

    def get_routing_stats(self) -> Dict[str, Any]:
        """Get routing statistics"""
        if not self.routing_history:
            return {"total_decisions": 0}

        decisions = [entry["decision"] for entry in self.routing_history]

        return {
            "total_decisions": len(self.routing_history),
            "decision_distribution": {
                decision: decisions.count(decision) for decision in set(decisions)
            },
            "average_confidence": (
                sum(
                    sum(route["confidence"] for route in entry["routes"])
                    / len(entry["routes"])
                    for entry in self.routing_history
                    if entry["routes"]
                )
                / len(self.routing_history)
                if self.routing_history
                else 0
            ),
            "recent_decisions": self.routing_history[-10:][::-1],
        }

    async def route_simple(
        self,
        content: str = None,
        analysis: Dict[str, Any] = None,
        priority: int = 3,
        context: Any = None,
    ) -> List[AgentRole]:
        """
        Simplified routing method for testing - routes based on registered capabilities

        This is a convenience method that doesn't require full RoutingContext.
        For production use, use the route() method with RoutingContext.
        """
        # Simplified routing based on intent classification and keyword matching
        selected_agents = []

        if content:
            content_lower = content.lower()
            intent_result = await self.intent_classifier.classify(content)
            intent = intent_result.get("intent", "general")

            # Match agents by intent or content keywords
            for agent_role, capabilities in self.agent_capabilities.items():
                # Check intent match
                if any(intent in cap or cap in intent for cap in capabilities):
                    selected_agents.append(agent_role)
                    continue

                # Check content keyword match with capabilities
                for cap in capabilities:
                    cap_keywords = cap.replace("_", " ").split()
                    if any(keyword in content_lower for keyword in cap_keywords):
                        selected_agents.append(agent_role)
                        break

        # If no matches, return first registered agent
        if not selected_agents and self.agent_capabilities:
            selected_agents = [list(self.agent_capabilities.keys())[0]]

        return selected_agents

    def balance_load(
        self, candidates: List[Tuple[AgentRole, float]]
    ) -> List[Tuple[AgentRole, float]]:
        """Balance load across agents"""
        total_load = sum(self.agent_load.get(agent, 0) for agent, _ in candidates)
        if total_load == 0:
            return candidates  # No load to balance

        balanced_candidates = []
        for agent, confidence in candidates:
            load = self.agent_load.get(agent, 0)
            load_factor = 1 - (load / total_load)
            adjusted_confidence = confidence * load_factor
            balanced_candidates.append((agent, adjusted_confidence))

        # Sort by adjusted confidence
        balanced_candidates.sort(key=lambda x: x[1], reverse=True)
        return balanced_candidates
