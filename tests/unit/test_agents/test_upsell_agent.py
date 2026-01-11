import pytest
from datetime import datetime
from unittest.mock import AsyncMock, MagicMock, patch
from src.agents.sales.upsell_agent import UpsellAgent, UpsellOpportunityType
from src.core.schemas import Message
from src.utils.llm.prompt_templates import AgentRole

# src/agents/sales/test_upsell_agent.py


@pytest.fixture
def mock_sales_repo():
    """Mock sales repository"""
    repo = AsyncMock()
    repo.get_customer_orders.return_value = [
        {
            "order_id": "ORD-001",
            "order_date": "2024-01-01",
            "total_amount": 5000.0,
            "products": [{"sku": "PAP-A4-80GSM", "quantity": 1000}],
        }
    ]
    return repo


@pytest.fixture
def mock_customer_repo():
    """Mock customer repository"""
    repo = AsyncMock()
    repo.get_customer.return_value = {
        "customer_id": "CUST-001",
        "customer_type": "corporate",
        "annual_spend": 60000.0,
        "relationship_months": 18,
        "order_frequency": "monthly",
        "industry": "technology",
        "employee_count": 250,
    }
    return repo


@pytest.fixture
def mock_product_repo():
    """Mock product repository"""
    repo = AsyncMock()
    repo.get_product.return_value = {
        "product_id": "PROD-001",
        "sku": "PAP-A4-80GSM",
        "name": "A4 Office Paper",
        "category": "office_paper",
        "price": 25.0,
    }
    repo.get_products_by_category.return_value = [
        {
            "product_id": "PROD-002",
            "sku": "ENV-A4-WHITE",
            "name": "A4 White Envelopes",
            "category": "envelopes",
            "price": 15.0,
        },
        {
            "product_id": "PROD-003",
            "sku": "TONER-BLK",
            "name": "Black Toner Cartridge",
            "category": "toner_cartridges",
            "price": 45.0,
        },
    ]
    return repo


@pytest.fixture
def upsell_agent(mock_sales_repo, mock_customer_repo, mock_product_repo):
    """Create upsell agent with mocked dependencies"""
    agent = UpsellAgent(
        sales_repo=mock_sales_repo,
        customer_repo=mock_customer_repo,
        product_repo=mock_product_repo,
    )
    return agent


@pytest.mark.asyncio
class TestUpsellAgent:
    """Test suite for UpsellAgent"""

    async def test_agent_initialization(self, upsell_agent):
        """Test agent initializes correctly"""
        assert upsell_agent.role == AgentRole.UPSELL
        assert upsell_agent.name == "Upsell & Cross-Sell Specialist"
        assert "opportunity_identification" in upsell_agent.capabilities
        assert "customer_segmentation" in upsell_agent.capabilities
        assert len(upsell_agent.upsell_strategies) > 0
        assert len(upsell_agent.segmentation_rules) > 0

    async def test_system_prompt_includes_upsell_context(self, upsell_agent):
        """Test system prompt has upsell-specific content"""
        prompt = upsell_agent.system_prompt
        assert "Upsell & Cross-Sell Specialist" in prompt
        assert "Cross-Sell" in prompt
        assert "Customer satisfaction" in prompt
        assert "revenue growth" in prompt.lower()

    async def test_classify_recommendation_request(self, upsell_agent):
        """Test classification of recommendation requests"""
        request_type = await upsell_agent._classify_upsell_request(
            "Can you recommend some products?", None
        )
        assert request_type == "recommendation_request"

        request_type = await upsell_agent._classify_upsell_request(
            "What else should I consider?", None
        )
        assert request_type == "recommendation_request"

    async def test_classify_upgrade_request(self, upsell_agent):
        """Test classification of upgrade requests"""
        request_type = await upsell_agent._classify_upsell_request(
            "Do you have a better quality paper?", None
        )
        assert request_type == "upgrade_request"

        request_type = await upsell_agent._classify_upsell_request(
            "I'd like to upgrade to premium", None
        )
        assert request_type == "upgrade_request"

    async def test_classify_bundle_request(self, upsell_agent):
        """Test classification of bundle requests"""
        request_type = await upsell_agent._classify_upsell_request(
            "Do you offer bundle packages?", None
        )
        assert request_type == "bundle_request"

        request_type = await upsell_agent._classify_upsell_request(
            "Can I get a combination deal?", None
        )
        assert request_type == "bundle_request"

    async def test_classify_add_on_request(self, upsell_agent):
        """Test classification of add-on requests"""
        request_type = await upsell_agent._classify_upsell_request(
            "What additional items should I add?", None
        )
        assert request_type == "add_on_request"

    async def test_classify_opportunity_analysis(self, upsell_agent):
        """Test classification of opportunity analysis"""
        request_type = await upsell_agent._classify_upsell_request(
            "What growth opportunities do we have?", None
        )
        assert request_type == "opportunity_analysis"

    async def test_extract_purchase_data_products(self, upsell_agent):
        """Test extraction of product information"""
        content = "I need office paper and some envelopes"
        context = {"customer_info": {"customer_id": "CUST-001"}}

        purchase_data = await upsell_agent._extract_purchase_data(content, context)

        assert "current_products" in purchase_data
        assert "customer_profile" in purchase_data
        assert purchase_data["use_case"] in ["office", "general"]

    async def test_extract_purchase_data_budget(self, upsell_agent):
        """Test extraction of budget information"""
        content = "My budget is around $500 for office supplies"
        context = {}

        purchase_data = await upsell_agent._extract_purchase_data(content, context)

        assert "budget" in purchase_data
        # Budget extraction implementation may vary

    async def test_segment_customers_high_value(self, upsell_agent):
        """Test customer segmentation for high-value customers"""
        customer_profile = {
            "annual_spend": 75000.0,
            "relationship_months": 24,
            "order_frequency": "weekly",
        }

        segment = await upsell_agent._segment_customers(customer_profile)

        assert "segment_name" in segment
        assert "segment_details" in segment

    async def test_segment_customers_growth_business(self, upsell_agent):
        """Test segmentation for growth businesses"""
        customer_profile = {
            "recent_growth": 25.0,
            "employee_count": 150,
            "industry": "technology",
        }

        segment = await upsell_agent._segment_customers(customer_profile)

        assert segment is not None
        assert "segment_name" in segment

    async def test_generate_personalized_recommendations(
        self, upsell_agent, mock_product_repo
    ):
        """Test generation of personalized recommendations"""
        current_products = [
            {"product_id": "PROD-001", "category": "office_paper", "name": "A4 Paper"}
        ]
        customer_profile = {
            "customer_type": "corporate",
            "annual_spend": 50000.0,
            "industry": "technology",
        }
        budget_constraints = {"max_amount": 100.0}

        recommendations = await upsell_agent._generate_personalized_recommendations(
            current_products=current_products,
            customer_profile=customer_profile,
            budget_constraints=budget_constraints,
        )

        assert "recommendations" in recommendations
        assert "estimated_annual_value" in recommendations
        assert "confidence_score" in recommendations

    async def test_apply_budget_filters(self, upsell_agent):
        """Test budget filtering of products"""
        products = [
            {"product_id": "P1", "name": "Product 1", "price": 25.0},
            {"product_id": "P2", "name": "Product 2", "price": 75.0},
            {"product_id": "P3", "name": "Product 3", "price": 150.0},
        ]
        budget_constraints = {"max_amount": 50.0}

        filtered = upsell_agent._apply_budget_filters(products, budget_constraints)

        # Should filter products within 1.5x budget
        assert all(p["price"] <= 75.0 for p in filtered)

    async def test_apply_budget_filters_no_constraints(self, upsell_agent):
        """Test filtering with no budget constraints"""
        products = [
            {"product_id": "P1", "price": 25.0},
            {"product_id": "P2", "price": 250.0},
        ]

        filtered = upsell_agent._apply_budget_filters(products, {})

        assert len(filtered) == len(products)

    async def test_score_and_rank_recommendations(self, upsell_agent):
        """Test scoring and ranking of recommendations"""
        products = [
            {"product_id": "P1", "name": "Product 1", "category": "envelopes"},
            {"product_id": "P2", "name": "Product 2", "category": "toner"},
        ]
        current_products = [{"category": "office_paper"}]
        customer_profile = {"customer_type": "corporate"}
        segment = {"segment_name": "high_value_corporate"}

        ranked = upsell_agent._score_and_rank_recommendations(
            products, current_products, customer_profile, segment
        )

        assert len(ranked) <= 5
        # Should have recommendation scores
        for product in ranked:
            assert "recommendation_score" in product

    async def test_calculate_estimated_value(self, upsell_agent):
        """Test calculation of estimated value"""
        recommendations = [
            {"price": 25.0, "estimated_quantity": 10},
            {"price": 50.0, "estimated_quantity": 5},
        ]
        customer_profile = {"order_frequency": "monthly"}

        estimated_value = upsell_agent._calculate_estimated_value(
            recommendations, customer_profile
        )

        assert isinstance(estimated_value, (int, float))
        assert estimated_value >= 0

    async def test_calculate_confidence_score(self, upsell_agent):
        """Test confidence score calculation"""
        customer_profile = {
            "annual_spend": 50000.0,
            "relationship_months": 12,
            "order_frequency": "monthly",
        }

        confidence = upsell_agent._calculate_confidence_score(
            current_product_count=3,
            recommendation_count=2,
            customer_profile=customer_profile,
        )

        assert 0.0 <= confidence <= 1.0

    async def test_process_recommendation_request(
        self, upsell_agent, mock_customer_repo
    ):
        """Test processing of recommendation request"""
        message = Message(
            sender_role=AgentRole.GENERAL,
            content="Can you recommend complementary products for office paper?",
            metadata={},
        )
        context = {
            "customer_id": "CUST-001",
            "customer_info": await mock_customer_repo.get_customer("CUST-001"),
        }

        response = await upsell_agent.process(message, context)

        assert response is not None
        assert response.sender_role == upsell_agent.role
        assert len(response.content) > 0

    async def test_process_without_customer_info(self, upsell_agent):
        """Test processing without customer information"""
        message = Message(
            sender_role=AgentRole.GENERAL,
            content="What products do you recommend?",
            metadata={},
        )

        response = await upsell_agent.process(message, {})

        assert response is not None
        assert response.sender_role == upsell_agent.role

    async def test_process_handles_errors(self, upsell_agent):
        """Test error handling during processing"""
        message = Message(
            sender_role=AgentRole.GENERAL, content="Test message", metadata={}
        )

        # Mock a method to raise an exception
        with patch.object(
            upsell_agent,
            "_classify_upsell_request",
            side_effect=Exception("Test error"),
        ):
            response = await upsell_agent.process(message, {})

            assert response is not None
            assert (
                "error" in response.content.lower()
                or "apologize" in response.content.lower()
            )

    async def test_tools_initialization(self, upsell_agent):
        """Test that all required tools are initialized"""
        expected_tools = [
            "analyze_customer_for_opportunities",
            "generate_personalized_recommendations",
            "calculate_upsell_roi",
            "identify_best_timing",
            "develop_upsell_proposal",
            "segment_customers",
            "track_upsell_performance",
            "handle_upsell_objections",
        ]

        for tool_name in expected_tools:
            assert tool_name in upsell_agent.tools

    async def test_compatibility_matrix_loaded(self, upsell_agent):
        """Test product compatibility matrix is loaded"""
        assert len(upsell_agent.compatibility_matrix) > 0
        assert "office_paper" in upsell_agent.compatibility_matrix
        assert isinstance(upsell_agent.compatibility_matrix["office_paper"], list)

    async def test_upsell_strategies_loaded(self, upsell_agent):
        """Test upsell strategies are loaded"""
        assert len(upsell_agent.upsell_strategies) > 0
        assert "need_based" in upsell_agent.upsell_strategies
        assert "value_add" in upsell_agent.upsell_strategies

    async def test_segmentation_rules_loaded(self, upsell_agent):
        """Test segmentation rules are loaded"""
        assert len(upsell_agent.segmentation_rules) > 0
        assert "high_value_corporate" in upsell_agent.segmentation_rules
        assert "growth_business" in upsell_agent.segmentation_rules

    async def test_summarize_customer_profile(self, upsell_agent):
        """Test customer profile summarization"""
        customer_profile = {
            "customer_type": "corporate",
            "annual_spend": 75000.0,
            "relationship_months": 24,
            "order_frequency": "monthly",
            "industry": "technology",
            "employee_count": 250,
        }

        summary = upsell_agent._summarize_customer_profile(customer_profile)

        assert "customer_type" in summary
        assert "annual_spend" in summary
        assert summary["customer_type"] == "corporate"
        assert summary["annual_spend"] == 75000.0

    async def test_calculate_profile_completeness(self, upsell_agent):
        """Test profile completeness calculation"""
        complete_profile = {
            "customer_type": "corporate",
            "annual_spend": 50000.0,
            "relationship_months": 12,
            "order_frequency": "monthly",
            "industry": "technology",
        }

        completeness = upsell_agent._calculate_profile_completeness(complete_profile)

        assert 0.0 <= completeness <= 1.0

    async def test_determine_next_actions(self, upsell_agent):
        """Test determination of next actions"""
        recommendations = [
            {"product_id": "P1", "name": "Product 1"},
            {"product_id": "P2", "name": "Product 2"},
        ]
        segment = {"segment_name": "high_value_corporate"}

        next_actions = upsell_agent._determine_next_actions(recommendations, segment)

        assert isinstance(next_actions, list)
        assert len(next_actions) > 0

    async def test_upsell_opportunity_types_enum(self):
        """Test UpsellOpportunityType enum"""
        assert UpsellOpportunityType.CROSS_SELL == "cross_sell"
        assert UpsellOpportunityType.UPSELL == "upsell"
        assert UpsellOpportunityType.BUNDLE == "bundle"
        assert UpsellOpportunityType.UPGRADE == "upgrade"
        assert UpsellOpportunityType.ADD_ON == "add_on"
        assert UpsellOpportunityType.RENEWAL == "renewal"
        assert UpsellOpportunityType.EXPANSION == "expansion"
