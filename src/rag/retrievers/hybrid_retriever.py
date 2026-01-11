# src/rag/retrievers/hybrid_retriever.py
import asyncio
from collections import defaultdict
from typing import Any, Dict, List, Optional, Tuple

# Lazy import to avoid circular dependency
# from src.rag.retrievers.specialized_retriever import ProductRetriever as SpecializedRetriever
from src.core.exceptions import RetrievalError
from src.rag.retrievers.vector_retriever import VectorRetriever


class HybridRetriever:
    """Combines multiple retrieval methods for better results"""

    def __init__(
        self,
        collection_name: str = "default",
        methods: List[str] = None,
        weights: Dict[str, float] = None,
    ):
        self.collection_name = collection_name
        self.methods = methods or ["vector", "keyword", "metadata"]
        self.weights = weights or {"vector": 0.6, "keyword": 0.3, "metadata": 0.1}

        # Initialize retrievers
        self.vector_retriever = VectorRetriever(collection_name)
        self.specialized_retriever = None  # Lazy initialization
        self.initialized = False

    async def initialize(self):
        """Initialize all retrievers"""
        if not self.initialized:
            # Lazy import to avoid circular dependency
            from src.rag.retrievers.specialized_retriever import (
                ProductRetriever as SpecializedRetriever,
            )
            from src.rag.store.embedding_manager import EmbeddingManager
            from src.rag.store.vector_store import VectorStoreFactory

            await self.vector_retriever.initialize()

            # Create required dependencies for ProductRetriever
            vector_store = VectorStoreFactory.create_vector_store()
            embedding_manager = EmbeddingManager()

            # Initialize SpecializedRetriever with correct parameters
            self.specialized_retriever = SpecializedRetriever(
                vector_store, embedding_manager
            )
            await self.specialized_retriever.initialize()
            self.initialized = True

    async def hybrid_retrieve(
        self,
        query: str,
        collection_name: Optional[str] = None,
        top_k: int = 5,
        methods: Optional[List[str]] = None,
        filters: Optional[Dict[str, Any]] = None,
    ) -> List[Dict[str, Any]]:
        """Retrieve using multiple methods and combine results"""
        try:
            if not self.initialized:
                await self.initialize()

            collection = collection_name or self.collection_name
            methods = methods or self.methods

            # Run retrievers in parallel
            retrieval_tasks = []

            if "vector" in methods:
                retrieval_tasks.append(
                    self.vector_retriever.retrieve(
                        query, collection, top_k * 2, filters
                    )
                )

            if "keyword" in methods:
                retrieval_tasks.append(
                    self.specialized_retriever.keyword_retrieve(
                        query, collection, top_k * 2, filters
                    )
                )

            if "metadata" in methods and filters:
                retrieval_tasks.append(
                    self.specialized_retriever.metadata_retrieve(
                        filters, collection, top_k
                    )
                )

            # Execute all retrievers
            results_list = await asyncio.gather(
                *retrieval_tasks, return_exceptions=True
            )

            # Combine and score results
            combined_results = self._combine_results(results_list, methods, query)

            # Sort by combined score
            combined_results.sort(
                key=lambda x: x.get("combined_score", 0), reverse=True
            )

            # Deduplicate
            deduplicated = self._deduplicate_results(combined_results)

            return deduplicated[:top_k]

        except Exception as e:
            raise RetrievalError(f"Hybrid retrieval failed: {e}")

    def _combine_results(
        self, results_list: List[List[Dict[str, Any]]], methods: List[str], query: str
    ) -> List[Dict[str, Any]]:
        """Combine results from different retrievers"""
        # Create a map of document_id to results
        doc_map = defaultdict(lambda: {"scores": {}, "doc": None})

        # Process each method's results
        for method, results in zip(methods, results_list):
            if isinstance(results, Exception):
                continue

            weight = self.weights.get(method, 0.1)

            for i, result in enumerate(results):
                doc_id = result.get("document_id")
                if not doc_id:
                    continue

                # Normalize position score (higher rank = higher score)
                position_score = 1.0 - (i / max(len(results), 1))

                # Combine with original score if available
                original_score = result.get("score", 0.5)
                method_score = (original_score + position_score) / 2
                weighted_score = method_score * weight

                doc_map[doc_id]["scores"][method] = weighted_score
                doc_map[doc_id]["doc"] = result

        # Calculate combined scores
        combined_results = []
        for doc_id, data in doc_map.items():
            doc = data["doc"]
            scores = data["scores"]

            # Calculate combined score
            combined_score = sum(scores.values())

            # Update document with combined score
            doc["combined_score"] = combined_score
            doc["method_scores"] = scores

            combined_results.append(doc)

        return combined_results

    def _deduplicate_results(
        self, results: List[Dict[str, Any]]
    ) -> List[Dict[str, Any]]:
        """Remove duplicate results"""
        seen_texts = set()
        deduplicated = []

        for result in results:
            text = result.get("text", "")
            text_hash = hash(text[:100])  # Hash first 100 chars

            if text_hash not in seen_texts:
                seen_texts.add(text_hash)
                deduplicated.append(result)

        return deduplicated

    async def add_documents(
        self, collection_name: str, documents: List[Dict[str, Any]]
    ):
        """Add documents to all retrievers"""
        try:
            if not self.initialized:
                await self.initialize()

            # Add to vector retriever
            await self.vector_retriever.add_documents(collection_name, documents)

            # Add to specialized retriever
            await self.specialized_retriever.add_documents(collection_name, documents)

        except Exception as e:
            raise RetrievalError(f"Failed to add documents: {e}")

    async def close(self):
        """Cleanup resources"""
        await self.vector_retriever.close()
        await self.specialized_retriever.close()
        self.initialized = False
        print("Hybrid retriever closed")
