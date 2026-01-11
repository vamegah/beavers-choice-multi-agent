import pytest
from datetime import datetime
from unittest.mock import AsyncMock, MagicMock, patch
from src.core.schemas import Message
from src.utils.llm.prompt_templates import AgentRole

# src/agents/sales/test_negotiation_agent.py

from src.agents.sales.negotiation_agent import (
    NegotiationAgent,
    NegotiationPhase,
    NegotiationStyle,
)


@pytest.fixture
def negotiation_agent():
    """Create negotiation agent instance"""
    agent = NegotiationAgent()
    return agent


@pytest.fixture
def sample_negotiation_message():
    """Create sample negotiation message"""
    return Message(
        content="I need a quote for 500 reams of A4 paper, but your price is too high. Can we negotiate?",
        message_type="user_input",
        sender_role=AgentRole.GENERAL,
        metadata={"customer_id": "cust_123", "urgency": "high"},
    )


@pytest.fixture
def mock_sales_repo():
    """Mock sales repository"""
    repo = AsyncMock()
    repo.get_customer_history = AsyncMock(
        return_value={
            "total_orders": 15,
            "total_value": 45000.0,
            "avg_order_value": 3000.0,
            "last_order_date": "2024-01-01",
        }
    )
    return repo


@pytest.fixture
def mock_customer_repo():
    """Mock customer repository"""
    repo = AsyncMock()
    repo.get_by_id = AsyncMock(
        return_value={
            "customer_id": "cust_123",
            "name": "Acme Corp",
            "tier": "gold",
            "relationship_length": 24,
        }
    )
    return repo


class TestNegotiationAgent:
    """Test suite for NegotiationAgent"""

    @pytest.mark.asyncio
    async def test_agent_initialization(self, negotiation_agent):
        """Test agent initializes with correct properties"""
        assert negotiation_agent.role == AgentRole.NEGOTIATION
        assert negotiation_agent.name == "Negotiation Specialist"
        assert "negotiation_strategy" in negotiation_agent.capabilities
        assert "deal_structuring" in negotiation_agent.capabilities
        assert len(negotiation_agent.tools) > 0

    @pytest.mark.asyncio
    async def test_process_preparation_phase(
        self, negotiation_agent, sample_negotiation_message
    ):
        """Test negotiation preparation phase processing"""
        context = {"customer_id": "cust_123"}

        with patch.object(
            negotiation_agent,
            "_handle_preparation",
            return_value=Message(
                sender_role=AgentRole.NEGOTIATION,
                message_type="agent_response",
                content="I've prepared a negotiation strategy for you.",
                metadata={"phase": NegotiationPhase.PREPARATION.value},
            ),
        ) as mock_prep:
            response = await negotiation_agent.process(
                sample_negotiation_message, context
            )

            assert response.sender_role == AgentRole.NEGOTIATION
            assert "strategy" in response.content.lower()
            mock_prep.assert_called_once()

    @pytest.mark.asyncio
    async def test_determine_negotiation_phase(self, negotiation_agent):
        """Test negotiation phase determination"""
        # Test preparation phase
        prep_phase = await negotiation_agent._determine_negotiation_phase(
            "Let's prepare a negotiation strategy"
        )
        assert prep_phase == NegotiationPhase.PREPARATION

        # Test opening phase
        opening_phase = await negotiation_agent._determine_negotiation_phase(
            "Let's start the negotiation"
        )
        assert opening_phase == NegotiationPhase.OPENING

        # Test bargaining phase
        bargaining_phase = await negotiation_agent._determine_negotiation_phase(
            "I'd like to make a counter offer"
        )
        assert bargaining_phase == NegotiationPhase.BARGAINING

        # Test closing phase
        closing_phase = await negotiation_agent._determine_negotiation_phase(
            "Let's close this deal"
        )
        assert closing_phase == NegotiationPhase.CLOSING

    @pytest.mark.asyncio
    async def test_extract_negotiation_parameters(self, negotiation_agent):
        """Test extraction of negotiation parameters from content"""
        content = "I need 500 reams of paper but the price is too high and delivery timeline is tight"
        context = {"customer_info": {"tier": "gold"}}

        params = await negotiation_agent._extract_negotiation_parameters(
            content, context
        )

        assert params["quantity"] == 500
        assert "price" in params["key_issues"]
        assert "delivery" in params["key_issues"]
        assert params.get("customer_info", {}).get("tier") == "gold"

    @pytest.mark.asyncio
    async def test_calculate_batna(self, negotiation_agent):
        """Test BATNA calculation"""
        negotiation_params = {
            "product_category": "office_paper",
            "quantity": 100,
            "customer_type": "corporate",
        }

        batna = await negotiation_agent._calculate_batna(negotiation_params)

        assert "alternatives_considered" in batna
        assert "best_alternative" in batna
        assert "our_batna" in batna
        assert "reservation_price" in batna
        assert len(batna["alternatives_considered"]) > 0
        assert isinstance(batna["our_batna"], (int, float))

    @pytest.mark.asyncio
    async def test_prepare_negotiation_strategy(self, negotiation_agent):
        """Test comprehensive negotiation strategy preparation"""
        negotiation_params = {
            "product_category": "office_paper",
            "quantity": 200,
            "customer_type": "corporate",
            "key_issues": ["price", "delivery"],
        }

        with (
            patch.object(
                negotiation_agent, "_calculate_batna", return_value={"our_batna": 10000}
            ),
            patch.object(
                negotiation_agent,
                "_identify_zopa",
                return_value={"zopa_range": [9000, 11000]},
            ),
        ):
            strategy = await negotiation_agent._prepare_negotiation_strategy(
                negotiation_params
            )

            assert "batna_analysis" in strategy
            assert "zopa_analysis" in strategy
            assert "style_analysis" in strategy
            assert "targets" in strategy
            assert "concession_plan" in strategy
            assert "value_creation_opportunities" in strategy

    @pytest.mark.asyncio
    async def test_determine_negotiation_style(self, negotiation_agent):
        """Test negotiation style determination"""
        # Test collaborative style for long-term customer
        params_collaborative = {
            "customer_type": "corporate",
            "customer_info": {"relationship_length": 24},
        }
        style = negotiation_agent._determine_negotiation_style(params_collaborative)
        assert style["recommended_style"] == NegotiationStyle.COLLABORATIVE.value

        # Test competitive style for price-focused negotiation
        params_competitive = {
            "customer_type": "corporate",
            "key_issues": ["price", "budget"],
        }
        style = negotiation_agent._determine_negotiation_style(params_competitive)
        assert style["recommended_style"] == NegotiationStyle.COMPROMISING.value

    @pytest.mark.asyncio
    async def test_handle_preparation(
        self, negotiation_agent, sample_negotiation_message
    ):
        """Test negotiation preparation handling"""
        context = {"customer_id": "cust_123"}

        with patch.object(
            negotiation_agent,
            "_prepare_negotiation_strategy",
            return_value={
                "batna_analysis": {"our_batna": 10000},
                "zopa_analysis": {"zopa_range": [9000, 11000]},
                "targets": {"reservation_price": 9500},
            },
        ):
            response = await negotiation_agent._handle_preparation(
                sample_negotiation_message, context
            )

            assert response.sender_role == negotiation_agent.role
            assert "metadata" in response.model_dump()
            assert "negotiation_id" in response.metadata

    @pytest.mark.asyncio
    async def test_active_negotiations_tracking(self, negotiation_agent):
        """Test that active negotiations are tracked"""
        assert len(negotiation_agent.active_negotiations) == 0

        message = Message(
            content="Let's negotiate the price", sender_role=AgentRole.GENERAL
        )

        with patch.object(
            negotiation_agent,
            "_prepare_negotiation_strategy",
            return_value={
                "batna_analysis": {"our_batna": 10000},
                "zopa_analysis": {"zopa_range": [9000, 11000]},
                "targets": {"reservation_price": 9500},
            },
        ):
            response = await negotiation_agent._handle_preparation(message, {})

            negotiation_id = response.metadata.get("negotiation_id")
            assert negotiation_id in negotiation_agent.active_negotiations
            assert (
                negotiation_agent.active_negotiations[negotiation_id]["phase"]
                == NegotiationPhase.PREPARATION.value
            )

    @pytest.mark.asyncio
    async def test_get_style_behaviors(self, negotiation_agent):
        """Test getting behaviors for different negotiation styles"""
        collaborative_behaviors = negotiation_agent._get_style_behaviors(
            NegotiationStyle.COLLABORATIVE
        )
        assert "Focus on mutual gains" in collaborative_behaviors
        assert len(collaborative_behaviors) > 0

        competitive_behaviors = negotiation_agent._get_style_behaviors(
            NegotiationStyle.COMPETITIVE
        )
        assert "Maximize own gains" in competitive_behaviors

    @pytest.mark.asyncio
    async def test_negotiation_frameworks_loaded(self, negotiation_agent):
        """Test that negotiation frameworks are loaded"""
        assert "harvard_principles" in negotiation_agent.negotiation_frameworks
        assert "getting_to_yes" in negotiation_agent.negotiation_frameworks
        assert "spin_selling" in negotiation_agent.negotiation_frameworks
        assert "value_based" in negotiation_agent.negotiation_frameworks

    @pytest.mark.asyncio
    async def test_concession_strategies_loaded(self, negotiation_agent):
        """Test that concession strategies are loaded"""
        assert "reciprocal" in negotiation_agent.concession_strategies
        assert "conditional" in negotiation_agent.concession_strategies
        assert "packaged" in negotiation_agent.concession_strategies
        assert "goodwill" in negotiation_agent.concession_strategies
        assert "final_offer" in negotiation_agent.concession_strategies

    @pytest.mark.asyncio
    async def test_negotiation_tools_registered(self, negotiation_agent):
        """Test that all negotiation tools are registered"""
        expected_tools = [
            "prepare_negotiation_strategy",
            "analyze_negotiation_stance",
            "develop_concession_plan",
            "calculate_batna",
            "identify_zopa",
            "structure_creative_deal",
            "handle_objections",
            "close_negotiation",
            "assess_negotiation_outcome",
        ]

        for tool_name in expected_tools:
            assert tool_name in negotiation_agent.tools

    @pytest.mark.asyncio
    async def test_error_handling(self, negotiation_agent, sample_negotiation_message):
        """Test error handling in negotiation processing"""
        with patch.object(
            negotiation_agent,
            "_extract_negotiation_parameters",
            side_effect=Exception("Test error"),
        ):
            response = await negotiation_agent.process(sample_negotiation_message, {})

            assert "error" in response.content.lower()
            assert "metadata" in response.model_dump()
            assert "error" in response.metadata

    @pytest.mark.asyncio
    async def test_system_prompt_contains_negotiation_principles(
        self, negotiation_agent
    ):
        """Test that system prompt includes negotiation principles"""
        system_prompt = negotiation_agent._negotiation_system_prompt()

        assert "NEGOTIATION PRINCIPLES" in system_prompt
        assert "BATNA" in system_prompt
        assert "win-win" in system_prompt.lower()
        assert "Harvard" in system_prompt


class TestNegotiationPhaseEnum:
    """Test NegotiationPhase enumeration"""

    def test_negotiation_phases_defined(self):
        """Test all negotiation phases are defined"""
        assert NegotiationPhase.PREPARATION.value == "preparation"
        assert NegotiationPhase.OPENING.value == "opening"
        assert NegotiationPhase.BARGAINING.value == "bargaining"
        assert NegotiationPhase.CLOSING.value == "closing"
        assert NegotiationPhase.POST_NEGOTIATION.value == "post_negotiation"


class TestNegotiationStyleEnum:
    """Test NegotiationStyle enumeration"""

    def test_negotiation_styles_defined(self):
        """Test all negotiation styles are defined"""
        assert NegotiationStyle.COLLABORATIVE.value == "collaborative"
        assert NegotiationStyle.COMPETITIVE.value == "competitive"
        assert NegotiationStyle.ACCOMMODATING.value == "accommodating"
        assert NegotiationStyle.AVOIDING.value == "avoiding"
        assert NegotiationStyle.COMPROMISING.value == "compromising"
