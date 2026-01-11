# src/rag/store/vector_store.py
import json
import pickle
from abc import ABC, abstractmethod
from typing import Any, Dict, List, Optional, Union

import chromadb
import faiss
import numpy as np
from chromadb.config import Settings as ChromaSettings
from qdrant_client import QdrantClient
from qdrant_client.models import (
    Distance,
    FieldCondition,
    Filter,
    MatchValue,
    PointStruct,
    VectorParams,
)

from src.config.settings import VectorStoreType, settings
from src.core.exceptions import VectorStoreError


class BaseVectorStore(ABC):
    """Abstract base class for vector stores"""

    @abstractmethod
    async def create_collection(self, collection_name: str, dimension: int):
        pass

    @abstractmethod
    async def add_documents(
        self,
        collection_name: str,
        documents: List[Dict[str, Any]],
        embeddings: List[List[float]],
    ):
        pass

    @abstractmethod
    async def search(
        self,
        collection_name: str,
        query_embedding: List[float],
        top_k: int = 5,
        filter_conditions: Optional[Dict[str, Any]] = None,
    ) -> List[Dict[str, Any]]:
        pass

    @abstractmethod
    async def delete_collection(self, collection_name: str):
        pass


class QdrantVectorStore(BaseVectorStore):
    """Qdrant vector store implementation"""

    def __init__(self):
        self.client = QdrantClient(host=settings.QDRANT_HOST, port=settings.QDRANT_PORT)
        self.collection_prefix = settings.QDRANT_COLLECTION_PREFIX

    def _get_full_collection_name(self, collection_name: str) -> str:
        return f"{self.collection_prefix}{collection_name}"

    async def create_collection(self, collection_name: str, dimension: int):
        full_name = self._get_full_collection_name(collection_name)

        try:
            # Check if collection exists
            collections = self.client.get_collections()
            existing = [col.name for col in collections.collections]

            if full_name not in existing:
                self.client.create_collection(
                    collection_name=full_name,
                    vectors_config=VectorParams(
                        size=dimension, distance=Distance.COSINE
                    ),
                )
                print(f"Created collection: {full_name}")
        except Exception as e:
            raise VectorStoreError(f"Failed to create collection: {e}")

    async def add_documents(
        self,
        collection_name: str,
        documents: List[Dict[str, Any]],
        embeddings: List[List[float]],
    ):
        full_name = self._get_full_collection_name(collection_name)

        try:
            points = []
            for i, (doc, embedding) in enumerate(zip(documents, embeddings)):
                point = PointStruct(
                    id=i,
                    vector=embedding,
                    payload={
                        "text": doc.get("text", ""),
                        "metadata": doc.get("metadata", {}),
                        "source": doc.get("source", ""),
                        "document_id": doc.get("document_id", ""),
                        "chunk_index": doc.get("chunk_index", 0),
                        "timestamp": doc.get("timestamp", ""),
                    },
                )
                points.append(point)

            # Upsert points in batches
            batch_size = 100
            for i in range(0, len(points), batch_size):
                batch = points[i : i + batch_size]
                self.client.upsert(collection_name=full_name, points=batch, wait=True)

            print(f"Added {len(points)} documents to {full_name}")

        except Exception as e:
            raise VectorStoreError(f"Failed to add documents: {e}")

    async def search(
        self,
        collection_name: str,
        query_embedding: List[float],
        top_k: int = 5,
        filter_conditions: Optional[Dict[str, Any]] = None,
    ) -> List[Dict[str, Any]]:
        full_name = self._get_full_collection_name(collection_name)

        try:
            # Build filter if conditions provided
            filter_condition = None
            if filter_conditions:
                must_conditions = []
                for key, value in filter_conditions.items():
                    must_conditions.append(
                        FieldCondition(
                            key=f"metadata.{key}", match=MatchValue(value=value)
                        )
                    )
                filter_condition = Filter(must=must_conditions)

            # Perform search
            search_result = self.client.search(
                collection_name=full_name,
                query_vector=query_embedding,
                query_filter=filter_condition,
                limit=top_k,
            )

            # Format results
            results = []
            for hit in search_result:
                result = {
                    "text": hit.payload.get("text", ""),
                    "metadata": hit.payload.get("metadata", {}),
                    "score": hit.score,
                    "source": hit.payload.get("source", ""),
                    "document_id": hit.payload.get("document_id", ""),
                    "chunk_index": hit.payload.get("chunk_index", 0),
                }
                results.append(result)

            return results

        except Exception as e:
            raise VectorStoreError(f"Search failed: {e}")

    async def delete_collection(self, collection_name: str):
        full_name = self._get_full_collection_name(collection_name)
        try:
            self.client.delete_collection(full_name)
            print(f"Deleted collection: {full_name}")
        except Exception as e:
            raise VectorStoreError(f"Failed to delete collection: {e}")


class ChromaVectorStore(BaseVectorStore):
    """ChromaDB vector store implementation"""

    def __init__(self):
        self.client = chromadb.Client(
            ChromaSettings(
                chroma_db_impl="duckdb+parquet", persist_directory="./data/chroma"
            )
        )
        self.collections = {}

    async def create_collection(self, collection_name: str, dimension: int):
        try:
            # Chroma handles dimension automatically
            collection = self.client.create_collection(
                name=collection_name,
                metadata={"description": f"Collection for {collection_name}"},
            )
            self.collections[collection_name] = collection
        except Exception as e:
            raise VectorStoreError(f"Failed to create collection: {e}")

    async def add_documents(
        self,
        collection_name: str,
        documents: List[Dict[str, Any]],
        embeddings: List[List[float]],
    ):
        try:
            collection = self.collections.get(collection_name)
            if not collection:
                collection = self.client.get_or_create_collection(collection_name)
                self.collections[collection_name] = collection

            # Prepare data
            ids = [f"doc_{i}" for i in range(len(documents))]
            texts = [doc.get("text", "") for doc in documents]
            metadatas = [doc.get("metadata", {}) for doc in documents]

            collection.add(
                embeddings=embeddings, documents=texts, metadatas=metadatas, ids=ids
            )

        except Exception as e:
            raise VectorStoreError(f"Failed to add documents: {e}")

    async def search(
        self,
        collection_name: str,
        query_embedding: List[float],
        top_k: int = 5,
        filter_conditions: Optional[Dict[str, Any]] = None,
    ) -> List[Dict[str, Any]]:
        try:
            collection = self.collections.get(collection_name)
            if not collection:
                collection = self.client.get_collection(collection_name)

            # Build where filter
            where_filter = None
            if filter_conditions:
                where_filter = {}
                for key, value in filter_conditions.items():
                    where_filter[key] = value

            results = collection.query(
                query_embeddings=[query_embedding], n_results=top_k, where=where_filter
            )

            # Format results
            formatted_results = []
            if results["documents"]:
                for i, (doc, metadata, distance) in enumerate(
                    zip(
                        results["documents"][0],
                        results["metadatas"][0],
                        results["distances"][0],
                    )
                ):
                    formatted_results.append(
                        {
                            "text": doc,
                            "metadata": metadata,
                            "score": 1 - distance,  # Convert distance to similarity
                            "source": metadata.get("source", ""),
                            "document_id": metadata.get("document_id", ""),
                            "chunk_index": metadata.get("chunk_index", 0),
                        }
                    )

            return formatted_results

        except Exception as e:
            raise VectorStoreError(f"Search failed: {e}")

    async def delete_collection(self, collection_name: str):
        try:
            self.client.delete_collection(collection_name)
            if collection_name in self.collections:
                del self.collections[collection_name]
        except Exception as e:
            raise VectorStoreError(f"Failed to delete collection: {e}")


class VectorStoreFactory:
    """Factory for creating vector store instances"""

    @staticmethod
    def create_vector_store(store_type: VectorStoreType = None) -> BaseVectorStore:
        store_type = store_type or settings.VECTOR_STORE_TYPE

        if store_type == VectorStoreType.QDRANT:
            return QdrantVectorStore()
        elif store_type == VectorStoreType.CHROMA:
            return ChromaVectorStore()
        elif store_type == VectorStoreType.FAISS:
            return MockFAISSVectorStore()  # Mock implementation for development
        else:
            raise ValueError(f"Unknown vector store type: {store_type}")


class MockFAISSVectorStore(BaseVectorStore):
    """Mock FAISS vector store for development/testing"""

    def __init__(self):
        self.collections = {}

    async def create_collection(self, collection_name: str, dimension: int):
        """Create a mock FAISS collection"""
        self.collections[collection_name] = {
            "dimension": dimension,
            "documents": [],
            "embeddings": [],
            "count": 0,
        }

    async def add_documents(self, collection_name: str, documents, embeddings):
        """Add documents to mock FAISS collection"""
        if collection_name not in self.collections:
            await self.create_collection(collection_name, 384)

        collection = self.collections[collection_name]
        collection["documents"].extend(documents)
        collection["embeddings"].extend(embeddings)
        collection["count"] += len(documents)

    async def search(
        self,
        collection_name: str,
        query_embedding,
        top_k: int = 5,
        filter_conditions=None,
    ):
        """Search in mock FAISS collection"""
        if collection_name not in self.collections:
            return []

        collection = self.collections[collection_name]
        documents = collection["documents"]

        results = []
        for i, doc in enumerate(documents[:top_k]):
            result = doc.copy()
            result["score"] = 0.9 - (i * 0.1)
            results.append(result)

        return results

    async def update_document(
        self, collection_name: str, document_id: str, document, embedding
    ):
        """Update document in mock FAISS collection"""
        pass

    async def delete_document(self, collection_name: str, document_id: str):
        """Delete document from mock FAISS collection"""
        pass

    async def delete_collection(self, collection_name: str):
        """Delete mock FAISS collection"""
        if collection_name in self.collections:
            del self.collections[collection_name]
