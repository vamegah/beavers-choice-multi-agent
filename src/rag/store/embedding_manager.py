# src/rag/store/embedding_manager.py
import asyncio
import hashlib
import json
from pathlib import Path
from typing import Any, Dict, List, Optional

import numpy as np

# Lazy import of sentence_transformers to avoid heavy TensorFlow/Keras dependencies at startup
# from sentence_transformers import SentenceTransformer
from openai import AsyncOpenAI

from src.config.settings import settings
from src.core.exceptions import EmbeddingError


class EmbeddingManager:
    """Manages text embeddings with caching support"""

    def __init__(self, model_name: Optional[str] = None):
        self.model_name = model_name or settings.EMBEDDING_MODEL
        self.model = None
        self.openai_client = None
        self.cache = {}
        self.cache_file = Path(settings.EMBEDDINGS_PATH) / "embedding_cache.json"
        self._load_cache()

    async def initialize(self):
        """Initialize the embedding model"""
        if self.model_name.startswith("text-embedding"):
            # OpenAI embeddings
            from src.config.settings import settings

            self.openai_client = AsyncOpenAI(api_key=settings.OPENAI_API_KEY)
        else:
            # Local sentence transformer model - import only when needed
            try:
                from sentence_transformers import SentenceTransformer

                self.model = SentenceTransformer(self.model_name)
                print(f"Loaded embedding model: {self.model_name}")
            except Exception as e:
                raise EmbeddingError(f"Failed to load model {self.model_name}: {e}")

    def _get_cache_key(self, text: str) -> str:
        """Generate cache key for text"""
        return hashlib.md5(f"{self.model_name}:{text}".encode()).hexdigest()

    def _load_cache(self):
        """Load embedding cache from disk"""
        if self.cache_file.exists():
            try:
                with open(self.cache_file, "r") as f:
                    self.cache = json.load(f)
                print(f"Loaded {len(self.cache)} cached embeddings")
            except Exception as e:
                print(f"Failed to load cache: {e}")

    def _save_cache(self):
        """Save embedding cache to disk"""
        try:
            self.cache_file.parent.mkdir(parents=True, exist_ok=True)
            with open(self.cache_file, "w") as f:
                json.dump(self.cache, f)
        except Exception as e:
            print(f"Failed to save cache: {e}")

    async def embed_text(self, text: str) -> List[float]:
        """Embed a single text string"""
        # Check cache first
        cache_key = self._get_cache_key(text)
        if cache_key in self.cache:
            return self.cache[cache_key]

        try:
            if self.model_name.startswith("text-embedding"):
                # OpenAI embeddings
                if not self.openai_client:
                    await self.initialize()

                response = await self.openai_client.embeddings.create(
                    model=self.model_name, input=text
                )
                embedding = response.data[0].embedding
            else:
                # Local model
                if not self.model:
                    await self.initialize()

                embedding = self.model.encode(text).tolist()

            # Cache the result
            self.cache[cache_key] = embedding
            return embedding

        except Exception as e:
            raise EmbeddingError(f"Failed to embed text: {e}")

    async def embed_batch(self, texts: List[str]) -> List[List[float]]:
        """Embed a batch of texts efficiently"""
        embeddings = []

        # Process in batches
        for batch in batch_list(texts, settings.EMBEDDING_BATCH_SIZE):
            try:
                if self.model_name.startswith("text-embedding"):
                    # OpenAI batch embedding
                    response = await self.openai_client.embeddings.create(
                        model=self.model_name, input=batch
                    )
                    batch_embeddings = [item.embedding for item in response.data]
                else:
                    # Local batch embedding
                    batch_embeddings = self.model.encode(batch).tolist()

                # Cache results
                for text, embedding in zip(batch, batch_embeddings):
                    cache_key = self._get_cache_key(text)
                    self.cache[cache_key] = embedding

                embeddings.extend(batch_embeddings)

            except Exception as e:
                print(f"Error embedding batch: {e}")
                # Fallback to individual embedding
                for text in batch:
                    try:
                        embedding = await self.embed_text(text)
                        embeddings.append(embedding)
                    except Exception as e2:
                        print(f"Failed to embed text '{text[:50]}...': {e2}")
                        # Return zero vector as fallback
                        embeddings.append([0.0] * settings.EMBEDDING_DIMENSION)

        return embeddings

    def get_embedding_dimension(self) -> int:
        """Get the dimension of embeddings"""
        if self.model_name == EmbeddingModel.OPENAI:
            return 1536  # text-embedding-3-small dimension
        elif self.model_name == EmbeddingModel.BGE:
            return 384
        elif self.model_name == EmbeddingModel.SENTENCE_TRANSFORMERS:
            return 384
        else:
            return settings.EMBEDDING_DIMENSION

    async def close(self):
        """Cleanup resources"""
        self._save_cache()
        print("Embedding manager closed")
