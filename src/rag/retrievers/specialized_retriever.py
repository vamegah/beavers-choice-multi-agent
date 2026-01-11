# src/rag/retrievers/specialized_retriever.py
import json
from typing import TYPE_CHECKING, Any, Dict, List, Optional

from src.config import get_logger

logger = get_logger(__name__)

from .hybrid_retriever import HybridRetriever

# Lazy import to avoid circular dependency
if TYPE_CHECKING:
    from src.rag.knowledge.product_knowledge import ProductKnowledgeBase


class ProductRetriever(HybridRetriever):
    """Specialized retriever for product information"""

    def __init__(
        self,
        vector_store,
        embedding_manager,
        product_kb: Optional["ProductKnowledgeBase"] = None,
    ):
        super().__init__(vector_store, embedding_manager)
        self.product_kb = product_kb

        # Product-specific configuration
        self.specification_fields = [
            "weight",
            "brightness",
            "opacity",
            "caliper",
            "gsm",
            "recycled_content",
            "color",
            "size",
            "finish",
        ]

    async def retrieve_by_specs(
        self,
        query: str,
        specifications: Dict[str, Any],
        filters: Dict[str, Any] = None,
        tolerance: float = 0.1,
    ) -> List[Dict[str, Any]]:
        """Retrieve products by specifications"""
        try:
            # First try product knowledge base
            if self.product_kb:
                kb_results = await self.product_kb.search_by_specifications(
                    specifications=specifications, tolerance=tolerance, filters=filters
                )

                if kb_results:
                    # Format results
                    formatted_results = []
                    for product in kb_results:
                        # Calculate match score
                        match_score = self._calculate_spec_match_score(
                            product.get("specifications", {}), specifications, tolerance
                        )

                        formatted_results.append(
                            {
                                **product,
                                "score": match_score,
                                "match_score": match_score,
                                "spec_matches": self._get_spec_matches(
                                    product.get("specifications", {}),
                                    specifications,
                                    tolerance,
                                ),
                                "source": "product_knowledge_base",
                            }
                        )

                    return formatted_results

            # Fallback to vector search
            return await super().retrieve(query, filters)

        except Exception as e:
            logger.error(f"Failed to retrieve by specs: {e}")
            return []

    def _calculate_spec_match_score(
        self,
        product_specs: Dict[str, Any],
        target_specs: Dict[str, Any],
        tolerance: float,
    ) -> float:
        """Calculate specification match score"""
        if not target_specs:
            return 0.0

        matches = 0
        total = 0

        for key, target_value in target_specs.items():
            if key in self.specification_fields:
                total += 1
                product_value = product_specs.get(key)

                if product_value is not None:
                    if isinstance(target_value, (int, float)) and isinstance(
                        product_value, (int, float)
                    ):
                        # Numeric comparison with tolerance
                        min_val = target_value * (1 - tolerance)
                        max_val = target_value * (1 + tolerance)
                        if min_val <= product_value <= max_val:
                            matches += 1
                    elif str(target_value).lower() == str(product_value).lower():
                        # String comparison
                        matches += 1

        return matches / total if total > 0 else 0.0

    def _get_spec_matches(
        self,
        product_specs: Dict[str, Any],
        target_specs: Dict[str, Any],
        tolerance: float,
    ) -> Dict[str, Dict[str, Any]]:
        """Get detailed specification matches"""
        matches = {}

        for key, target_value in target_specs.items():
            if key in self.specification_fields:
                product_value = product_specs.get(key)

                if product_value is not None:
                    if isinstance(target_value, (int, float)) and isinstance(
                        product_value, (int, float)
                    ):
                        within_tolerance = (
                            target_value * (1 - tolerance)
                            <= product_value
                            <= target_value * (1 + tolerance)
                        )
                        matches[key] = {
                            "target": target_value,
                            "actual": product_value,
                            "match": within_tolerance,
                            "difference": product_value - target_value,
                            "difference_percent": (
                                ((product_value - target_value) / target_value * 100)
                                if target_value != 0
                                else 0
                            ),
                        }
                    else:
                        matches[key] = {
                            "target": target_value,
                            "actual": product_value,
                            "match": str(target_value).lower()
                            == str(product_value).lower(),
                        }

        return matches


# Alias for backwards compatibility
SpecializedRetriever = ProductRetriever
