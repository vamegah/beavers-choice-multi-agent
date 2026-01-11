# tests/unit/test_routing/test_router.py
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from src.core.domain.agent import AgentRole
from src.core.schemas import Message
from src.routing.analyzers.intent_classifier import IntentClassifier
from src.routing.core.router import Router


class TestRouter:
    """Test router functionality"""

    @pytest.fixture
    def router(self, mock_llm_client):
        """Create router with mocked LLM components"""
        # Patch LLMClientFactory to prevent OpenAI initialization
        with patch(
            "src.utils.llm.client.LLMClientFactory.create_client"
        ) as mock_factory:
            mock_factory.return_value = mock_llm_client

            # Create router - IntentClassifier and SentimentAnalyzer will use mocked LLM
            router = Router()

            # Override other components with mocks
            router.priority_handler = AsyncMock()
            router.priority_handler.determine_priority = AsyncMock(
                return_value={"priority": 3, "urgency": "medium"}
            )

            # Configure default LLM responses for common operations
            mock_llm_client.generate_response_data = {
                "intent": "quote_request",
                "confidence": 0.92,
                "urgency": "medium",
                "required_agents": ["sales", "pricing"],
                "reasoning": "Customer is requesting a price quote",
            }

            return router

    def test_register_agent(self, router):
        """Test agent registration"""
        capabilities = ["quote_generation", "customer_service"]
        router.register_agent_capabilities(AgentRole.SALES, capabilities)

        assert AgentRole.SALES in router.agent_capabilities
        assert router.agent_capabilities[AgentRole.SALES] == capabilities

    @pytest.mark.asyncio
    async def test_route_single_agent(self, router):
        """Test routing to single agent"""
        # Register agents
        router.register_agent_capabilities(
            AgentRole.SALES, ["quote_generation", "product_info"]
        )
        router.register_agent_capabilities(
            AgentRole.INVENTORY, ["stock_check", "availability"]
        )

        # Configure LLM mock to return quote request intent
        router.intent_classifier.llm_client.generate_response_data = {
            "intent": "quote_request",
            "confidence": 0.92,
            "urgency": "medium",
            "required_agents": ["sales"],
            "reasoning": "Customer is requesting a price quote",
        }

        agents = await router.route_simple(
            content="I need a quote for paper",
            analysis={},
            priority=3,
            context={"customer_tier": "gold"},
        )

        assert len(agents) == 1
        assert agents[0] == AgentRole.SALES

    @pytest.mark.asyncio
    async def test_route_multiple_agents(self, router):
        """Test routing to multiple agents"""
        # Register agents with overlapping capabilities
        router.register_agent_capabilities(
            AgentRole.SALES, ["quote_generation", "order_processing"]
        )
        router.register_agent_capabilities(
            AgentRole.PRICING, ["price_calculation", "discount_application"]
        )
        router.register_agent_capabilities(
            AgentRole.INVENTORY, ["stock_verification", "lead_time"]
        )

        # Configure LLM mock to return complex order intent
        router.intent_classifier.llm_client.generate_response_data = {
            "intent": "complex_order",
            "confidence": 0.88,
            "urgency": "high",
            "required_agents": ["sales", "pricing", "inventory"],
            "reasoning": "Customer requesting complex order with multiple requirements",
        }

        agents = await router.route_simple(
            content="I want to order 5000 sheets with rush delivery and volume discount",
            analysis={"complexity": "high"},
            priority=2,
            context={},
        )

        assert len(agents) >= 2
        assert AgentRole.SALES in agents
        assert AgentRole.PRICING in agents

    @pytest.mark.asyncio
    async def test_route_emergency(self, router):
        """Test routing for emergency situations"""
        router.register_agent_capabilities(AgentRole.SALES, ["quote_generation"])

        # High priority emergency
        agents = await router.route_simple(
            content="URGENT: Order needs to be cancelled immediately!",
            analysis={"urgency": "critical"},
            priority=1,  # Highest priority
            context={},
        )

        assert len(agents) == 1
        # In real implementation, this might route to emergency handler

    def test_agent_selection_logic(self, router):
        """Test agent selection scoring logic"""
        # Setup test data
        agent_scores = {
            AgentRole.SALES: {
                "capability_match": 0.9,
                "availability": 0.8,
                "load": 0.7,
                "total": 2.4,
            },
            AgentRole.PRICING: {
                "capability_match": 0.7,
                "availability": 0.9,
                "load": 0.6,
                "total": 2.2,
            },
            AgentRole.INVENTORY: {
                "capability_match": 0.5,
                "availability": 0.7,
                "load": 0.8,
                "total": 2.0,
            },
        }

        selected = router._select_agents(agent_scores, threshold=0.7)

        assert AgentRole.SALES in selected
        assert AgentRole.PRICING in selected
        assert AgentRole.INVENTORY not in selected  # Below threshold
