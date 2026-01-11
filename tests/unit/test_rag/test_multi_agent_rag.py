# tests/unit/test_rag/test_multi_agent_rag.py
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from src.rag.core.multi_agent_rag import MultiAgentRAG
from src.rag.retrievers.document_retriever import DocumentRetriever


class TestMultiAgentRAG:
    """Test multi-agent RAG functionality"""

    @pytest.fixture
    def multi_agent_rag(self):
        """Create multi-agent RAG with mocked retrievers"""
        with patch("src.rag.core.multi_agent_rag.DocumentRetriever") as mock_retriever:
            # Create mock retrievers for different domains
            mock_product_retriever = AsyncMock()
            mock_product_retriever.retrieve.return_value = [
                {"content": "A4 paper specifications", "score": 0.95},
                {"content": "Paper weight options", "score": 0.88},
            ]

            mock_pricing_retriever = AsyncMock()
            mock_pricing_retriever.retrieve.return_value = [
                {"content": "Volume discount pricing", "score": 0.92},
                {"content": "Rush order fees", "score": 0.85},
            ]

            mock_logistics_retriever = AsyncMock()
            mock_logistics_retriever.retrieve.return_value = [
                {"content": "Standard delivery 3-5 days", "score": 0.90},
                {"content": "Express shipping options", "score": 0.87},
            ]

            rag = MultiAgentRAG()
            rag.retrievers = {
                "product": mock_product_retriever,
                "pricing": mock_pricing_retriever,
                "logistics": mock_logistics_retriever,
            }

            # Mock synthesizer
            rag.synthesizer = AsyncMock()
            rag.synthesizer.synthesize_product_info.return_value = {
                "name": "A4 Premium Paper",
                "specifications": ["80gsm", "Bright white"],
                "pricing": {"per_sheet": 0.05, "volume_discount": True},
                "delivery": {"standard": "3-5 days", "express": "1-2 days"},
            }

            return rag

    @pytest.mark.asyncio
    async def test_retrieve_product_info(self, multi_agent_rag):
        """Test retrieving product information from multiple sources"""
        result = await multi_agent_rag.retrieve_product_info("A4 paper", "premium")

        # Verify all retrievers were called
        multi_agent_rag.retrievers["product"].retrieve.assert_called_once()
        multi_agent_rag.retrievers["pricing"].retrieve.assert_called_once()

        # Verify synthesizer was called
        multi_agent_rag.synthesizer.synthesize_product_info.assert_called_once()

        # Verify result structure
        assert "name" in result
        assert "specifications" in result
        assert "pricing" in result
        assert "delivery" in result

    @pytest.mark.asyncio
    async def test_complex_judgment(self, multi_agent_rag):
        """Test making complex judgments"""
        # Mock query decomposition
        multi_agent_rag._decompose_query = AsyncMock()
        multi_agent_rag._decompose_query.return_value = [
            ("pricing for A4 paper", "pricing"),
            ("delivery options", "logistics"),
            ("paper specifications", "product"),
        ]

        # Mock synthesizer for complex judgment (must be AsyncMock)
        multi_agent_rag.synthesizer.make_complex_judgment = AsyncMock()
        multi_agent_rag.synthesizer.make_complex_judgment.return_value = {
            "recommendation": "A4 Premium with volume discount",
            "confidence": 0.85,
            "reasoning": "Based on price, quality, and delivery time",
            "sources": ["product_db", "pricing_db", "logistics_db"],
        }

        context = {"customer_tier": "gold", "order_quantity": 5000, "urgency": "high"}

        judgment = await multi_agent_rag.complex_judgment(
            "What's the best A4 paper option for a rush order with 5000 sheets?",
            context,
        )

        assert "recommendation" in judgment
        assert "confidence" in judgment
        assert judgment["confidence"] >= 0.5
        assert "reasoning" in judgment

    @pytest.mark.asyncio
    async def test_query_decomposition(self, multi_agent_rag):
        """Test query decomposition"""
        query = "I need pricing for 5000 A4 sheets with express delivery and recycled content"

        decompositions = await multi_agent_rag._decompose_query(query)

        assert len(decompositions) > 0
        # Should identify multiple aspects
        assert any("pricing" in str(d) for d in decompositions)
        assert any("logistics" in str(d) for d in decompositions)

    @pytest.mark.asyncio
    async def test_parallel_retrieval(self, multi_agent_rag):
        """Test parallel retrieval from multiple sources"""
        # The fixture already sets up mocked retrievers which are called in parallel
        # Just verify the method completes and synthesizer is used
        result = await multi_agent_rag.retrieve_product_info("test_product", "premium")

        # Verify all retrievers were called (they're already mocked in fixture)
        assert multi_agent_rag.retrievers["product"].retrieve.called
        assert multi_agent_rag.retrievers["pricing"].retrieve.called

        # Verify synthesizer was called
        assert multi_agent_rag.synthesizer.synthesize_product_info.called

        # Verify result structure
        assert "name" in result
        assert "specifications" in result

    @pytest.mark.asyncio
    async def test_retrieval_failure_handling(self, multi_agent_rag):
        """Test handling of retrieval failures"""
        # Make one retriever fail
        multi_agent_rag.retrievers["pricing"].retrieve.side_effect = Exception(
            "DB error"
        )

        # Mock asyncio.gather to return exceptions
        with patch("asyncio.gather") as mock_gather:
            mock_gather.return_value = [
                [{"content": "Product info", "score": 0.9}],
                Exception("DB error"),  # Pricing retrieval failed
                [{"content": "Delivery info", "score": 0.85}],
            ]

            # Mock synthesizer to handle partial results
            multi_agent_rag.synthesizer.synthesize_product_info.return_value = {
                "partial": True,
                "available_data": ["product", "logistics"],
            }

            result = await multi_agent_rag.retrieve_product_info("test", "test")

            # Should handle errors gracefully - check for either partial flag or synthesizer result
            assert result is not None
            assert "name" in result or "partial" in result
