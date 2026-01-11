# src/agents/management/routing_agent.py
import json
from datetime import datetime
from typing import Any, Dict, List, Optional, Tuple

from src.agents.base.specialized_agent import SpecializedAgent
from src.config.logging import get_logger
from src.core.schemas import Message, Task
from src.routing.analyzers.content_analyzer import ContentAnalyzer
from src.routing.analyzers.intent_classifier import IntentClassifier
from src.routing.core.router import Router
from src.routing.handlers.priority_handler import PriorityHandler
from src.utils.llm.prompt_templates import AgentRole

logger = get_logger(__name__)


class RoutingAgent(SpecializedAgent):
    """Intelligent router that directs requests to appropriate specialized agents"""

    def __init__(self):
        super().__init__(
            role=AgentRole.ROUTING,
            name="Intelligent Router",
            description="Routes incoming requests to appropriate specialized agents based on content, intent, and priority",
            capabilities=[
                "request_analysis",
                "agent_routing",
                "priority_assessment",
                "workflow_initiation",
            ],
        )

        # Routing components
        self.router = Router()
        self.intent_classifier = IntentClassifier()
        self.content_analyzer = ContentAnalyzer()
        self.priority_handler = PriorityHandler()

        # Registered agents
        self.registered_agents: Dict[AgentRole, SpecializedAgent] = {}
        self.agent_capabilities: Dict[AgentRole, List[str]] = {}

        # Routing history for learning
        self.routing_history: List[Dict[str, Any]] = []
        self.max_history_size = 1000

        # Load routing rules
        self._load_routing_rules()

    def process(self):
        """Process pending operations and maintenance tasks"""
        # This is a synchronous helper method for background processing
        # It can be called periodically to perform maintenance

        # Clean up old response time data
        for agent_id in list(self.response_times.keys()):
            if agent_id not in self.agents:
                del self.response_times[agent_id]

        # Clean up orphaned capability indexes
        for capability, agent_ids in list(self.capability_index.items()):
            self.capability_index[capability] = {
                aid for aid in agent_ids if aid in self.agents
            }

        # Log registry statistics
        logger.debug(
            f"Registry status: {len(self.agents)} agents registered, "
            f"{len(self.capability_index)} capabilities indexed"
        )

    def _load_routing_rules(self):
        """Load routing rules from configuration"""
        self.routing_rules = {
            "sales": {
                "keywords": ["buy", "purchase", "quote", "price", "order", "product"],
                "agents": [AgentRole.SALES, AgentRole.PRICING],
                "priority": 2,
            },
            "support": {
                "keywords": [
                    "help",
                    "issue",
                    "problem",
                    "broken",
                    "support",
                    "complaint",
                ],
                "agents": [AgentRole.CUSTOMER_SUPPORT, AgentRole.TECHNICAL_SUPPORT],
                "priority": 1,
            },
            "inventory": {
                "keywords": [
                    "stock",
                    "inventory",
                    "available",
                    "out of stock",
                    "quantity",
                ],
                "agents": [AgentRole.INVENTORY],
                "priority": 3,
            },
            "logistics": {
                "keywords": ["delivery", "ship", "track", "deliver", "shipping"],
                "agents": [AgentRole.LOGISTICS],
                "priority": 3,
            },
            "billing": {
                "keywords": ["invoice", "bill", "payment", "charge", "billing"],
                "agents": [AgentRole.BILLING, AgentRole.FINANCE],
                "priority": 2,
            },
        }

    def register_agent(self, agent: SpecializedAgent):
        """Register an agent with the router"""
        self.registered_agents[agent.role] = agent
        self.agent_capabilities[agent.role] = agent.capabilities

        # Update router with agent capabilities
        self.router.register_agent(
            agent_role=agent.role,
            capabilities=agent.capabilities,
            load=0,  # Initial load
        )

        logger.info(f"Registered agent: {agent.name} ({agent.role.value})")

    async def process(
        self, message: Message, context: Dict[str, Any] = None
    ) -> Message:
        """Process incoming message and route to appropriate agent(s)"""
        try:
            self._update_state("processing")

            # Analyze request
            analysis = await self._analyze_request(message.content, context)

            # Determine target agents
            target_agents = await self._determine_target_agents(analysis)

            # Handle routing
            if len(target_agents) == 0:
                response = await self._handle_no_agent_found(message, analysis)
            elif len(target_agents) == 1:
                response = await self._route_to_single_agent(
                    target_agents[0], message, context
                )
            else:
                response = await self._orchestrate_multiple_agents(
                    target_agents, message, context, analysis
                )

            # Log routing decision
            self._log_routing_decision(message, analysis, target_agents, response)

            self._update_state("idle")
            return response

        except Exception as e:
            logger.error(f"Routing failed: {e}")
            self._update_state("error")
            return Message(
                content="I apologize, but I'm having trouble routing your request. Please try again or contact support.",
                message_type="agent_response",
                sender_role=self.role,
                metadata={"error": str(e), "routing_failed": True},
            )

    async def _analyze_request(
        self, content: str, context: Dict[str, Any]
    ) -> Dict[str, Any]:
        """Comprehensive request analysis"""
        analysis = {}

        # Intent classification
        intent_result = await self.intent_classifier.classify(content)
        analysis["intent"] = intent_result

        # Content analysis
        content_analysis = await self.content_analyzer.analyze(content)
        analysis["content_type"] = content_analysis

        # Priority assessment - needs intent/sentiment strings, not full results
        priority_context = {
            "intent": (
                intent_result.get("intent", "unknown")
                if isinstance(intent_result, dict)
                else "unknown"
            ),
            "sentiment": (
                content_analysis.get("sentiment", "neutral")
                if isinstance(content_analysis, dict)
                else "neutral"
            ),
        }
        analysis["priority"] = await self.priority_handler.assess_priority(
            content, priority_context
        )

        # Extract entities
        analysis["entities"] = await self._extract_entities(content)

        # Check urgency
        analysis["urgent"] = self._check_urgency(content, context)

        return analysis

    async def _extract_entities(self, content: str) -> List[str]:
        """Extract entities from the content (placeholder implementation)"""
        # TODO: In production, use an NLP model or service for entity extraction

        return False

    def _check_urgency(self, content: str, context: Dict[str, Any]) -> bool:
        """Check if the request is urgent (placeholder implementation)"""
        # TODO: In production, implement actual urgency detection logic
        return False

    async def _determine_target_agents(
        self, analysis: Dict[str, Any]
    ) -> List[Tuple[AgentRole, float]]:
        """Determine which agents should handle the request"""
        candidates = []

        # Rule-based routing first
        rule_based = self._rule_based_routing(analysis)
        if rule_based:
            candidates.extend(rule_based)

        # ML-based routing if available
        ml_based = await self._ml_based_routing(analysis)
        if ml_based:
            candidates.extend(ml_based)

        # Load balancing
        balanced_candidates = self.router.balance_load(candidates)

        # Filter by capability matching
        final_candidates = []
        for agent_role, score in balanced_candidates:
            if self._agent_can_handle(agent_role, analysis):
                final_candidates.append((agent_role, score))

        # Sort by confidence score
        final_candidates.sort(key=lambda x: x[1], reverse=True)

        return final_candidates[:3]  # Return top 3 candidates

    def _rule_based_routing(
        self, analysis: Dict[str, Any]
    ) -> List[Tuple[AgentRole, float]]:
        """Rule-based routing using predefined rules"""
        candidates = []
        # Extract content type from analysis dict - content_type is a dict with 'type' key
        content_type = analysis.get("content_type", {})
        if isinstance(content_type, dict):
            content_lower = content_type.get("type", "").lower()
        elif isinstance(content_type, str):
            content_lower = content_type.lower()
        else:
            content_lower = ""

        for rule_name, rule in self.routing_rules.items():
            # Check keywords
            if any(keyword in content_lower for keyword in rule["keywords"]):
                for agent_role in rule["agents"]:
                    if agent_role in self.registered_agents:
                        # Score based on rule priority and keyword matches
                        score = rule["priority"] / 5.0  # Normalize to 0-1
                        candidates.append((agent_role, score))

        return candidates

    async def _ml_based_routing(
        self, analysis: Dict[str, Any]
    ) -> List[Tuple[AgentRole, float]]:
        """ML-based routing using historical data"""
        if not self.routing_history:
            return []

        # Simplified ML routing - in production, use proper ML model
        # This is a placeholder for actual ML implementation
        candidates = []

        # Find similar historical requests
        similar_history = self._find_similar_requests(analysis)

        for historical in similar_history[:5]:  # Top 5 similar
            if historical.get("successful") and historical.get("agent_role"):
                agent_role = historical["agent_role"]
                if agent_role in self.registered_agents:
                    # Score based on historical success rate
                    score = historical.get("success_rate", 0.5)
                    candidates.append((agent_role, score))

        return candidates

    def _find_similar_requests(self, analysis: Dict[str, Any]) -> List[Dict[str, Any]]:
        """Find similar requests in routing history (placeholder implementation)"""
        # TODO: Implement actual similarity logic
        return []

    def _agent_can_handle(
        self, agent_role: AgentRole, analysis: Dict[str, Any]
    ) -> bool:
        """Check if agent has required capabilities"""
        if agent_role not in self.agent_capabilities:
            return False

        agent_caps = self.agent_capabilities[agent_role]
        required_caps = analysis.get("required_capabilities", [])

        if not required_caps:
            return True

        return all(cap in agent_caps for cap in required_caps)

    async def _route_to_single_agent(
        self,
        agent_info: Tuple[AgentRole, float],
        message: Message,
        context: Dict[str, Any],
    ) -> Message:
        """Route to a single agent"""
        agent_role, confidence = agent_info
        agent = self.registered_agents.get(agent_role)

        if not agent:
            return await self._handle_no_agent_found(
                message, {"error": "Agent not available"}
            )

        # Update context with routing information
        enhanced_context = {
            **(context or {}),
            "routing_info": {
                "routed_by": self.agent_id,
                "confidence": confidence,
                "timestamp": datetime.now().isoformat(),
            },
        }

        # Process message with the selected agent
        response = await agent.process(message, enhanced_context)

        return response

    async def _orchestrate_multiple_agents(
        self,
        agent_infos: List[Tuple[AgentRole, float]],
        message: Message,
        context: Dict[str, Any],
        analysis: Dict[str, Any],
    ) -> Message:
        """Orchestrate multiple agents for complex requests"""
        from src.orchestration.manager.orchestrator import Orchestrator

        orchestrator = Orchestrator()

        # Create workflow
        agent_roles = [role for role, _ in agent_infos]
        workflow = await orchestrator._create_workflow_execution(
            name=f"Multi-agent processing: {message.content[:50]}...",
            agent_roles=agent_roles,
            input_data={
                "message": message.model_dump(),
                "context": context or {},
                "analysis": analysis,
            },
            priority=analysis.get("priority", 3),
        )

        # Execute workflow
        result = await orchestrator.execute_workflow(workflow.workflow_id)

        # Synthesize results
        synthesis = await self._synthesize_agent_results(result)

        return Message(
            content=synthesis,
            message_type="agent_response",
            sender_role=self.role,
            metadata={
                "workflow_id": workflow.workflow_id,
                "agents_involved": [
                    role.value for role in agent_roles
                ],  # Convert enum to value
                "workflow_result": result,
            },
        )

    async def _synthesize_agent_results(self, workflow_result: Dict[str, Any]) -> str:
        """Synthesize results from multiple agents"""
        agent_results = workflow_result.get("agent_results", [])

        if not agent_results:
            return "I've coordinated with the relevant teams, but no specific information was returned."

        # Use LLM to synthesize results
        results_text = "\n\n".join(
            [
                f"Agent {result.get('agent_name', 'Unknown')}: {result.get('response', 'No response')}"
                for result in agent_results
            ]
        )

        prompt = f"""Synthesize these responses from different specialized agents into a coherent, helpful response:

Agent Responses:
{results_text}

Provide a single, comprehensive response that addresses all aspects of the original query:"""

        return await self.llm_client.generate(prompt)

    async def _handle_no_agent_found(
        self, message: Message, analysis: Dict[str, Any]
    ) -> Message:
        """Handle case where no suitable agent is found"""
        prompt = f"""No specialized agent was found to handle this request.

Request: {message.content}
Analysis: {json.dumps(analysis, indent=2)}

Provide a helpful response acknowledging the limitation and suggesting alternatives:"""

        response = await self.llm_client.generate(prompt)

        return Message(
            content=response,
            message_type="agent_response",
            sender_role=self.role,
            metadata={"no_agent_found": True, "analysis": analysis},
        )

    def _log_routing_decision(
        self,
        message: Message,
        analysis: Dict[str, Any],
        target_agents: List[Tuple[AgentRole, float]],
        response: Message,
    ):
        """Log routing decision for learning"""
        log_entry = {
            "timestamp": datetime.now().isoformat(),
            "request": message.content,
            "analysis": analysis,
            "target_agents": [
                {"role": role.value, "confidence": score}
                for role, score in target_agents
            ],
            "response_preview": response.content[:200],
            "successful": not response.metadata.get("error"),
        }

        self.routing_history.append(log_entry)

        # Trim history if too long
        if len(self.routing_history) > self.max_history_size:
            self.routing_history = self.routing_history[-self.max_history_size :]

    def get_routing_stats(self) -> Dict[str, Any]:
        """Get routing statistics"""
        if not self.routing_history:
            return {"total_routes": 0}

        total = len(self.routing_history)
        successful = sum(
            1 for entry in self.routing_history if entry.get("successful", False)
        )

        # Count routes by agent
        agent_counts = {}
        for entry in self.routing_history:
            for agent_info in entry.get("target_agents", []):
                agent_role = agent_info.get("role")
                agent_counts[agent_role] = agent_counts.get(agent_role, 0) + 1

        return {
            "total_routes": total,
            "success_rate": successful / total if total > 0 else 0,
            "agent_distribution": agent_counts,
            "recent_requests": [
                {
                    "request": entry["request"][:100],
                    "agents": entry["target_agents"],
                    "successful": entry["successful"],
                }
                for entry in self.routing_history[-10:]  # Last 10 requests
            ],
        }
