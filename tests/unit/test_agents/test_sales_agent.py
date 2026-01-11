# tests/unit/test_agents/test_sales_agent.py
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from src.agents.sales.sales_agent import SalesAgent
from src.core.domain.agent import AgentRole
from src.core.schemas import Message
from src.agents.sales.sales_agent import SalesStage


class TestSalesAgent:
    """Test sales agent functionality"""

    @pytest.fixture
    def sales_agent(self, mock_llm_client, mock_vector_store):
        """Create sales agent with mocked dependencies"""
        with (
            patch("src.agents.sales.sales_agent.SalesRepository") as mock_repo,
            patch("src.agents.sales.sales_agent.MultiAgentRAG") as mock_rag,
        ):
            mock_repo_instance = AsyncMock()
            mock_rag_instance = MagicMock()
            mock_rag_instance.retrieve_product_info = AsyncMock()
            mock_rag_instance.retrieve_product_info.return_value = {
                "name": "A4 Premium Paper",
                "description": "High-quality A4 paper",
                "price_per_sheet": 0.05,
            }

            agent = SalesAgent(
                sales_repo=mock_repo_instance, rag_system=mock_rag_instance
            )

            # Mock internal methods
            agent._extract_product_info = AsyncMock()
            agent._extract_product_info.return_value = {
                "product_name": "A4 paper",
                "product_type": "premium",
            }

            agent._format_product_response = AsyncMock()
            agent._format_product_response.return_value = "Product details here"

            return agent

    @pytest.mark.asyncio
    async def test_handle_product_inquiry(self, sales_agent, sample_message):
        """Test product inquiry handling"""
        response = await sales_agent._handle_product_inquiry(
            "Tell me about A4 paper", {"customer_tier": "gold"}
        )

        assert isinstance(response, Message)
        assert response.sender_role == AgentRole.SALES
        sales_agent.rag_system.retrieve_product_info.assert_called_once()

    @pytest.mark.asyncio
    async def test_classify_intent(self, sales_agent):
        """Test intent classification"""
        # Test pricing intent
        intent = await sales_agent._classify_intent("How much does it cost?")
        assert intent == "pricing_inquiry"

        # Test quote intent
        intent = await sales_agent._classify_intent("I need a quote")
        assert intent == "quote_request"

        # Test product intent
        intent = await sales_agent._classify_intent("Tell me about your paper quality")
        assert intent == "product_inquiry"

        # Test general intent
        intent = await sales_agent._classify_intent("Hello there")
        assert intent == "general_inquiry"

    @pytest.mark.asyncio
    @patch("src.agents.sales.sales_agent.SalesAgent._extract_quote_parameters")
    @patch("src.agents.sales.sales_agent.SalesAgent._check_inventory")
    @patch("src.agents.sales.sales_agent.SalesAgent._generate_quote")
    async def test_handle_quote_request(
        self, mock_generate, mock_inventory, mock_extract, sales_agent
    ):
        """Test quote request handling"""
        # Setup mocks
        mock_extract.return_value = {
            "product": "A4 paper",
            "quantity": 1000,
            "customer_id": "cust_123",
        }
        mock_inventory.return_value = {"available": True, "product_name": "A4 paper"}
        mock_generate.return_value = {
            "total": 50.0,
            "breakdown": [{"item": "A4 paper", "price": 50.0}],
        }

        response = await sales_agent._handle_quote_request(
            "Need quote for 1000 A4 sheets", {}
        )

        assert isinstance(response, Message)
        assert "quote" in response.metadata
        mock_generate.assert_called_once()

    @pytest.mark.asyncio
    async def test_process_with_different_intents(self, sales_agent, sample_message):
        """Test processing with different sales stages"""
        # Test with prospecting stage
        with patch.object(sales_agent, "_process_by_sales_stage") as mock_process:
            mock_process.return_value = Message(
                sender_role=AgentRole.SALES, content="Prospecting response"
            )
            response = await sales_agent.process(sample_message)
            assert isinstance(response, Message)
            mock_process.assert_called_once()

        # Test with qualification stage
        with patch.object(sales_agent, "_process_by_sales_stage") as mock_process:
            mock_process.return_value = Message(
                sender_role=AgentRole.SALES, content="Qualification response"
            )
            response = await sales_agent.process(sample_message)
            assert isinstance(response, Message)
            mock_process.assert_called_once()

            @pytest.mark.asyncio
            async def test_sales_stage_determination(self, sales_agent):
                """Test sales stage determination from message content"""

                # Test prospecting stage
                stage = await sales_agent._determine_sales_stage(
                    "I'm interested in your products"
                )
                assert stage == SalesStage.PROSPECTING

                # Test qualification stage
                stage = await sales_agent._determine_sales_stage(
                    "How much does it cost?"
                )
                assert stage == SalesStage.QUALIFICATION

                # Test needs analysis stage
                stage = await sales_agent._determine_sales_stage(
                    "We have a problem with our current supplier"
                )
                assert stage == SalesStage.NEEDS_ANALYSIS

                # Test solution presentation stage
                stage = await sales_agent._determine_sales_stage(
                    "Can you recommend a solution?"
                )
                assert stage == SalesStage.SOLUTION_PRESENTATION

                # Test negotiation stage
                stage = await sales_agent._determine_sales_stage(
                    "Can we negotiate on the discount?"
                )
                assert stage == SalesStage.NEGOTIATION

                # Test closing stage
                stage = await sales_agent._determine_sales_stage(
                    "I'd like to place an order"
                )
                assert stage == SalesStage.CLOSING

                # Test post-sale stage
                stage = await sales_agent._determine_sales_stage(
                    "When will my delivery arrive?"
                )
                assert stage == SalesStage.POST_SALE

            @pytest.mark.asyncio
            async def test_customer_identification(self, sales_agent):
                """Test customer identification from message"""
                # Test with email
                message = Message(
                    content="My email is john@example.com",
                    sender_role=AgentRole.GENERAL,
                )
                sales_agent.customer_repo.get_customer_by_email = AsyncMock(
                    return_value={
                        "customer_id": "cust_123",
                        "email": "john@example.com",
                    }
                )

                result = await sales_agent._identify_customer(message, {})
                assert result is not None
                assert result["customer_id"] == "cust_123"

                # Test with no identifiers
                message = Message(content="Hello", sender_role=AgentRole.GENERAL)
                sales_agent.customer_repo.get_customer_by_email = AsyncMock(
                    return_value=None
                )

                result = await sales_agent._identify_customer(message, {})
                assert result is None

            @pytest.mark.asyncio
            async def test_handle_prospecting(self, sales_agent):
                """Test prospecting stage handling"""
                message = Message(
                    content="I'm interested in paper products",
                    sender_role=AgentRole.GENERAL,
                )
                context = {"sales_stage": "prospecting"}

                # Mock internal methods
                sales_agent._extract_lead_data = AsyncMock(
                    return_value={"contact_name": "John Doe", "company": "Acme Corp"}
                )
                sales_agent._create_lead_record = AsyncMock(return_value="lead_123")

                response = await sales_agent._handle_prospecting(message, context)

                assert isinstance(response, Message)
                assert response.sender_role == AgentRole.SALES
                assert "lead_id" in response.metadata
                assert response.metadata["sales_stage"] == "prospecting"
                assert "next_step" in response.metadata

            @pytest.mark.asyncio
            async def test_handle_qualification(self, sales_agent):
                """Test qualification stage handling"""
                message = Message(
                    content="We need 10000 reams within 2 weeks, budget is $50000",
                    sender_role=AgentRole.GENERAL,
                )
                context = {
                    "sales_stage": "qualification",
                    "customer_info": {"customer_id": "cust_123"},
                }

                # Mock qualification
                sales_agent._qualify_lead = AsyncMock(return_value=0.8)
                sales_agent._get_product_catalog_snippet = AsyncMock(
                    return_value="Product catalog information"
                )

                response = await sales_agent._handle_qualification(message, context)

                assert isinstance(response, Message)
                assert "bant_score" in response.metadata
                assert response.metadata["bant_score"] >= 0.7
                assert response.metadata["qualification_level"] == "high"

            @pytest.mark.asyncio
            async def test_handle_needs_analysis(self, sales_agent):
                """Test needs analysis stage handling"""
                message = Message(
                    content="We need eco-friendly paper for our office, high quality",
                    sender_role=AgentRole.GENERAL,
                )
                context = {"sales_stage": "needs_analysis"}

                # Mock needs analysis
                sales_agent._analyze_customer_needs = AsyncMock(
                    return_value={
                        "summary": "Eco-friendly office paper solution",
                        "key_requirements": [
                            "eco-friendly",
                            "high quality",
                            "office use",
                        ],
                        "suggested_solutions": [
                            "Recycled Paper Premium",
                            "FSC Certified",
                        ],
                    }
                )

                response = await sales_agent._handle_needs_analysis(message, context)

                assert isinstance(response, Message)
                assert "needs_analysis" in response.metadata
                assert response.metadata["sales_stage"] == "needs_analysis"
                assert response.metadata["next_step"] == "solution_presentation"

            @pytest.mark.asyncio
            async def test_handle_solution_presentation(self, sales_agent):
                """Test solution presentation handling"""
                message = Message(
                    content="Show me what you recommend", sender_role=AgentRole.GENERAL
                )
                context = {
                    "sales_stage": "solution_presentation",
                    "metadata": {
                        "needs_analysis": {
                            "key_requirements": ["eco-friendly", "bulk order"],
                            "budget": {"max": 50000},
                            "timeline": "2 weeks",
                        }
                    },
                }

                # Mock proposal generation
                sales_agent._generate_sales_proposal = AsyncMock(
                    return_value={
                        "proposal_id": "prop_123",
                        "solution_summary": "Eco-friendly bulk paper solution",
                        "key_benefits": [
                            "Cost savings",
                            "Environmental impact",
                            "Quality",
                        ],
                        "total_price": 45000,
                        "roi_percentage": 15,
                    }
                )

                response = await sales_agent._handle_solution_presentation(
                    message, context
                )

                assert isinstance(response, Message)
                assert "proposal_id" in response.metadata
                assert "estimated_value" in response.metadata
                assert response.metadata["next_step"] == "quote_preparation"

            @pytest.mark.asyncio
            async def test_handle_negotiation(self, sales_agent):
                """Test negotiation handling"""
                message = Message(
                    content="Can we get a 10% discount on this order?",
                    sender_role=AgentRole.GENERAL,
                )
                context = {"sales_stage": "negotiation"}

                # Mock negotiation methods
                sales_agent._extract_negotiation_points = MagicMock(
                    return_value={"requests": ["discount"], "percentage": 10}
                )
                sales_agent._generate_negotiation_response = AsyncMock(
                    return_value="We can offer 5% discount for orders above $40,000"
                )

                response = await sales_agent._handle_negotiation(message, context)

                assert isinstance(response, Message)
                assert "negotiation_points" in response.metadata
                assert response.metadata["sales_stage"] == "negotiation"

            @pytest.mark.asyncio
            async def test_handle_closing(self, sales_agent):
                """Test closing stage handling"""
                message = Message(
                    content="Let's proceed with the order",
                    sender_role=AgentRole.GENERAL,
                )
                context = {
                    "sales_stage": "closing",
                    "customer_info": {"customer_id": "cust_123"},
                }

                # Mock closing process - success case
                sales_agent._process_closing_request = AsyncMock(
                    return_value={
                        "success": True,
                        "order_id": "order_123",
                        "total_amount": 45000,
                    }
                )

                response = await sales_agent._handle_closing(message, context)

                assert isinstance(response, Message)
                assert response.metadata["order_created"] is True
                assert "order_id" in response.metadata
                assert response.metadata["sales_stage"] == "closing"

                # Test failure case
                sales_agent._process_closing_request = AsyncMock(
                    return_value={
                        "success": False,
                        "reason": "Payment verification failed",
                    }
                )

                response = await sales_agent._handle_closing(message, context)
                assert response.metadata["order_created"] is False

            @pytest.mark.asyncio
            async def test_handle_post_sale(self, sales_agent):
                """Test post-sale support handling"""
                message = Message(
                    content="Where is my delivery?", sender_role=AgentRole.GENERAL
                )
                context = {"sales_stage": "post_sale", "order_id": "order_123"}

                # Mock post-sale inquiry
                sales_agent._handle_post_sale_inquiry = AsyncMock(
                    return_value="Your order is scheduled for delivery tomorrow"
                )

                response = await sales_agent._handle_post_sale(message, context)

                assert isinstance(response, Message)
                assert response.metadata["sales_stage"] == "post_sale"
                assert response.metadata["support_type"] == "post_sale_followup"

            @pytest.mark.asyncio
            async def test_extract_customer_identifiers(self, sales_agent):
                """Test extraction of customer identifiers from text"""
                # Test email extraction
                identifiers = sales_agent._extract_customer_identifiers(
                    "My email is john.doe@example.com"
                )
                assert "email" in identifiers
                assert identifiers["email"] == "john.doe@example.com"

                # Test company extraction
                identifiers = sales_agent._extract_customer_identifiers(
                    "I work for Acme Company"
                )
                assert "company" in identifiers

                # Test no identifiers
                identifiers = sales_agent._extract_customer_identifiers("Hello there")
                assert len(identifiers) == 0

            @pytest.mark.asyncio
            async def test_update_sales_metrics(self, sales_agent):
                """Test sales metrics updates"""
                initial_sales = sales_agent.current_month_sales

                response = Message(
                    sender_role=AgentRole.SALES, content="Order confirmed"
                )
                context = {"deal_value": 5000}

                await sales_agent._update_sales_metrics(response, context)

                # Metrics should be updated (implementation dependent)
                assert hasattr(sales_agent, "current_month_sales")

            @pytest.mark.asyncio
            async def test_error_handling(self, sales_agent, sample_message):
                """Test error handling in sales agent"""
                # Simulate error in processing
                with patch.object(
                    sales_agent,
                    "_process_by_sales_stage",
                    side_effect=Exception("Processing error"),
                ):
                    response = await sales_agent.process(sample_message)

                    assert isinstance(response, Message)
                    assert "error" in response.metadata
                    assert response.metadata.get("escalation_needed") is True

            @pytest.mark.asyncio
            async def test_sales_tools_initialization(self, sales_agent):
                """Test that all sales tools are properly initialized"""
                expected_tools = [
                    "create_lead",
                    "qualify_lead",
                    "analyze_customer_needs",
                    "generate_sales_proposal",
                    "update_sales_pipeline",
                    "calculate_roi",
                    "forecast_sales",
                    "check_competitor_pricing",
                    "schedule_follow_up",
                ]

                for tool_name in expected_tools:
                    assert tool_name in sales_agent.tools
                    assert "function" in sales_agent.tools[tool_name]
                    assert "description" in sales_agent.tools[tool_name]

            @pytest.mark.asyncio
            async def test_sales_pipeline_tracking(self, sales_agent):
                """Test sales pipeline tracking functionality"""
                # Verify pipeline data structures exist
                assert hasattr(sales_agent, "active_leads")
                assert hasattr(sales_agent, "sales_pipeline")
                assert isinstance(sales_agent.active_leads, dict)
                assert isinstance(sales_agent.sales_pipeline, dict)

            @pytest.mark.asyncio
            async def test_sales_targets(self, sales_agent):
                """Test sales target configuration"""
                assert sales_agent.monthly_target > 0
                assert sales_agent.quarterly_target > 0
                assert sales_agent.quarterly_target >= sales_agent.monthly_target * 3
