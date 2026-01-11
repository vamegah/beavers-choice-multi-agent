# src/agents/tools/rag_tools.py
import asyncio
import json
from datetime import datetime
from enum import Enum
from typing import Any, Dict, List, Optional, Union

from src.config.logging import get_logger
from src.core.exceptions import ValidationError
from src.rag.core.multi_agent_rag import MultiAgentRAG
from src.rag.retrievers.document_retriever import DocumentRetriever
from src.rag.retrievers.hybrid_retriever import HybridRetriever
from src.rag.retrievers.vector_retriever import VectorRetriever
from src.rag.store.index_manager import IndexManager
from src.rag.store.vector_store import BaseVectorStore

logger = get_logger(__name__)


class RetrievalMethod(str, Enum):
    VECTOR = "vector"
    KEYWORD = "keyword"
    HYBRID = "hybrid"
    SEMANTIC = "semantic"


class RAGTools:
    """Comprehensive RAG (Retrieval-Augmented Generation) tools for agents"""

    def __init__(
        self,
        rag_system: MultiAgentRAG = None,
        default_collection: str = "general_knowledge",
    ):
        self.rag_system = rag_system or MultiAgentRAG()
        self.default_collection = default_collection

        # Initialize retrievers
        self.retrievers: Dict[str, DocumentRetriever] = {}
        self.vector_retriever = VectorRetriever()
        self.hybrid_retriever = HybridRetriever()

        # Cache for frequent queries
        self._query_cache: Dict[str, Dict[str, Any]] = {}
        self._cache_max_size = 1000

        # Query performance tracking
        self._query_metrics: List[Dict[str, Any]] = []
        self._max_metrics = 1000

        # Initialize collections
        self._initialize_collections()

    def _initialize_collections(self):
        """Initialize RAG collections"""
        self.collections = {
            "product_knowledge": {
                "description": "Product specifications, features, and applications",
                "retriever": DocumentRetriever(collection_name="products"),
                "chunk_size": 500,
                "similarity_threshold": 0.7,
            },
            "customer_support": {
                "description": "FAQ, troubleshooting guides, and support articles",
                "retriever": DocumentRetriever(collection_name="support"),
                "chunk_size": 400,
                "similarity_threshold": 0.75,
            },
            "company_policies": {
                "description": "Company policies, procedures, and guidelines",
                "retriever": DocumentRetriever(collection_name="policies"),
                "chunk_size": 300,
                "similarity_threshold": 0.8,
            },
            "sales_materials": {
                "description": "Sales scripts, pitch decks, and marketing materials",
                "retriever": DocumentRetriever(collection_name="sales"),
                "chunk_size": 600,
                "similarity_threshold": 0.65,
            },
            "industry_standards": {
                "description": "Industry standards, regulations, and certifications",
                "retriever": DocumentRetriever(collection_name="standards"),
                "chunk_size": 800,
                "similarity_threshold": 0.85,
            },
        }

    async def retrieve_information(
        self,
        query: str,
        collection: str = None,
        method: RetrievalMethod = RetrievalMethod.HYBRID,
        top_k: int = 5,
        filters: Dict[str, Any] = None,
        use_cache: bool = True,
    ) -> List[Dict[str, Any]]:
        """Retrieve information using RAG system"""
        try:
            start_time = datetime.now()

            # Check cache
            cache_key = self._generate_cache_key(query, collection, method, filters)
            if use_cache and cache_key in self._query_cache:
                logger.debug(f"Returning cached results for query: {query[:50]}...")
                cached_result = self._query_cache[cache_key]
                return cached_result.get("results", [])

            # Determine collection
            collection_name = collection or self.default_collection
            collection_config = self.collections.get(collection_name)

            if not collection_config:
                raise ValidationError(f"Unknown collection: {collection_name}")

            # Select retriever based on method
            if method == RetrievalMethod.VECTOR:
                retriever = self.vector_retriever
            elif method == RetrievalMethod.KEYWORD:
                retriever = collection_config["retriever"]
            elif method == RetrievalMethod.HYBRID:
                retriever = self.hybrid_retriever
            elif method == RetrievalMethod.SEMANTIC:
                # Use multi-agent RAG for semantic search
                results = await self.rag_system.retrieve(
                    query=query,
                    collections=[collection_name],
                    top_k=top_k,
                    filters=filters,
                )
                retrieval_time = (datetime.now() - start_time).total_seconds()
                self._record_query_metric(
                    query, collection_name, method, len(results), retrieval_time, True
                )

                # Cache results
                if use_cache:
                    self._query_cache[cache_key] = {
                        "results": results,
                        "timestamp": datetime.now().isoformat(),
                    }

                return results
            else:
                retriever = collection_config["retriever"]

            # Execute retrieval
            results = await retriever.retrieve(
                query=query,
                collection_name=collection_name,
                top_k=top_k,
                filters=filters,
                similarity_threshold=collection_config["similarity_threshold"],
            )

            # Filter and format results
            filtered_results = []
            for result in results:
                score = result.get("score", 0)
                if score >= collection_config["similarity_threshold"]:
                    filtered_results.append(
                        {
                            "content": result.get("content", ""),
                            "metadata": result.get("metadata", {}),
                            "score": score,
                            "source": result.get("source", collection_name),
                            "collection": collection_name,
                        }
                    )

            retrieval_time = (datetime.now() - start_time).total_seconds()

            # Record metrics
            self._record_query_metric(
                query,
                collection_name,
                method,
                len(filtered_results),
                retrieval_time,
                True,
            )

            # Cache results
            if use_cache:
                self._query_cache[cache_key] = {
                    "results": filtered_results,
                    "timestamp": datetime.now().isoformat(),
                }

                # Clean cache if too large
                if len(self._query_cache) > self._cache_max_size:
                    self._clean_cache()

            return filtered_results

        except Exception as e:
            logger.error(f"RAG retrieval failed for query '{query}': {e}")
            self._record_query_metric(
                query, collection or "unknown", method, 0, 0, False
            )
            return []

    async def multi_collection_retrieval(
        self,
        query: str,
        collections: List[str],
        method: RetrievalMethod = RetrievalMethod.HYBRID,
        top_k_per_collection: int = 3,
    ) -> Dict[str, Any]:
        """Retrieve from multiple collections simultaneously"""
        try:
            tasks = []

            for collection in collections:
                task = self.retrieve_information(
                    query=query,
                    collection=collection,
                    method=method,
                    top_k=top_k_per_collection,
                    use_cache=True,
                )
                tasks.append(task)

            # Execute all retrievals in parallel
            results_list = await asyncio.gather(*tasks, return_exceptions=True)

            # Combine and rank results
            all_results = []
            collection_results = {}

            for i, collection in enumerate(collections):
                collection_result = results_list[i]

                if isinstance(collection_result, Exception):
                    logger.error(
                        f"Retrieval failed for collection {collection}: {collection_result}"
                    )
                    collection_results[collection] = []
                    continue

                collection_results[collection] = collection_result

                # Add collection tag to each result
                for result in collection_result:
                    result["collection"] = collection
                    all_results.append(result)

            # Rank all results by score
            all_results.sort(key=lambda x: x.get("score", 0), reverse=True)
            top_results = all_results[: top_k_per_collection * len(collections)]

            return {
                "query": query,
                "collections_searched": collections,
                "total_results": len(all_results),
                "top_results": top_results,
                "collection_breakdown": {
                    collection: len(results)
                    for collection, results in collection_results.items()
                },
            }

        except Exception as e:
            logger.error(f"Multi-collection retrieval failed: {e}")
            return {
                "query": query,
                "error": str(e),
                "collections_searched": collections,
                "total_results": 0,
                "top_results": [],
            }

    async def answer_question(
        self,
        question: str,
        context_collections: List[str] = None,
        include_sources: bool = True,
        max_tokens: int = 500,
    ) -> Dict[str, Any]:
        """Answer question using RAG with source citation"""
        try:
            # Retrieve relevant information
            if context_collections:
                retrieval_result = await self.multi_collection_retrieval(
                    query=question,
                    collections=context_collections,
                    method=RetrievalMethod.HYBRID,
                    top_k_per_collection=3,
                )
                retrieved_docs = retrieval_result.get("top_results", [])
            else:
                retrieved_docs = await self.retrieve_information(
                    query=question, method=RetrievalMethod.HYBRID, top_k=10
                )

            if not retrieved_docs:
                return {
                    "answer": "I couldn't find relevant information to answer your question.",
                    "sources": [],
                    "confidence": 0.0,
                    "retrieved_docs": 0,
                }

            # Format context for LLM
            context_text = self._format_context_for_llm(retrieved_docs)

            # Generate answer using LLM (simplified - in production, use actual LLM)
            answer = await self._generate_answer_with_context(
                question, context_text, max_tokens
            )

            # Extract sources
            sources = []
            if include_sources:
                sources = [
                    {
                        "content": doc.get("content", "")[:200] + "...",
                        "score": doc.get("score", 0),
                        "collection": doc.get("collection", "unknown"),
                        "metadata": doc.get("metadata", {}),
                    }
                    for doc in retrieved_docs[:3]  # Top 3 sources
                ]

            # Calculate confidence based on source scores
            if retrieved_docs:
                avg_score = sum(
                    doc.get("score", 0) for doc in retrieved_docs[:3]
                ) / min(3, len(retrieved_docs))
                confidence = min(avg_score * 1.5, 1.0)  # Scale to 0-1
            else:
                confidence = 0.0

            return {
                "answer": answer,
                "sources": sources,
                "confidence": round(confidence, 2),
                "retrieved_docs": len(retrieved_docs),
                "context_collections": context_collections or [self.default_collection],
            }

        except Exception as e:
            logger.error(f"Failed to answer question '{question}': {e}")
            return {
                "answer": f"I encountered an error while processing your question: {str(e)}",
                "sources": [],
                "confidence": 0.0,
                "error": str(e),
            }

    async def semantic_search(
        self,
        query: str,
        collection: str = None,
        semantic_weight: float = 0.7,
        keyword_weight: float = 0.3,
    ) -> List[Dict[str, Any]]:
        """Perform semantic search with configurable weights"""
        try:
            # Get vector search results
            vector_results = await self.vector_retriever.semantic_search(
                query=query,
                collection_name=collection or self.default_collection,
                top_k=10,
            )

            # Get keyword search results
            keyword_results = await self.retrieve_information(
                query=query,
                collection=collection,
                method=RetrievalMethod.KEYWORD,
                top_k=10,
            )

            # Combine and re-rank
            combined_results = self._combine_and_rerank(
                vector_results, keyword_results, semantic_weight, keyword_weight
            )

            return combined_results[:10]  # Return top 10

        except Exception as e:
            logger.error(f"Semantic search failed: {e}")
            return []

    async def document_similarity(
        self, document1: str, document2: str, collection: str = None
    ) -> Dict[str, Any]:
        """Calculate similarity between two documents"""
        try:
            # Get embeddings for both documents
            embedding1 = await self.vector_retriever.get_embedding(document1)
            embedding2 = await self.vector_retriever.get_embedding(document2)

            # Calculate cosine similarity
            similarity = self._cosine_similarity(embedding1, embedding2)

            # Classify similarity level
            if similarity >= 0.9:
                level = "Very High"
            elif similarity >= 0.7:
                level = "High"
            elif similarity >= 0.5:
                level = "Moderate"
            elif similarity >= 0.3:
                level = "Low"
            else:
                level = "Very Low"

            return {
                "similarity_score": round(similarity, 3),
                "similarity_level": level,
                "document1_length": len(document1),
                "document2_length": len(document2),
                "collection": collection or self.default_collection,
            }

        except Exception as e:
            logger.error(f"Document similarity calculation failed: {e}")
            return {
                "similarity_score": 0.0,
                "similarity_level": "Error",
                "error": str(e),
            }

    async def find_related_documents(
        self, document: str, collection: str, top_k: int = 5
    ) -> List[Dict[str, Any]]:
        """Find documents related to the given document"""
        try:
            # Use the document as a query
            related = await self.retrieve_information(
                query=document,
                collection=collection,
                method=RetrievalMethod.SEMANTIC,
                top_k=top_k + 1,  # +1 because the document itself might be in the index
            )

            # Filter out exact matches (if the document is in the index)
            filtered_related = [
                doc
                for doc in related
                if self._jaccard_similarity(document, doc.get("content", "")) < 0.9
            ]

            return filtered_related[:top_k]

        except Exception as e:
            logger.error(f"Failed to find related documents: {e}")
            return []

    async def update_knowledge_base(
        self,
        documents: List[Dict[str, Any]],
        collection: str = None,
        chunk_size: int = None,
    ):
        """Update knowledge base with new documents"""
        try:
            collection_name = collection or self.default_collection
            collection_config = self.collections.get(collection_name)

            if not collection_config:
                raise ValidationError(f"Unknown collection: {collection_name}")

            chunk_size = chunk_size or collection_config["chunk_size"]

            # Process each document
            processed_count = 0
            for doc in documents:
                content = doc.get("content", "")
                metadata = doc.get("metadata", {})

                # Chunk the document
                chunks = self._chunk_text(content, chunk_size)

                # Add each chunk to the knowledge base
                for i, chunk in enumerate(chunks):
                    chunk_metadata = {
                        **metadata,
                        "chunk_index": i,
                        "total_chunks": len(chunks),
                        "original_length": len(content),
                        "added_at": datetime.now().isoformat(),
                    }

                    await self.rag_system.add_document(
                        content=chunk,
                        metadata=chunk_metadata,
                        collection=collection_name,
                    )

                processed_count += 1

            # Refresh index
            await self.rag_system.refresh_index(collection_name)

            return {
                "success": True,
                "processed_documents": processed_count,
                "total_chunks": sum(
                    len(self._chunk_text(d.get("content", ""), chunk_size))
                    for d in documents
                ),
                "collection": collection_name,
                "timestamp": datetime.now().isoformat(),
            }

        except Exception as e:
            logger.error(f"Failed to update knowledge base: {e}")
            return {"success": False, "error": str(e), "processed_documents": 0}

    def _generate_cache_key(
        self,
        query: str,
        collection: str,
        method: RetrievalMethod,
        filters: Dict[str, Any],
    ) -> str:
        """Generate cache key for query"""
        key_parts = [query.lower().strip(), collection or "default", method.value]

        if filters:
            # Sort filters for consistent keys
            sorted_filters = json.dumps(filters, sort_keys=True)
            key_parts.append(sorted_filters)

        return hash("|".join(key_parts))

    def _record_query_metric(
        self,
        query: str,
        collection: str,
        method: RetrievalMethod,
        result_count: int,
        duration: float,
        success: bool,
    ):
        """Record query performance metric"""
        metric = {
            "query": query[:100],  # Store only first 100 chars
            "collection": collection,
            "method": method.value,
            "result_count": result_count,
            "duration_ms": round(duration * 1000, 2),
            "success": success,
            "timestamp": datetime.now().isoformat(),
        }

        self._query_metrics.append(metric)

        # Keep only recent metrics
        if len(self._query_metrics) > self._max_metrics:
            self._query_metrics = self._query_metrics[-self._max_metrics :]

    def _clean_cache(self):
        """Clean cache by removing oldest entries"""
        if len(self._query_cache) > self._cache_max_size:
            # Remove 10% of oldest entries
            entries_to_remove = self._cache_max_size // 10

            # Sort by timestamp (oldest first)
            sorted_entries = sorted(
                self._query_cache.items(), key=lambda x: x[1].get("timestamp", "")
            )

            for key, _ in sorted_entries[:entries_to_remove]:
                del self._query_cache[key]

    def _format_context_for_llm(self, documents: List[Dict[str, Any]]) -> str:
        """Format retrieved documents for LLM context"""
        context_parts = ["Relevant Information:"]

        for i, doc in enumerate(documents, 1):
            content = doc.get("content", "").strip()
            metadata = doc.get("metadata", {})
            score = doc.get("score", 0)
            source = metadata.get("source", "Unknown")

            context_parts.append(f"\n[Source {i}] (Relevance: {score:.2f})")
            context_parts.append(f"From: {source}")

            if "title" in metadata:
                context_parts.append(f"Title: {metadata['title']}")

            context_parts.append(
                f"Content: {content[:500]}{'...' if len(content) > 500 else ''}"
            )

        return "\n".join(context_parts)

    async def _generate_answer_with_context(
        self, question: str, context: str, max_tokens: int
    ) -> str:
        """Generate answer using LLM with context"""
        # This is a simplified version. In production, use actual LLM API
        prompt = f"""Based on the following information, answer the question.

Context:
{context}

Question: {question}

Provide a clear, concise answer based only on the information provided.
If the information doesn't contain the answer, say so."""

        # Simulated LLM response
        # In reality, this would call an LLM API
        return f"Based on the retrieved information: This is a simulated answer to '{question}'. In production, this would be generated by an LLM."

    def _combine_and_rerank(
        self,
        vector_results: List[Dict[str, Any]],
        keyword_results: List[Dict[str, Any]],
        vector_weight: float,
        keyword_weight: float,
    ) -> List[Dict[str, Any]]:
        """Combine and re-rank results from different methods"""
        # Create a map of content to scores
        scored_docs = {}

        # Add vector results
        for i, doc in enumerate(vector_results):
            content = doc.get("content", "")
            if content not in scored_docs:
                scored_docs[content] = {
                    "content": content,
                    "metadata": doc.get("metadata", {}),
                    "scores": {
                        "vector": doc.get("score", 0) * vector_weight,
                        "keyword": 0,
                    },
                    "source": doc.get("source", "vector"),
                }
            else:
                scored_docs[content]["scores"]["vector"] = (
                    doc.get("score", 0) * vector_weight
                )

        # Add keyword results
        for i, doc in enumerate(keyword_results):
            content = doc.get("content", "")
            if content not in scored_docs:
                scored_docs[content] = {
                    "content": content,
                    "metadata": doc.get("metadata", {}),
                    "scores": {
                        "vector": 0,
                        "keyword": doc.get("score", 0) * keyword_weight,
                    },
                    "source": doc.get("source", "keyword"),
                }
            else:
                scored_docs[content]["scores"]["keyword"] = (
                    doc.get("score", 0) * keyword_weight
                )

        # Calculate combined scores and prepare results
        combined_results = []
        for content, doc_info in scored_docs.items():
            combined_score = (
                doc_info["scores"]["vector"] + doc_info["scores"]["keyword"]
            )

            combined_results.append(
                {
                    "content": content,
                    "metadata": doc_info["metadata"],
                    "score": combined_score,
                    "vector_score": (
                        doc_info["scores"]["vector"] / vector_weight
                        if vector_weight > 0
                        else 0
                    ),
                    "keyword_score": (
                        doc_info["scores"]["keyword"] / keyword_weight
                        if keyword_weight > 0
                        else 0
                    ),
                    "source": doc_info["source"],
                }
            )

        # Sort by combined score
        combined_results.sort(key=lambda x: x["score"], reverse=True)

        return combined_results

    def _cosine_similarity(self, vec1: List[float], vec2: List[float]) -> float:
        """Calculate cosine similarity between two vectors"""
        if not vec1 or not vec2 or len(vec1) != len(vec2):
            return 0.0

        dot_product = sum(a * b for a, b in zip(vec1, vec2))
        norm1 = sum(a * a for a in vec1) ** 0.5
        norm2 = sum(b * b for b in vec2) ** 0.5

        if norm1 == 0 or norm2 == 0:
            return 0.0

        return dot_product / (norm1 * norm2)

    def _jaccard_similarity(self, text1: str, text2: str) -> float:
        """Calculate Jaccard similarity between two texts"""
        if not text1 or not text2:
            return 0.0

        set1 = set(text1.lower().split())
        set2 = set(text2.lower().split())

        intersection = len(set1.intersection(set2))
        union = len(set1.union(set2))

        if union == 0:
            return 0.0

        return intersection / union

    def _chunk_text(self, text: str, chunk_size: int) -> List[str]:
        """Chunk text into smaller pieces"""
        if not text:
            return []

        words = text.split()
        chunks = []

        for i in range(0, len(words), chunk_size):
            chunk = " ".join(words[i : i + chunk_size])
            chunks.append(chunk)

        return chunks

    def get_performance_metrics(self) -> Dict[str, Any]:
        """Get RAG performance metrics"""
        if not self._query_metrics:
            return {"total_queries": 0}

        total_queries = len(self._query_metrics)
        successful_queries = sum(1 for m in self._query_metrics if m["success"])

        # Calculate average metrics
        avg_duration = (
            sum(m["duration_ms"] for m in self._query_metrics) / total_queries
        )
        avg_results = (
            sum(m["result_count"] for m in self._query_metrics) / total_queries
        )

        # Method distribution
        method_counts = {}
        for m in self._query_metrics:
            method = m["method"]
            method_counts[method] = method_counts.get(method, 0) + 1

        # Collection distribution
        collection_counts = {}
        for m in self._query_metrics:
            collection = m["collection"]
            collection_counts[collection] = collection_counts.get(collection, 0) + 1

        return {
            "total_queries": total_queries,
            "success_rate": (
                successful_queries / total_queries if total_queries > 0 else 0
            ),
            "average_duration_ms": round(avg_duration, 2),
            "average_results": round(avg_results, 2),
            "method_distribution": method_counts,
            "collection_distribution": collection_counts,
            "cache_size": len(self._query_cache),
            "recent_queries": self._query_metrics[-10:] if self._query_metrics else [],
        }

    async def health_check(self) -> Dict[str, Any]:
        """Perform health check on RAG system"""
        try:
            # Test basic retrieval
            test_query = "test health check"
            test_results = await self.retrieve_information(
                query=test_query,
                method=RetrievalMethod.KEYWORD,
                top_k=1,
                use_cache=False,
            )

            # Check collections
            collection_status = {}
            for name, config in self.collections.items():
                try:
                    retriever = config["retriever"]
                    # Simple test query
                    _ = await retriever.retrieve(
                        query="test", collection_name=name, top_k=1
                    )
                    collection_status[name] = "healthy"
                except Exception as e:
                    collection_status[name] = f"unhealthy: {str(e)}"

            return {
                "status": "healthy" if test_results is not None else "unhealthy",
                "test_query_results": len(test_results) if test_results else 0,
                "collections": collection_status,
                "cache_size": len(self._query_cache),
                "metrics_count": len(self._query_metrics),
                "timestamp": datetime.now().isoformat(),
            }

        except Exception as e:
            return {
                "status": "unhealthy",
                "error": str(e),
                "timestamp": datetime.now().isoformat(),
            }
