# src/routing/core/router_agent.py
import asyncio
from datetime import datetime
from typing import Any, Dict, List, Optional

from src.agents.base.base_agent import BaseAgent
from src.config.logging import get_logger
from src.core.domain.message import Message
from src.core.schemas import AgentRole
from src.orchestration.manager.orchestrator import Orchestrator
from src.routing.core.router import Router, RoutingContext, RoutingDecision
from src.state_management.store.state_store import StateStore

logger = get_logger(__name__)


class RoutingAgent(BaseAgent):
    """Intelligent routing agent that directs requests to appropriate agents"""

    def __init__(
        self,
        router: Optional[Router] = None,
        orchestrator: Optional[Orchestrator] = None,
        state_store: Optional[StateStore] = None,
    ):
        super().__init__(
            agent_id="router_001",
            role=AgentRole.ROUTING,
            name="Intelligent Router",
            description="Routes incoming requests to appropriate specialized agents",
        )

        self.router = router or Router()
        self.orchestrator = orchestrator or Orchestrator()
        self.state_store = state_store or StateStore()

        # Track active sessions
        self.active_sessions: Dict[str, Dict[str, Any]] = {}

        # Initialize capabilities
        self._initialize_capabilities()

        logger.info("Routing Agent initialized")

    def _initialize_capabilities(self):
        """Initialize agent capabilities"""
        self.capabilities = [
            "intent_classification",
            "content_analysis",
            "priority_determination",
            "agent_selection",
            "workflow_creation",
            "load_balancing",
            "fallback_handling",
            "emergency_routing",
        ]

        # Register tools
        self.add_tool("analyze_intent", self._analyze_intent)
        self.add_tool("determine_priority", self._determine_priority)
        self.add_tool("select_agent", self._select_agent)
        self.add_tool("create_workflow", self._create_workflow)

    async def process(
        self, message: Message, context: Dict[str, Any] = None
    ) -> Message:
        """
        Process incoming message and route to appropriate agent(s)
        """
        logger.info(f"Routing Agent processing message: {message.id}")

        try:
            # Create routing context
            routing_context = RoutingContext(
                message=message,
                user_id=context.get("user_id") if context else None,
                session_id=context.get("session_id") if context else None,
                previous_routes=context.get("previous_routes", []) if context else [],
            )

            # Get routing decision
            decision, routes = await self.router.route(routing_context)

            # Handle based on decision type
            if decision == RoutingDecision.SINGLE_AGENT:
                result = await self._route_to_single_agent(routes[0], message, context)
            elif decision == RoutingDecision.MULTI_AGENT:
                result = await self._route_to_multiple_agents(routes, message, context)
            elif decision == RoutingDecision.WORKFLOW:
                result = await self._create_workflow_for_routes(
                    routes, message, context
                )
            elif decision == RoutingDecision.EMERGENCY:
                result = await self._handle_emergency_routing(routes, message, context)
            else:  # FALLBACK
                result = await self._handle_fallback_routing(routes, message, context)

            # Update session state
            await self._update_session_state(routing_context, decision, routes)

            return result

        except Exception as e:
            logger.error(f"Routing Agent processing failed: {e}", exc_info=True)
            return await self._create_error_response(message, str(e))

    async def _route_to_single_agent(
        self,
        route: Any,  # Using Any to avoid circular import
        message: Message,
        context: Dict[str, Any],
    ) -> Message:
        """Route to a single agent"""
        logger.info(f"Routing to single agent: {route.agent_role.value}")

        # Get the actual agent instance (in real implementation, this would look up from registry)
        agent = await self._get_agent_instance(route.agent_role)

        if agent:
            # Add routing metadata to context
            enhanced_context = context or {}
            enhanced_context.update(
                {
                    "routing_confidence": route.confidence,
                    "routing_reason": route.reason,
                    "estimated_processing_time": route.estimated_processing_time,
                }
            )

            # Process with selected agent
            return await agent.process(message, enhanced_context)
        else:
            logger.error(f"Agent not found: {route.agent_role.value}")
            return await self._create_fallback_response(message)

    async def _route_to_multiple_agents(
        self, routes: List[Any], message: Message, context: Dict[str, Any]
    ) -> Message:
        """Route to multiple agents in parallel"""
        logger.info(f"Routing to {len(routes)} agents in parallel")

        # Create tasks for each agent
        tasks = []
        for route in routes:
            agent = await self._get_agent_instance(route.agent_role)
            if agent:
                enhanced_context = context or {}
                enhanced_context.update(
                    {
                        "routing_confidence": route.confidence,
                        "routing_reason": route.reason,
                        "is_parallel_processing": True,
                        "parallel_group_id": message.id,
                    }
                )

                task = agent.process(message, enhanced_context)
                tasks.append(task)

        # Execute in parallel
        if tasks:
            results = await asyncio.gather(*tasks, return_exceptions=True)

            # Combine results
            combined_result = await self._combine_parallel_results(results, message)
            return combined_result
        else:
            return await self._create_fallback_response(message)

    async def _create_workflow_for_routes(
        self, routes: List[Any], message: Message, context: Dict[str, Any]
    ) -> Message:
        """Create and execute a workflow for the routes"""
        logger.info(f"Creating workflow for {len(routes)} agents")

        # Create workflow definition
        workflow_name = f"Routing_Workflow_{message.id[:8]}"
        workflow_steps = []

        for route in routes:
            workflow_steps.append(
                {
                    "agent_role": route.agent_role.value,
                    "description": f"Process: {route.reason}",
                    "estimated_time": route.estimated_processing_time,
                    "dependencies": [],  # Could be determined based on capabilities
                }
            )

        # Create workflow via orchestrator
        workflow_result = await self.orchestrator.create_and_execute_workflow(
            name=workflow_name,
            steps=workflow_steps,
            input_data={
                "message": message.dict(),
                "context": context or {},
                "routing_info": [
                    {
                        "agent_role": route.agent_role.value,
                        "confidence": route.confidence,
                        "reason": route.reason,
                    }
                    for route in routes
                ],
            },
        )

        # Create response from workflow result
        response_content = workflow_result.get("final_result", "Workflow completed")

        return Message(
            role=self.name,
            content=response_content,
            metadata={
                "workflow_id": workflow_result.get("workflow_id"),
                "workflow_result": workflow_result,
                "routing_type": "workflow",
            },
        )

    async def _handle_emergency_routing(
        self, routes: List[Any], message: Message, context: Dict[str, Any]
    ) -> Message:
        """Handle emergency routing"""
        logger.warning(f"Emergency routing for message: {message.id}")

        # Emergency handling - prioritize speed and reliability
        # Route to first available emergency-capable agent

        for route in routes:
            agent = await self._get_agent_instance(route.agent_role)
            if agent and "emergency_processing" in agent.capabilities:
                enhanced_context = context or {}
                enhanced_context.update(
                    {
                        "is_emergency": True,
                        "priority": "critical",
                        "require_immediate_response": True,
                    }
                )

                return await agent.process(message, enhanced_context)

        # Fallback to any agent
        if routes:
            return await self._route_to_single_agent(routes[0], message, context)
        else:
            return await self._create_fallback_response(message)

    async def _handle_fallback_routing(
        self, routes: List[Any], message: Message, context: Dict[str, Any]
    ) -> Message:
        """Handle fallback routing"""
        logger.info(f"Using fallback routing for message: {message.id}")

        # Try fallback routes first
        for route in routes:
            agent = await self._get_agent_instance(route.agent_role)
            if agent and "general_assistance" in agent.capabilities:
                enhanced_context = context or {}
                enhanced_context.update(
                    {
                        "is_fallback": True,
                        "fallback_reason": "No specialized agent available",
                    }
                )

                return await agent.process(message, enhanced_context)

        # Ultimate fallback - use routing agent itself
        return await self._create_fallback_response(message)

    async def _get_agent_instance(self, agent_role: AgentRole):
        """
        Get agent instance from registry
        In real implementation, this would use a service locator or dependency injection
        """
        # This is a placeholder - actual implementation would look up from agent registry
        from src.config.agent_registry import AgentRegistry

        return AgentRegistry.get_agent_by_id(agent_role)

    async def _combine_parallel_results(
        self, results: List[Any], original_message: Message
    ) -> Message:
        """Combine results from parallel processing"""
        successful_results = []
        errors = []

        for result in results:
            if isinstance(result, Exception):
                errors.append(str(result))
            elif hasattr(result, "content"):
                successful_results.append(result)

        if successful_results:
            # Use the first successful result or combine them
            if len(successful_results) == 1:
                return successful_results[0]
            else:
                # Combine content from multiple agents
                combined_content = "\n\n".join(
                    [
                        f"From {result.role}:\n{result.content}"
                        for result in successful_results
                    ]
                )

                return Message(
                    role=self.name,
                    content=f"Combined results from {len(successful_results)} agents:\n\n{combined_content}",
                    metadata={
                        "parallel_processing": True,
                        "agents_processed": len(successful_results),
                        "errors_encountered": len(errors),
                    },
                )
        else:
            return await self._create_error_response(
                original_message, f"All parallel processing failed: {', '.join(errors)}"
            )

    async def _update_session_state(
        self, context: RoutingContext, decision: RoutingDecision, routes: List[Any]
    ):
        """Update session state with routing information"""
        if context.session_id:
            session_data = {
                "last_routing_time": datetime.now().isoformat(),
                "routing_decision": decision.value,
                "routes_selected": [
                    {
                        "agent_role": route.agent_role.value,
                        "confidence": route.confidence,
                    }
                    for route in routes
                ],
                "message_id": context.message.id,
                "user_id": context.user_id,
            }

            await self.state_store.save_session_state(context.session_id, session_data)

    async def _create_error_response(
        self, original_message: Message, error: str
    ) -> Message:
        """Create error response"""
        return Message(
            role=self.name,
            content=f"I encountered an error while processing your request: {error}\n\nPlease try again or contact support.",
            metadata={
                "error": True,
                "error_message": error,
                "original_message_id": original_message.id,
            },
        )

    async def _create_fallback_response(self, original_message: Message) -> Message:
        """Create fallback response"""
        return Message(
            role=self.name,
            content="I'm currently unable to connect you with a specialized agent. "
            "Please try again in a moment or contact our support team directly.",
            metadata={"fallback": True, "original_message_id": original_message.id},
        )

    # Tool implementations
    async def _analyze_intent(self, content: str) -> Dict[str, Any]:
        """Tool: Analyze intent of content"""
        from src.routing.analyzers.intent_classifier import IntentClassifier

        classifier = IntentClassifier()
        return await classifier.classify(content)

    async def _determine_priority(
        self, content: str, intent: str, user_id: Optional[str] = None
    ) -> Dict[str, Any]:
        """Tool: Determine priority of request"""
        from src.routing.handlers.priority_handler import PriorityHandler

        handler = PriorityHandler()
        return await handler.determine_priority(content, intent, "neutral", user_id)

    async def _select_agent(
        self, intent: str, capabilities_needed: List[str], priority: int = 1
    ) -> Dict[str, Any]:
        """Tool: Select appropriate agent"""
        # This would use the router's internal logic
        return {
            "agent_role": "SALES",  # Example
            "confidence": 0.8,
            "reason": f"Matches intent: {intent}",
        }

    async def _create_workflow(
        self, agent_roles: List[str], steps: List[Dict[str, Any]]
    ) -> Dict[str, Any]:
        """Tool: Create a workflow"""
        return {"workflow_id": "temp_workflow", "status": "created", "steps": steps}

    def get_routing_stats(self) -> Dict[str, Any]:
        """Get routing statistics"""
        return {
            "agent": self.get_status(),
            "router_stats": self.router.get_routing_stats(),
            "active_sessions": len(self.active_sessions),
        }
