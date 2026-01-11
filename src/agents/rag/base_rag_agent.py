# src/agents/rag/base_rag_agent.py
import asyncio
import json
import logging
from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional, Tuple

from src.agents.base.rag_agent import RagAgent
from src.config.logging import get_logger
from src.core.schemas import Message
from src.rag.core.multi_agent_rag import MultiAgentRAG
from src.rag.retrievers.hybrid_retriever import HybridRetriever
from src.rag.store.embedding_manager import EmbeddingManager
from src.rag.store.vector_store import BaseVectorStore
from src.rag.utils.query_rewriter import QueryExpander, QueryRewriter
from src.utils.llm.prompt_templates import AgentRole

logger = get_logger(__name__)


class BaseRAGAgent(RagAgent):
    """Enhanced base RAG agent with common RAG functionality"""

    def __init__(
        self,
        role: AgentRole,
        name: str = None,
        description: str = None,
        capabilities: List[str] = None,
        collection_name: str = None,
        retriever_type: str = "hybrid",
        embedding_model: str = "text-embedding-3-small",
        **kwargs,
    ):
        super().__init__(
            role=role,
            name=name,
            description=description,
            capabilities=capabilities,
            collection_name=collection_name,
            **kwargs,
        )

        self.retriever_type = retriever_type
        self.embedding_model = embedding_model

        # Enhanced retrieval components
        self.vector_store = BaseVectorStore(collection_name=collection_name)
        self.embedding_manager = EmbeddingManager(model_name=embedding_model)

        # Initialize appropriate retriever
        self._initialize_retriever()

        # Query optimization
        self.query_rewriter = QueryRewriter()
        self.query_expander = QueryExpander()

        # Cache for frequent queries
        self.query_cache: Dict[str, Tuple[List[Dict[str, Any]], datetime]] = {}
        self.cache_ttl = timedelta(minutes=30)
        self.max_cache_size = 100

        # Performance metrics
        self.rag_metrics = {
            "queries_processed": 0,
            "cache_hits": 0,
            "retrieval_time_avg": 0.0,
            "documents_retrieved": 0,
            "query_rewrites": 0,
        }

    def _initialize_retriever(self):
        """Initialize the appropriate retriever based on type"""
        if self.retriever_type == "hybrid":
            self.retriever = HybridRetriever(
                collection_name=self.collection_name,
                vector_store=self.vector_store,
                embedding_manager=self.embedding_manager,
            )
        elif self.retriever_type == "vector":
            from src.rag.retrievers.vector_retriever import VectorRetriever

            self.retriever = VectorRetriever(
                collection_name=self.collection_name,
                vector_store=self.vector_store,
                embedding_manager=self.embedding_manager,
            )
        elif self.retriever_type == "keyword":
            from src.rag.retrievers.keyword_retriever import KeywordRetriever

            self.retriever = KeywordRetriever(collection_name=self.collection_name)
        else:
            # Default to document retriever
            from src.rag.retrievers.document_retriever import DocumentRetriever

            self.retriever = DocumentRetriever(collection_name=self.collection_name)

    async def retrieve_information(
        self,
        query: str,
        filters: Dict[str, Any] = None,
        top_k: int = None,
        use_cache: bool = True,
    ) -> List[Dict[str, Any]]:
        """Enhanced retrieval with caching and query optimization"""
        self.rag_metrics["queries_processed"] += 1

        # Check cache first
        cache_key = self._generate_cache_key(query, filters)
        if use_cache and cache_key in self.query_cache:
            cached_results, timestamp = self.query_cache[cache_key]
            if datetime.now() - timestamp < self.cache_ttl:
                self.rag_metrics["cache_hits"] += 1
                return cached_results

        # Optimize query
        optimized_query = await self._optimize_query(query)
        if optimized_query != query:
            self.rag_metrics["query_rewrites"] += 1

        start_time = datetime.now()

        try:
            # Perform retrieval
            results = await self.retriever.retrieve(
                query=optimized_query,
                filters=filters,
                top_k=top_k or self.retrieval_top_k,
            )

            # Filter by similarity threshold
            filtered_results = [
                result
                for result in results
                if result.get("score", 0) >= self.similarity_threshold
            ]

            # Update metrics
            retrieval_time = (datetime.now() - start_time).total_seconds()
            self.rag_metrics["retrieval_time_avg"] = (
                self.rag_metrics["retrieval_time_avg"]
                * (self.rag_metrics["queries_processed"] - 1)
                + retrieval_time
            ) / self.rag_metrics["queries_processed"]
            self.rag_metrics["documents_retrieved"] += len(filtered_results)

            # Cache results
            if use_cache and filtered_results:
                self._cache_results(cache_key, filtered_results)

            return filtered_results

        except Exception as e:
            logger.error(f"Enhanced retrieval failed for query '{query}': {e}")
            return []

    async def _optimize_query(self, query: str) -> str:
        """Optimize query for better retrieval"""
        # Rewrite query for clarity
        rewritten = await self.query_rewriter.rewrite(query)

        # Expand query with synonyms and related terms
        expanded = await self.query_expander.expand(rewritten)

        return expanded

    def _generate_cache_key(self, query: str, filters: Dict[str, Any] = None) -> str:
        """Generate cache key for query"""
        import hashlib

        cache_str = query
        if filters:
            cache_str += json.dumps(filters, sort_keys=True)

        return hashlib.md5(cache_str.encode()).hexdigest()

    def _cache_results(self, cache_key: str, results: List[Dict[str, Any]]):
        """Cache retrieval results"""
        self.query_cache[cache_key] = (results, datetime.now())

        # Trim cache if too large
        if len(self.query_cache) > self.max_cache_size:
            # Remove oldest entries
            sorted_entries = sorted(self.query_cache.items(), key=lambda x: x[1][1])
            for key, _ in sorted_entries[: len(self.query_cache) - self.max_cache_size]:
                del self.query_cache[key]

    async def retrieve_with_context(
        self,
        query: str,
        context: Dict[str, Any] = None,
        conversation_history: List[Message] = None,
    ) -> List[Dict[str, Any]]:
        """Retrieve information with conversation context"""
        # Combine query with context
        enhanced_query = query

        if context:
            # Add relevant context to query
            context_str = " ".join([f"{k}: {v}" for k, v in context.items() if v])
            enhanced_query = f"{query} {context_str}"

        if conversation_history:
            # Add relevant history to query
            recent_history = conversation_history[-3:]  # Last 3 messages
            history_str = " ".join([msg.content for msg in recent_history])
            enhanced_query = f"{enhanced_query} Previous context: {history_str}"

        return await self.retrieve_information(enhanced_query)

    async def multi_source_retrieval(
        self, query: str, source_types: List[str] = None, strategy: str = "union"
    ) -> Dict[str, List[Dict[str, Any]]]:
        """Retrieve from multiple sources"""
        if not source_types:
            source_types = [self.collection_name]

        retrieval_tasks = []
        for source in source_types:
            task = self.retrieve_information(
                query=query,
                filters={"source": source},
                use_cache=False,  # Don't cache multi-source queries
            )
            retrieval_tasks.append(task)

        # Execute all retrievals in parallel
        results_list = await asyncio.gather(*retrieval_tasks, return_exceptions=True)

        # Combine results based on strategy
        combined_results = {}
        for i, source in enumerate(source_types):
            results = results_list[i]
            if not isinstance(results, Exception):
                combined_results[source] = results

        if strategy == "union":
            # Union of all results
            all_results = []
            for source_results in combined_results.values():
                all_results.extend(source_results)

            # Deduplicate by content
            seen = set()
            unique_results = []
            for result in all_results:
                content_hash = hash(result.get("content", ""))
                if content_hash not in seen:
                    seen.add(content_hash)
                    unique_results.append(result)

            return {"combined": unique_results, "by_source": combined_results}

        elif strategy == "best_per_source":
            # Best result from each source
            best_results = {}
            for source, results in combined_results.items():
                if results:
                    best_results[source] = results[0]  # Highest score

        return {"by_source": combined_results}

    async def verify_information(
        self, information: str, max_sources: int = 3
    ) -> Dict[str, Any]:
        """Verify information by cross-referencing with knowledge base"""
        # Extract claims from information
        claims = await self._extract_claims(information)

        verification_results = []

        for claim in claims:
            # Search for supporting evidence
            evidence = await self.retrieve_information(claim, top_k=max_sources)

            # Check if evidence supports the claim
            support_level = await self._assess_support(claim, evidence)

            verification_results.append(
                {
                    "claim": claim,
                    "evidence_count": len(evidence),
                    "support_level": support_level,
                    "evidence_preview": [
                        {
                            "content": e.get("content", "")[:200],
                            "score": e.get("score", 0),
                            "source": e.get("source", "unknown"),
                        }
                        for e in evidence[:2]  # Top 2 evidence pieces
                    ],
                }
            )

        # Overall verification score
        total_claims = len(verification_results)
        if total_claims == 0:
            verification_score = 0
        else:
            verified_claims = sum(
                1
                for r in verification_results
                if r["support_level"] in ["high", "medium"]
            )
            verification_score = verified_claims / total_claims

        return {
            "verification_score": verification_score,
            "claims_verified": total_claims,
            "details": verification_results,
            "overall_confidence": (
                "high"
                if verification_score >= 0.8
                else "medium"
                if verification_score >= 0.5
                else "low"
            ),
        }

    async def _extract_claims(self, text: str) -> List[str]:
        """Extract factual claims from text"""
        prompt = f"""Extract factual claims from this text. Return each claim on a new line.

Text: {text}

Factual Claims:"""

        response = await self.llm_client.generate(prompt, max_tokens=300)
        claims = [claim.strip() for claim in response.split("\n") if claim.strip()]

        return claims[:10]  # Limit to 10 claims

    async def _assess_support(self, claim: str, evidence: List[Dict[str, Any]]) -> str:
        """Assess how well evidence supports a claim"""
        if not evidence:
            return "none"

        # Calculate average relevance score
        scores = [e.get("score", 0) for e in evidence]
        avg_score = sum(scores) / len(scores)

        if avg_score >= 0.8:
            return "high"
        elif avg_score >= 0.6:
            return "medium"
        elif avg_score >= 0.4:
            return "low"
        else:
            return "very_low"

    def get_rag_metrics(self) -> Dict[str, Any]:
        """Get RAG performance metrics"""
        return {
            **self.rag_metrics,
            "cache_size": len(self.query_cache),
            "cache_hit_rate": (
                self.rag_metrics["cache_hits"] / self.rag_metrics["queries_processed"]
                if self.rag_metrics["queries_processed"] > 0
                else 0
            ),
            "average_documents_per_query": (
                self.rag_metrics["documents_retrieved"]
                / self.rag_metrics["queries_processed"]
                if self.rag_metrics["queries_processed"] > 0
                else 0
            ),
        }
