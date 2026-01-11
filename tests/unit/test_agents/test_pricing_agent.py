import pytest
from datetime import datetime, timedelta
from decimal import Decimal
from unittest.mock import AsyncMock, MagicMock, patch
from src.agents.sales.pricing_agent import PricingAgent
from src.core.schemas import Message
from src.database.repositories.pricing_repository import PricingRepository
from src.database.repositories.product_repository import ProductRepository
from src.utils.llm.prompt_templates import AgentRole

# src/agents/sales/test_pricing_agent.py


@pytest.fixture
def mock_product_repo():
    """Mock product repository"""
    repo = AsyncMock(spec=ProductRepository)

    # Mock product data
    repo.get_product_by_code = AsyncMock(
        return_value={
            "product_code": "OFF-001",
            "name": "Premium Office Paper",
            "category": "office_paper",
            "description": "High-quality 80gsm office paper",
            "base_price": 25.00,
        }
    )

    return repo


@pytest.fixture
def mock_pricing_repo():
    """Mock pricing repository"""
    repo = AsyncMock(spec=PricingRepository)

    repo.get_base_cost = AsyncMock(return_value=20.00)
    repo.save_quote = AsyncMock(return_value=True)
    repo.get_quote = AsyncMock(return_value=None)

    return repo


@pytest.fixture
def pricing_agent(mock_product_repo, mock_pricing_repo):
    """Create pricing agent with mocked dependencies"""
    agent = PricingAgent(product_repo=mock_product_repo, pricing_repo=mock_pricing_repo)
    return agent


class TestPricingAgentInitialization:
    """Test pricing agent initialization"""

    def test_agent_initialization(self, pricing_agent):
        """Test that agent initializes with correct properties"""
        assert pricing_agent.role == AgentRole.PRICING
        assert pricing_agent.name == "Pricing Strategy Specialist"
        assert "dynamic_pricing" in pricing_agent.capabilities
        assert "quote_generation" in pricing_agent.capabilities

    def test_pricing_strategies_loaded(self, pricing_agent):
        """Test that pricing strategies are loaded"""
        assert "cost_plus" in pricing_agent.pricing_strategies
        assert "value_based" in pricing_agent.pricing_strategies
        assert "tiered" in pricing_agent.pricing_strategies

    def test_cost_components_loaded(self, pricing_agent):
        """Test that cost components are loaded"""
        assert "office_paper" in pricing_agent.cost_components
        assert "specialty_paper" in pricing_agent.cost_components

    def test_pricing_tools_initialized(self, pricing_agent):
        """Test that pricing tools are initialized"""
        assert "calculate_base_price" in pricing_agent.tools
        assert "generate_detailed_quote" in pricing_agent.tools
        assert "calculate_volume_discount" in pricing_agent.tools


class TestRequestClassification:
    """Test pricing request classification"""

    @pytest.mark.asyncio
    async def test_classify_quote_request(self, pricing_agent):
        """Test classification of quote requests"""
        content = "I need a quote for 100 reams of office paper"
        request_type = await pricing_agent._classify_pricing_request(content)
        assert request_type == "quote_request"

    @pytest.mark.asyncio
    async def test_classify_discount_request(self, pricing_agent):
        """Test classification of discount requests"""
        content = "Can you offer a better price or discount?"
        request_type = await pricing_agent._classify_pricing_request(content)
        assert request_type == "discount_request"

    @pytest.mark.asyncio
    async def test_classify_volume_pricing(self, pricing_agent):
        """Test classification of volume pricing requests"""
        content = "What's your pricing for bulk orders?"
        request_type = await pricing_agent._classify_pricing_request(content)
        assert request_type == "volume_pricing"

    @pytest.mark.asyncio
    async def test_classify_competitive_analysis(self, pricing_agent):
        """Test classification of competitive analysis requests"""
        content = "How do your prices compare to competitors?"
        request_type = await pricing_agent._classify_pricing_request(content)
        assert request_type == "competitive_analysis"


class TestQuoteGeneration:
    """Test quote generation functionality"""

    @pytest.mark.asyncio
    async def test_generate_detailed_quote_single_item(self, pricing_agent):
        """Test generating quote for single item"""
        items = [
            {
                "product_code": "OFF-001",
                "product_name": "Office Paper",
                "quantity": 10,
                "unit": "ream",
            }
        ]

        quote = await pricing_agent._generate_detailed_quote(
            items=items, customer_type="individual", delivery_preference="standard"
        )

        assert quote is not None
        assert "quote_id" in quote
        assert "items" in quote
        assert len(quote["items"]) == 1
        assert "pricing_summary" in quote
        assert quote["pricing_summary"]["total_amount"] > 0

    @pytest.mark.asyncio
    async def test_generate_quote_with_corporate_discount(self, pricing_agent):
        """Test quote generation with corporate discount"""
        items = [
            {
                "product_code": "OFF-001",
                "product_name": "Office Paper",
                "quantity": 100,
                "unit": "ream",
            }
        ]

        quote = await pricing_agent._generate_detailed_quote(
            items=items, customer_type="corporate", delivery_preference="standard"
        )

        assert quote["pricing_summary"]["customer_discount"] > 0
        assert quote["pricing_summary"]["discount_percentage"] > 0

    @pytest.mark.asyncio
    async def test_generate_quote_with_express_delivery(self, pricing_agent):
        """Test quote with express delivery"""
        items = [
            {
                "product_code": "OFF-001",
                "product_name": "Office Paper",
                "quantity": 10,
                "unit": "ream",
            }
        ]

        quote = await pricing_agent._generate_detailed_quote(
            items=items, customer_type="individual", delivery_preference="express"
        )

        assert quote["pricing_summary"]["shipping_cost"] > 0

    @pytest.mark.asyncio
    async def test_quote_validity_period(self, pricing_agent):
        """Test that quote has correct validity period"""
        items = [{"product_code": "OFF-001", "quantity": 10}]

        quote = await pricing_agent._generate_detailed_quote(items=items)

        generated_date = datetime.fromisoformat(quote["generated_date"])
        valid_until = datetime.fromisoformat(quote["valid_until"])

        # Should be valid for 30 days
        expected_validity = generated_date + timedelta(days=30)
        assert abs((valid_until - expected_validity).total_seconds()) < 60


class TestPriceCalculation:
    """Test price calculation methods"""

    @pytest.mark.asyncio
    async def test_calculate_base_price(self, pricing_agent):
        """Test base price calculation"""
        cost_components = {
            "raw_materials": 0.35,
            "manufacturing": 0.25,
            "logistics": 0.20,
            "overhead": 0.15,
            "profit_margin": 0.05,
        }

        base_price = await pricing_agent._calculate_base_price(
            product_category="office_paper",
            cost_components=cost_components,
            target_margin=0.20,
        )

        assert base_price > 0
        assert isinstance(base_price, float)

    @pytest.mark.asyncio
    async def test_apply_quantity_adjustments_small_order(self, pricing_agent):
        """Test quantity adjustments for small orders"""
        base_price = 25.00
        quantity = 50

        adjusted_price = await pricing_agent._apply_quantity_adjustments(
            base_price, quantity
        )

        # Small order should have no discount
        assert adjusted_price == base_price

    @pytest.mark.asyncio
    async def test_apply_quantity_adjustments_medium_order(self, pricing_agent):
        """Test quantity adjustments for medium orders (100-499)"""
        base_price = 25.00
        quantity = 150

        adjusted_price = await pricing_agent._apply_quantity_adjustments(
            base_price, quantity
        )

        # Should have 5% discount
        expected_price = base_price * 0.95
        assert adjusted_price == pytest.approx(expected_price, rel=0.01)

    @pytest.mark.asyncio
    async def test_apply_quantity_adjustments_large_order(self, pricing_agent):
        """Test quantity adjustments for large orders (1000+)"""
        base_price = 25.00
        quantity = 1500

        adjusted_price = await pricing_agent._apply_quantity_adjustments(
            base_price, quantity
        )

        # Should have 15% discount
        expected_price = base_price * 0.85
        assert adjusted_price == pytest.approx(expected_price, rel=0.01)


class TestDiscountCalculations:
    """Test discount calculation methods"""

    def test_customer_discount_individual(self, pricing_agent):
        """Test discount for individual customers"""
        subtotal = 500.00
        discount = pricing_agent._get_customer_discount("individual", subtotal)
        assert discount == 0.0

    def test_customer_discount_corporate(self, pricing_agent):
        """Test discount for corporate customers"""
        subtotal = 500.00
        discount = pricing_agent._get_customer_discount("corporate", subtotal)
        assert discount == 50.0  # 10% of 500

    def test_customer_discount_government(self, pricing_agent):
        """Test discount for government customers"""
        subtotal = 500.00
        discount = pricing_agent._get_customer_discount("government", subtotal)
        assert discount == 75.0  # 15% of 500

    def test_customer_discount_nonprofit(self, pricing_agent):
        """Test discount for nonprofit customers"""
        subtotal = 500.00
        discount = pricing_agent._get_customer_discount("nonprofit", subtotal)
        assert discount == 100.0  # 20% of 500


class TestShippingCalculation:
    """Test shipping cost calculation"""

    def test_shipping_small_order(self, pricing_agent):
        """Test shipping for orders under $100"""
        cost = pricing_agent._calculate_shipping_cost(75.00, "standard")
        assert cost == 15.00

    def test_shipping_medium_order(self, pricing_agent):
        """Test shipping for orders $100-$499"""
        cost = pricing_agent._calculate_shipping_cost(250.00, "standard")
        assert cost == 10.00

    def test_shipping_large_order(self, pricing_agent):
        """Test shipping for orders $500-$999"""
        cost = pricing_agent._calculate_shipping_cost(750.00, "standard")
        assert cost == 5.00

    def test_shipping_free_threshold(self, pricing_agent):
        """Test free shipping for orders over $1000"""
        cost = pricing_agent._calculate_shipping_cost(1500.00, "standard")
        assert cost == 0.0

    def test_shipping_express_multiplier(self, pricing_agent):
        """Test express delivery multiplier"""
        standard_cost = pricing_agent._calculate_shipping_cost(250.00, "standard")
        express_cost = pricing_agent._calculate_shipping_cost(250.00, "express")
        assert express_cost == standard_cost * 2.0


class TestQuoteDataExtraction:
    """Test quote data extraction from messages"""

    @pytest.mark.asyncio
    async def test_extract_single_product(self, pricing_agent):
        """Test extracting single product from message"""
        content = "I need a quote for office paper"
        data = await pricing_agent._extract_quote_data(content)

        assert len(data["items"]) == 1
        assert data["items"][0]["product_name"] == "Office Paper"

    @pytest.mark.asyncio
    async def test_extract_quantity(self, pricing_agent):
        """Test extracting quantity from message"""
        content = "I need 50 reams of office paper"
        data = await pricing_agent._extract_quote_data(content)

        assert data["items"][0]["quantity"] == 50

    @pytest.mark.asyncio
    async def test_extract_corporate_customer(self, pricing_agent):
        """Test identifying corporate customer"""
        content = "Our company needs office paper"
        data = await pricing_agent._extract_quote_data(content)

        assert data["customer_type"] == "corporate"

    @pytest.mark.asyncio
    async def test_extract_express_delivery(self, pricing_agent):
        """Test identifying express delivery request"""
        content = "I need urgent delivery of office paper"
        data = await pricing_agent._extract_quote_data(content)

        assert data["delivery"] == "express"


class TestMessageProcessing:
    """Test message processing workflow"""

    @pytest.mark.asyncio
    async def test_process_quote_request(self, pricing_agent):
        """Test processing quote request message"""
        message = Message(
            sender_role=AgentRole.GENERAL,
            content="I need a quote for 100 reams of office paper",
            metadata={},
        )

        response = await pricing_agent.process(message, context={})

        assert response is not None
        assert isinstance(response, Message)
        assert "quote" in response.content.lower() or "QT" in response.content
        assert response.metadata.get("quote_id") is not None

    @pytest.mark.asyncio
    async def test_process_incomplete_request(self, pricing_agent):
        """Test processing incomplete quote request"""
        message = Message(
            sender_role=AgentRole.GENERAL, content="I need a quote", metadata={}
        )

        response = await pricing_agent.process(message, context={})

        assert (
            "specify" in response.content.lower()
            or "details" in response.content.lower()
        )

    @pytest.mark.asyncio
    async def test_process_error_handling(self, pricing_agent, mock_product_repo):
        """Test error handling during processing"""
        # Make product repo raise an exception
        mock_product_repo.get_product_by_code.side_effect = Exception("Database error")

        message = Message(
            sender_role=AgentRole.GENERAL, content="Quote for office paper", metadata={}
        )

        response = await pricing_agent.process(message, context={})

        assert (
            "error" in response.content.lower()
            or "apologize" in response.content.lower()
        )


class TestQuoteFormatting:
    """Test quote response formatting"""

    def test_format_quote_response(self, pricing_agent):
        """Test formatting of quote response"""
        quote = {
            "quote_id": "QT20240115123456",
            "valid_until": "2024-02-15T12:34:56",
            "items": [
                {
                    "product_name": "Office Paper",
                    "quantity": 10,
                    "unit": "ream",
                    "unit_price": 25.00,
                    "item_total": 250.00,
                }
            ],
            "pricing_summary": {
                "subtotal": 250.00,
                "customer_discount": 25.00,
                "shipping_cost": 10.00,
                "tax_amount": 18.80,
                "total_amount": 253.80,
            },
            "delivery_preference": "standard",
            "customer_type": "corporate",
        }

        response = pricing_agent._format_quote_response(quote)

        assert "QT20240115123456" in response
        assert "Office Paper" in response
        assert "$253.80" in response
        assert "standard" in response.lower()


class TestPricingStrategies:
    """Test pricing strategy methods"""

    def test_pricing_strategies_structure(self, pricing_agent):
        """Test that pricing strategies have correct structure"""
        strategies = pricing_agent.pricing_strategies

        assert "cost_plus" in strategies
        assert "value_based" in strategies
        assert "competitive" in strategies
        assert "dynamic" in strategies
        assert "tiered" in strategies

        # Check tiered strategy has tiers
        tiered = strategies["tiered"]
        assert "tiers" in tiered
        assert len(tiered["tiers"]) >= 4

    def test_cost_components_structure(self, pricing_agent):
        """Test that cost components have correct structure"""
        components = pricing_agent.cost_components

        for category, breakdown in components.items():
            assert "raw_materials" in breakdown
            assert "manufacturing" in breakdown
            assert "logistics" in breakdown
            assert "overhead" in breakdown
            assert "profit_margin" in breakdown

            # Ensure components sum to approximately 1.0
            total = sum(breakdown.values())
            assert pytest.approx(total, rel=0.01) == 1.0


class TestPricingTools:
    """Test pricing tools functionality"""

    def test_pricing_tools_registered(self, pricing_agent):
        """Test that all pricing tools are registered"""
        expected_tools = [
            "calculate_base_price",
            "generate_detailed_quote",
            "analyze_profit_margin",
            "calculate_volume_discount",
            "compare_competitive_pricing",
            "optimize_pricing_strategy",
            "calculate_total_cost_ownership",
            "apply_promotional_pricing",
            "validate_pricing_compliance",
        ]

        for tool_name in expected_tools:
            assert tool_name in pricing_agent.tools
            assert "function" in pricing_agent.tools[tool_name]
            assert "description" in pricing_agent.tools[tool_name]


class TestEdgeCases:
    """Test edge cases and boundary conditions"""

    @pytest.mark.asyncio
    async def test_zero_quantity_quote(self, pricing_agent):
        """Test handling of zero quantity"""
        items = [{"product_code": "OFF-001", "quantity": 0}]

        # Should handle gracefully or raise appropriate error
        quote = await pricing_agent._generate_detailed_quote(items=items)
        assert quote is not None

    @pytest.mark.asyncio
    async def test_very_large_quantity(self, pricing_agent):
        """Test handling of very large quantities"""
        items = [{"product_code": "OFF-001", "quantity": 100000}]

        quote = await pricing_agent._generate_detailed_quote(items=items)
        assert quote is not None
        assert quote["pricing_summary"]["total_amount"] > 0

    def test_invalid_customer_type(self, pricing_agent):
        """Test handling of invalid customer type"""
        discount = pricing_agent._get_customer_discount("invalid_type", 500.00)
        assert discount == 0.0  # Should default to no discount

    def test_negative_subtotal(self, pricing_agent):
        """Test handling of negative subtotal"""
        discount = pricing_agent._get_customer_discount("corporate", -100.00)
        assert discount <= 0.0  # Should handle gracefully
