# src/rag/store/index_manager.py
import asyncio
import hashlib
import json
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional

from src.config.settings import settings
from src.core.exceptions import IndexManagerError as IndexError
from src.rag.store.embedding_manager import EmbeddingManager
from src.rag.store.vector_store import VectorStoreFactory


class DocumentIndex:
    """Represents an indexed document"""

    def __init__(
        self,
        document_id: str,
        source: str,
        content: str,
        metadata: Dict[str, Any],
        chunks: List[Dict[str, Any]],
        embedding_hash: str,
        indexed_at: datetime,
    ):
        self.document_id = document_id
        self.source = source
        self.content = content
        self.metadata = metadata
        self.chunks = chunks
        self.embedding_hash = embedding_hash
        self.indexed_at = indexed_at

    def to_dict(self) -> Dict[str, Any]:
        return {
            "document_id": self.document_id,
            "source": self.source,
            "content_length": len(self.content),
            "metadata": self.metadata,
            "chunk_count": len(self.chunks),
            "embedding_hash": self.embedding_hash,
            "indexed_at": self.indexed_at.isoformat(),
        }


class IndexManager:
    """Manages document indexing and vector storage"""

    def __init__(self):
        self.vector_store = VectorStoreFactory.create_vector_store()
        self.embedding_manager = EmbeddingManager()
        self.index_file = Path(settings.EMBEDDINGS_PATH) / "index_metadata.json"
        self.indexed_documents: Dict[str, DocumentIndex] = {}
        self._load_index_metadata()

    async def initialize(self):
        """Initialize the index manager"""
        await self.embedding_manager.initialize()

    def _load_index_metadata(self):
        """Load index metadata from disk"""
        if self.index_file.exists():
            try:
                with open(self.index_file, "r") as f:
                    data = json.load(f)
                    for doc_id, doc_data in data.items():
                        self.indexed_documents[doc_id] = DocumentIndex(
                            document_id=doc_id,
                            source=doc_data.get("source", ""),
                            content="",  # Not storing full content
                            metadata=doc_data.get("metadata", {}),
                            chunks=doc_data.get("chunks", []),
                            embedding_hash=doc_data.get("embedding_hash", ""),
                            indexed_at=datetime.fromisoformat(
                                doc_data.get("indexed_at")
                            ),
                        )
                print(f"Loaded metadata for {len(self.indexed_documents)} documents")
            except Exception as e:
                print(f"Failed to load index metadata: {e}")

    def _save_index_metadata(self):
        """Save index metadata to disk"""
        try:
            self.index_file.parent.mkdir(parents=True, exist_ok=True)
            data = {
                doc_id: doc_index.to_dict()
                for doc_id, doc_index in self.indexed_documents.items()
            }
            with open(self.index_file, "w") as f:
                json.dump(data, f, indent=2)
        except Exception as e:
            print(f"Failed to save index metadata: {e}")

    async def index_document(
        self,
        collection_name: str,
        document_id: str,
        content: str,
        metadata: Dict[str, Any],
        chunk_size: int = 500,
        chunk_overlap: int = 50,
    ) -> bool:
        """Index a document by chunking, embedding, and storing"""
        try:
            # Check if document already indexed
            if document_id in self.indexed_documents:
                print(f"Document {document_id} already indexed")
                return True

            # Create collection if not exists
            await self.vector_store.create_collection(
                collection_name, self.embedding_manager.get_embedding_dimension()
            )

            # Chunk the document
            chunks = self._chunk_document(content, chunk_size, chunk_overlap)

            # Generate embeddings for chunks
            chunk_texts = [chunk["text"] for chunk in chunks]
            embeddings = await self.embedding_manager.embed_batch(chunk_texts)

            # Prepare documents for storage
            documents = []
            for i, chunk in enumerate(chunks):
                doc = {
                    "text": chunk["text"],
                    "metadata": {
                        **metadata,
                        "chunk_index": i,
                        "total_chunks": len(chunks),
                        "document_id": document_id,
                    },
                    "source": metadata.get("source", "unknown"),
                    "document_id": document_id,
                    "chunk_index": i,
                }
                documents.append(doc)

            # Store in vector database
            await self.vector_store.add_documents(
                collection_name, documents, embeddings
            )

            # Generate embedding hash
            embedding_hash = hashlib.md5("".join(chunk_texts).encode()).hexdigest()

            # Save metadata
            doc_index = DocumentIndex(
                document_id=document_id,
                source=metadata.get("source", "unknown"),
                content=content,
                metadata=metadata,
                chunks=chunks,
                embedding_hash=embedding_hash,
                indexed_at=datetime.now(),
            )
            self.indexed_documents[document_id] = doc_index
            self._save_index_metadata()

            print(
                f"Successfully indexed document {document_id} with {len(chunks)} chunks"
            )
            return True

        except Exception as e:
            raise IndexError(f"Failed to index document {document_id}: {e}")

    def _chunk_document(
        self, content: str, chunk_size: int, chunk_overlap: int
    ) -> List[Dict[str, Any]]:
        """Split document into overlapping chunks"""
        chunks = []
        words = content.split()

        for i in range(0, len(words), chunk_size - chunk_overlap):
            chunk_words = words[i : i + chunk_size]
            if not chunk_words:
                continue

            chunk_text = " ".join(chunk_words)
            chunk = {
                "text": chunk_text,
                "start_word": i,
                "end_word": i + len(chunk_words),
                "chunk_size": len(chunk_text),
            }
            chunks.append(chunk)

        return chunks

    async def search(
        self,
        collection_name: str,
        query: str,
        top_k: int = None,
        filter_conditions: Optional[Dict[str, Any]] = None,
    ) -> List[Dict[str, Any]]:
        """Search for relevant documents"""
        top_k = top_k or settings.TOP_K_RESULTS

        try:
            # Embed the query
            query_embedding = await self.embedding_manager.embed_text(query)

            # Search in vector store
            results = await self.vector_store.search(
                collection_name, query_embedding, top_k, filter_conditions
            )

            # Filter by similarity threshold
            filtered_results = [
                r for r in results if r.get("score", 0) >= settings.SIMILARITY_THRESHOLD
            ]

            return filtered_results

        except Exception as e:
            raise IndexError(f"Search failed: {e}")

    async def delete_document(self, document_id: str, collection_name: str):
        """Delete a document from the index"""
        try:
            # Note: This is a simplified version
            # In production, you'd need to delete by document_id filter
            if document_id in self.indexed_documents:
                del self.indexed_documents[document_id]
                self._save_index_metadata()
                print(f"Deleted document {document_id} from metadata")
        except Exception as e:
            raise IndexError(f"Failed to delete document: {e}")

    async def get_collection_stats(self, collection_name: str) -> Dict[str, Any]:
        """Get statistics for a collection"""
        # This would query the vector store for actual counts
        # Simplified implementation
        doc_count = len(
            [
                d
                for d in self.indexed_documents.values()
                if d.metadata.get("collection") == collection_name
            ]
        )

        return {
            "collection_name": collection_name,
            "document_count": doc_count,
            "total_chunks": sum(
                len(d.chunks)
                for d in self.indexed_documents.values()
                if d.metadata.get("collection") == collection_name
            ),
            "last_updated": max(
                (
                    d.indexed_at
                    for d in self.indexed_documents.values()
                    if d.metadata.get("collection") == collection_name
                ),
                default=None,
            ),
        }

    async def close(self):
        """Cleanup resources"""
        await self.embedding_manager.close()
        self._save_index_metadata()
        print("Index manager closed")
