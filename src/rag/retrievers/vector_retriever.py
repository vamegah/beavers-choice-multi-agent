# src/rag/retrievers/vector_retriever.py
from typing import Any, Dict, List, Optional, Tuple

import numpy as np
from sklearn.metrics.pairwise import cosine_similarity

from src.core.exceptions import RetrievalError
from src.rag.retrievers.document_retriever import DocumentRetriever
from src.rag.store.embedding_manager import EmbeddingManager


class VectorRetriever(DocumentRetriever):
    """Advanced vector retriever with reranking capabilities"""

    def __init__(self, collection_name: str = "default", rerank_enabled: bool = True):
        super().__init__(collection_name)
        self.rerank_enabled = rerank_enabled
        self.rerank_model = None

    async def retrieve_with_reranking(
        self,
        query: str,
        collection_name: Optional[str] = None,
        top_k_initial: int = 20,
        top_k_final: int = 5,
    ) -> List[Dict[str, Any]]:
        """Retrieve and rerank documents for better relevance"""
        try:
            if not self.initialized:
                await self.initialize()

            # First-stage retrieval
            initial_results = await self.retrieve(
                query, collection_name, top_k=top_k_initial
            )

            if not self.rerank_enabled or len(initial_results) <= top_k_final:
                return initial_results[:top_k_final]

            # Rerank using cross-encoder or more sophisticated method
            reranked_results = await self._rerank_documents(query, initial_results)

            return reranked_results[:top_k_final]

        except Exception as e:
            raise RetrievalError(f"Reranked retrieval failed: {e}")

    async def _rerank_documents(
        self, query: str, documents: List[Dict[str, Any]]
    ) -> List[Dict[str, Any]]:
        """Rerank documents based on query-document similarity"""
        # Simplified reranking using embedding similarity
        # In production, use cross-encoder models

        # Get query embedding
        embedding_manager = EmbeddingManager()
        await embedding_manager.initialize()
        query_embedding = await embedding_manager.embed_text(query)

        # Get document embeddings (cached or compute)
        doc_embeddings = []
        for doc in documents:
            doc_text = doc.get("text", "")
            doc_embedding = await embedding_manager.embed_text(doc_text)
            doc_embeddings.append(doc_embedding)

        # Compute similarities
        similarities = cosine_similarity([query_embedding], doc_embeddings)[0]

        # Update scores and sort
        for i, (doc, similarity) in enumerate(zip(documents, similarities)):
            # Combine original score with similarity
            original_score = doc.get("score", 0)
            doc["rerank_score"] = similarity
            doc["combined_score"] = (original_score + similarity) / 2

        # Sort by combined score
        documents.sort(key=lambda x: x.get("combined_score", 0), reverse=True)

        await embedding_manager.close()
        return documents

    async def retrieve_similar(
        self, document_id: str, collection_name: Optional[str] = None, top_k: int = 5
    ) -> List[Dict[str, Any]]:
        """Find documents similar to a given document"""
        try:
            if not self.initialized:
                await self.initialize()

            # Get the target document
            target_doc = await self.retrieve_by_ids([document_id], collection_name)

            if not target_doc:
                return []

            # Use the document text as query
            target_text = target_doc[0].get("text", "")

            # Find similar documents
            similar_docs = await self.retrieve(
                target_text,
                collection_name,
                top_k=top_k + 1,  # +1 to exclude the original
            )

            # Exclude the original document
            similar_docs = [
                doc for doc in similar_docs if doc.get("document_id") != document_id
            ][:top_k]

            return similar_docs

        except Exception as e:
            raise RetrievalError(f"Similar document retrieval failed: {e}")

    async def semantic_search(
        self,
        query: str,
        collection_name: Optional[str] = None,
        top_k: int = 10,
        filters: Optional[Dict[str, Any]] = None,
    ) -> List[Dict[str, Any]]:
        """Perform semantic search with optional filters"""
        try:
            if not self.initialized:
                await self.initialize()

            # Get query embedding
            query_embedding = await self.get_embedding(query)

            # Use the underlying retrieve method with filters
            coll_name = collection_name or self.collection_name
            results = await self.retrieve(query, collection_name=coll_name, top_k=top_k)

            # Apply additional filters if provided
            if filters:
                results = [
                    doc
                    for doc in results
                    if all(doc.get(k) == v for k, v in filters.items())
                ]

            return results

        except Exception as e:
            raise RetrievalError(f"Semantic search failed: {e}")

    async def get_embedding(self, text: str) -> np.ndarray:
        """Get embedding vector for a given text"""
        try:
            embedding_manager = EmbeddingManager()
            await embedding_manager.initialize()
            embedding = await embedding_manager.embed_text(text)
            await embedding_manager.close()
            return embedding

        except Exception as e:
            raise RetrievalError(f"Failed to get embedding: {e}")
