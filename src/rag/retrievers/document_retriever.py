# src/rag/retrievers/document_retriever.py
import asyncio
from abc import ABC, abstractmethod
from datetime import datetime
from typing import Any, Dict, List, Optional, Union

from src.config.settings import settings
from src.core.exceptions import RetrievalError
from src.rag.store.index_manager import IndexManager


class BaseRetriever(ABC):
    """Abstract base class for retrievers"""

    @abstractmethod
    async def retrieve(
        self,
        query: str,
        collection_name: str,
        top_k: int = None,
        filters: Optional[Dict[str, Any]] = None,
    ) -> List[Dict[str, Any]]:
        pass

    @abstractmethod
    async def add_documents(
        self, collection_name: str, documents: List[Dict[str, Any]]
    ):
        pass


class DocumentRetriever(BaseRetriever):
    """Retrieves documents using vector similarity search"""

    def __init__(self, collection_name: str = "default"):
        self.collection_name = collection_name
        self.index_manager = IndexManager()
        self.initialized = False

    async def initialize(self):
        """Initialize the retriever"""
        if not self.initialized:
            await self.index_manager.initialize()
            self.initialized = True

    async def retrieve(
        self,
        query: str,
        collection_name: Optional[str] = None,
        top_k: int = None,
        filters: Optional[Dict[str, Any]] = None,
    ) -> List[Dict[str, Any]]:
        """Retrieve relevant documents for a query"""
        try:
            if not self.initialized:
                await self.initialize()

            collection = collection_name or self.collection_name
            top_k = top_k or settings.TOP_K_RESULTS

            # Perform search
            results = await self.index_manager.search(collection, query, top_k, filters)

            # Deduplicate by document_id
            seen_docs = set()
            deduplicated_results = []
            for result in results:
                doc_id = result.get("document_id")
                if doc_id not in seen_docs:
                    seen_docs.add(doc_id)
                    deduplicated_results.append(result)

            # Sort by score
            deduplicated_results.sort(key=lambda x: x.get("score", 0), reverse=True)

            return deduplicated_results

        except Exception as e:
            raise RetrievalError(f"Retrieval failed: {e}")

    async def add_documents(
        self, collection_name: str, documents: List[Dict[str, Any]]
    ):
        """Add documents to the retriever"""
        try:
            if not self.initialized:
                await self.initialize()

            for i, doc in enumerate(documents):
                document_id = doc.get("id", f"doc_{datetime.now().timestamp()}_{i}")
                content = doc.get("content", "")
                metadata = doc.get("metadata", {})
                metadata["source"] = doc.get("source", "unknown")
                metadata["added_at"] = datetime.now().isoformat()

                await self.index_manager.index_document(
                    collection_name, document_id, content, metadata
                )

            print(f"Added {len(documents)} documents to {collection_name}")

        except Exception as e:
            raise RetrievalError(f"Failed to add documents: {e}")

    async def retrieve_with_scores(
        self,
        query: str,
        collection_name: Optional[str] = None,
        top_k: int = None,
        min_score: float = None,
    ) -> List[Dict[str, Any]]:
        """Retrieve documents with score filtering"""
        results = await self.retrieve(query, collection_name, top_k)

        min_score = min_score or settings.SIMILARITY_THRESHOLD
        filtered_results = [r for r in results if r.get("score", 0) >= min_score]

        return filtered_results

    async def retrieve_by_ids(
        self, document_ids: List[str], collection_name: Optional[str] = None
    ) -> List[Dict[str, Any]]:
        """Retrieve specific documents by their IDs"""
        # This is a simplified implementation
        # In production, you'd query the vector store with ID filters
        collection = collection_name or self.collection_name
        all_results = await self.retrieve(
            " ".join(document_ids),  # Dummy query
            collection,
            top_k=100,  # Large enough to find all
        )

        # Filter by document_ids
        filtered = [r for r in all_results if r.get("document_id") in document_ids]

        return filtered

    async def close(self):
        """Cleanup resources"""
        await self.index_manager.close()
        self.initialized = False
        print("Document retriever closed")
