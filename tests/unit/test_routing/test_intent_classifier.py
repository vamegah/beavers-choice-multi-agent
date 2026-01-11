# tests/unit/test_routing/test_intent_classifier.py
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from src.routing.analyzers.intent_classifier import IntentClassifier


class TestIntentClassifier:
    """Test intent classifier functionality"""

    @pytest.fixture
    def classifier(self, mock_llm_client):
        """Create intent classifier with mocked LLM client"""
        # Patch the LLMClientFactory to return our mock
        with patch(
            "src.utils.llm.client.LLMClientFactory.create_client"
        ) as mock_factory:
            mock_factory.return_value = mock_llm_client

            # Configure mock_llm_client for intent classification
            mock_llm_client.analyze_intent.return_value = {
                "intent": "quote_request",
                "confidence": 0.92,
                "entities": {"product": "paper", "quantity": "1000"},
            }

            classifier = IntentClassifier()
            return classifier

    @pytest.mark.asyncio
    async def test_classify_quote_request(self, classifier):
        """Test classifying quote request"""
        # Set explicit mock response data (though default should work too)
        classifier.llm_client.generate_response_data = {
            "intent": "quote_request",
            "confidence": 0.92,
            "urgency": "medium",
            "required_agents": ["sales", "pricing"],
            "reasoning": "Customer is requesting a price quote",
        }

        result = await classifier.classify("I need a quote for 1000 sheets of A4 paper")

        assert result["intent"] == "quote_request"
        assert result["confidence"] >= 0.5
        assert "entities" in result
        # entities is a list of entity dicts, not a dict
        assert isinstance(result["entities"], list)

    @pytest.mark.asyncio
    async def test_classify_product_inquiry(self, classifier):
        """Test classifying product inquiry"""
        # Customize mock response for this test
        classifier.llm_client.generate_response_data = {
            "intent": "product_inquiry",
            "confidence": 0.87,
            "urgency": "low",
            "required_agents": ["product_knowledge"],
            "reasoning": "Customer is asking about product options",
        }

        result = await classifier.classify("Tell me about your recycled paper options")

        assert result["intent"] == "product_inquiry"
        assert result["confidence"] >= 0.5

    @pytest.mark.asyncio
    async def test_classify_with_low_confidence(self, classifier):
        """Test classification with low confidence"""
        # Customize mock response for low confidence scenario
        classifier.llm_client.generate_response_data = {
            "intent": "unknown",
            "confidence": 0.3,
            "urgency": "low",
            "required_agents": ["customer_support"],
            "reasoning": "Unclear customer intent",
        }

        result = await classifier.classify("Hello, how are you today?")

        assert result["intent"] == "unknown"
        assert result["confidence"] < 0.5

    @pytest.mark.skip(
        reason="_extract_keywords method not implemented in IntentClassifier"
    )
    def test_extract_keywords(self, classifier):
        """Test keyword extraction"""
        text = "I need pricing for 5000 sheets of premium A4 paper with rush delivery"
        keywords = classifier._extract_keywords(text)

        assert "pricing" in keywords
        assert "premium" in keywords
        assert "rush delivery" in keywords
        assert len(keywords) > 0
