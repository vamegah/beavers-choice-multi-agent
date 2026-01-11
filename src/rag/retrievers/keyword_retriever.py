# src/rag/retrievers/keyword_retriever.py
"""
Keyword-based document retriever for RAG systems.
Provides traditional keyword matching with TF-IDF, BM25, and hybrid approaches.
"""
import asyncio
import math
import re
from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Set, Tuple

import numpy as np
from rank_bm25 import BM25Okapi
from sklearn.feature_extraction.text import TfidfVectorizer

from src.config.logging import get_logger
from src.core.exceptions import RetrievalError

logger = get_logger(__name__)


@dataclass
class KeywordMatch:
    """Represents a keyword match result"""

    document_id: str
    score: float
    matched_keywords: List[str]
    positions: List[int]
    metadata: Dict[str, Any]

    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary"""
        return {
            "document_id": self.document_id,
            "score": self.score,
            "matched_keywords": self.matched_keywords,
            "positions": self.positions,
            "metadata": self.metadata,
        }


class KeywordIndex:
    """
    Inverted index for keyword-based document retrieval.
    Supports fast keyword lookup and relevance scoring.
    """

    def __init__(self, name: str = "default"):
        self.name = name
        self.documents: Dict[str, Dict[str, Any]] = {}
        self.inverted_index: Dict[str, Dict[str, List[int]]] = defaultdict(dict)
        self.document_frequencies: Dict[str, int] = defaultdict(int)
        self.total_documents = 0
        self.total_tokens = 0
        self.is_initialized = False

    def add_document(
        self,
        document_id: str,
        text: str,
        tokens: List[str],
        metadata: Optional[Dict[str, Any]] = None,
    ):
        """Add a document to the index"""
        if document_id in self.documents:
            logger.warning(f"Document {document_id} already exists, updating")
            self.remove_document(document_id)

        # Store document
        self.documents[document_id] = {
            "text": text,
            "tokens": tokens,
            "token_count": len(tokens),
            "metadata": metadata or {},
            "added_at": datetime.now(timezone.utc).isoformat(),
        }

        # Update inverted index
        token_positions = {}
        for position, token in enumerate(tokens):
            if token not in token_positions:
                token_positions[token] = []
            token_positions[token].append(position)

        for token, positions in token_positions.items():
            self.inverted_index[token][document_id] = positions
            self.document_frequencies[token] += 1

        self.total_documents += 1
        self.total_tokens += len(tokens)

        logger.debug(f"Added document {document_id} to keyword index {self.name}")

    def remove_document(self, document_id: str) -> bool:
        """Remove a document from the index"""
        if document_id not in self.documents:
            return False

        # Remove from inverted index
        document_tokens = set(self.documents[document_id]["tokens"])
        for token in document_tokens:
            if token in self.inverted_index:
                if document_id in self.inverted_index[token]:
                    del self.inverted_index[token][document_id]
                    self.document_frequencies[token] -= 1

                    # Clean up empty tokens
                    if self.document_frequencies[token] == 0:
                        del self.document_frequencies[token]
                        del self.inverted_index[token]

        # Remove document
        self.total_tokens -= len(self.documents[document_id]["tokens"])
        del self.documents[document_id]
        self.total_documents -= 1

        logger.debug(f"Removed document {document_id} from keyword index {self.name}")
        return True

    def search(
        self, query_tokens: List[str], top_k: int = 10, min_score: float = 0.1
    ) -> List[KeywordMatch]:
        """Search for documents matching query tokens"""
        if not query_tokens:
            return []

        # Calculate scores for each document
        scores = defaultdict(float)
        matches = defaultdict(lambda: {"keywords": [], "positions": []})

        for token in query_tokens:
            if token in self.inverted_index:
                # Calculate inverse document frequency
                idf = (
                    math.log(
                        (self.total_documents + 1)
                        / (self.document_frequencies[token] + 1)
                    )
                    + 1
                )

                for doc_id, positions in self.inverted_index[token].items():
                    # Term frequency in document
                    tf = len(positions) / self.documents[doc_id]["token_count"]

                    # TF-IDF score
                    score = tf * idf
                    scores[doc_id] += score

                    # Record match details
                    matches[doc_id]["keywords"].append(token)
                    matches[doc_id]["positions"].extend(positions)

        # Convert to results
        results = []
        for doc_id, score in scores.items():
            if score >= min_score:
                match = KeywordMatch(
                    document_id=doc_id,
                    score=score,
                    matched_keywords=matches[doc_id]["keywords"],
                    positions=matches[doc_id]["positions"],
                    metadata=self.documents[doc_id]["metadata"],
                )
                results.append(match)

        # Sort by score descending
        results.sort(key=lambda x: x.score, reverse=True)

        return results[:top_k]

    def get_document(self, document_id: str) -> Optional[Dict[str, Any]]:
        """Get document by ID"""
        return self.documents.get(document_id)

    def get_document_count(self) -> int:
        """Get total number of documents in index"""
        return self.total_documents

    def get_token_count(self) -> int:
        """Get total number of tokens in index"""
        return self.total_tokens

    def get_vocabulary_size(self) -> int:
        """Get size of vocabulary (unique tokens)"""
        return len(self.document_frequencies)

    def clear(self):
        """Clear the entire index"""
        self.documents.clear()
        self.inverted_index.clear()
        self.document_frequencies.clear()
        self.total_documents = 0
        self.total_tokens = 0
        logger.info(f"Cleared keyword index {self.name}")

    def get_stats(self) -> Dict[str, Any]:
        """Get index statistics"""
        return {
            "name": self.name,
            "document_count": self.total_documents,
            "token_count": self.total_tokens,
            "vocabulary_size": self.get_vocabulary_size(),
            "average_tokens_per_doc": self.total_tokens / self.total_documents
            if self.total_documents > 0
            else 0,
            "most_common_tokens": sorted(
                self.document_frequencies.items(), key=lambda x: x[1], reverse=True
            )[:10],
        }


class KeywordRetriever:
    """
    Keyword-based document retriever using multiple scoring algorithms.
    Supports TF-IDF, BM25, and hybrid approaches with query expansion.
    """

    def __init__(
        self,
        index_name: str = "default",
        scoring_method: str = "bm25",
        enable_stemming: bool = True,
        enable_stopwords: bool = True,
        min_word_length: int = 2,
        max_word_length: int = 50,
    ):
        self.index_name = index_name
        self.scoring_method = scoring_method  # tfidf, bm25, hybrid
        self.enable_stemming = enable_stemming
        self.enable_stopwords = enable_stopwords
        self.min_word_length = min_word_length
        self.max_word_length = max_word_length

        # Initialize components
        self.index = KeywordIndex(index_name)
        self.tfidf_vectorizer: Optional[TfidfVectorizer] = None
        self.bm25: Optional[BM25Okapi] = None
        self.document_texts: List[str] = []
        self.document_ids: List[str] = []

        # Preprocessing utilities
        self.stopwords = self._load_stopwords()
        self.stemmer = self._get_stemmer() if enable_stemming else None

        logger.info(
            f"Initialized KeywordRetriever with scoring method: {scoring_method}"
        )

    def _load_stopwords(self) -> Set[str]:
        """Load stopwords for filtering"""
        if not self.enable_stopwords:
            return set()

        # Common English stopwords
        stopwords = {
            "a",
            "an",
            "the",
            "and",
            "or",
            "but",
            "in",
            "on",
            "at",
            "to",
            "for",
            "of",
            "with",
            "by",
            "from",
            "up",
            "down",
            "out",
            "off",
            "over",
            "under",
            "again",
            "further",
            "then",
            "once",
            "here",
            "there",
            "when",
            "where",
            "why",
            "how",
            "all",
            "any",
            "both",
            "each",
            "few",
            "more",
            "most",
            "other",
            "some",
            "such",
            "no",
            "nor",
            "not",
            "only",
            "own",
            "same",
            "so",
            "than",
            "too",
            "very",
            "s",
            "t",
            "can",
            "will",
            "just",
            "don",
            "should",
            "now",
        }

        return stopwords

    def _get_stemmer(self):
        """Get stemming function"""
        try:
            from nltk.stem import PorterStemmer

            return PorterStemmer()
        except ImportError:
            logger.warning("NLTK not installed, stemming disabled")
            return None

    def _preprocess_text(self, text: str) -> List[str]:
        """Preprocess text: tokenize, filter, normalize"""
        if not text:
            return []

        # Convert to lowercase
        text = text.lower()

        # Remove special characters but keep alphanumeric and basic punctuation
        text = re.sub(r"[^\w\s\-\.\,]", " ", text)

        # Tokenize
        tokens = re.findall(r"\b\w+\b", text)

        # Filter and process tokens
        processed_tokens = []
        for token in tokens:
            # Length filtering
            if len(token) < self.min_word_length or len(token) > self.max_word_length:
                continue

            # Stopword filtering
            if self.enable_stopwords and token in self.stopwords:
                continue

            # Stemming
            if self.stemmer:
                token = self.stemmer.stem(token)

            processed_tokens.append(token)

        return processed_tokens

    def _expand_query(
        self, query_tokens: List[str], expansion_factor: int = 3
    ) -> List[str]:
        """Expand query with related terms from the index"""
        if not query_tokens or expansion_factor <= 0:
            return query_tokens

        # Find co-occurring terms in documents
        co_occurrence = defaultdict(int)

        for token in query_tokens:
            if token in self.index.inverted_index:
                # Get documents containing this token
                doc_ids = list(self.index.inverted_index[token].keys())

                # Sample documents to analyze
                sample_docs = doc_ids[: min(10, len(doc_ids))]

                for doc_id in sample_docs:
                    doc_tokens = self.index.documents[doc_id]["tokens"]
                    # Count other tokens in these documents
                    for doc_token in doc_tokens:
                        if doc_token != token and doc_token not in query_tokens:
                            co_occurrence[doc_token] += 1

        # Add top co-occurring terms
        expanded_tokens = query_tokens.copy()
        if co_occurrence:
            top_co_occurring = sorted(
                co_occurrence.items(), key=lambda x: x[1], reverse=True
            )[:expansion_factor]

            for token, _ in top_co_occurring:
                expanded_tokens.append(token)

        return expanded_tokens

    async def add_documents(
        self, documents: List[Dict[str, Any]], batch_size: int = 100
    ) -> int:
        """Add multiple documents to the retriever"""
        added_count = 0

        for i in range(0, len(documents), batch_size):
            batch = documents[i : i + batch_size]

            for doc in batch:
                try:
                    document_id = doc.get("id", str(len(self.document_ids)))
                    text = doc.get("text", "")
                    metadata = doc.get("metadata", {})

                    if not text:
                        continue

                    # Preprocess text
                    tokens = self._preprocess_text(text)

                    if not tokens:
                        continue

                    # Add to index
                    self.index.add_document(document_id, text, tokens, metadata)

                    # Store for TF-IDF/BM25
                    self.document_texts.append(text)
                    self.document_ids.append(document_id)

                    added_count += 1

                except Exception as e:
                    logger.error(f"Error adding document: {e}")

            logger.debug(
                f"Processed batch {i//batch_size + 1}, added {added_count} documents so far"
            )

        # Reinitialize scoring models if needed
        if added_count > 0:
            await self._initialize_scoring_models()

        logger.info(f"Added {added_count} documents to keyword retriever")
        return added_count

    async def _initialize_scoring_models(self):
        """Initialize TF-IDF and BM25 models"""
        try:
            if self.scoring_method in ["tfidf", "hybrid"]:
                # Initialize TF-IDF
                self.tfidf_vectorizer = TfidfVectorizer(
                    stop_words="english" if self.enable_stopwords else None,
                    min_df=1,
                    max_df=0.8,
                    ngram_range=(1, 2),  # Include bigrams
                )

                if self.document_texts:
                    self.tfidf_vectorizer.fit(self.document_texts)

            if self.scoring_method in ["bm25", "hybrid"]:
                # Initialize BM25
                tokenized_docs = [
                    self._preprocess_text(text) for text in self.document_texts
                ]
                self.bm25 = BM25Okapi(tokenized_docs)

            self.index.is_initialized = True
            logger.debug(f"Initialized scoring models for {self.scoring_method}")

        except Exception as e:
            logger.error(f"Failed to initialize scoring models: {e}")

    async def retrieve(
        self,
        query: str,
        top_k: int = 10,
        score_threshold: float = 0.1,
        expand_query: bool = True,
        filter_metadata: Optional[Dict[str, Any]] = None,
    ) -> List[Dict[str, Any]]:
        """
        Retrieve documents relevant to the query using keyword matching.

        Args:
            query: Search query string
            top_k: Number of results to return
            score_threshold: Minimum relevance score
            expand_query: Whether to expand query with related terms
            filter_metadata: Optional metadata filters

        Returns:
            List of document results with scores and metadata
        """
        try:
            if not query or not self.index.documents:
                return []

            # Preprocess query
            query_tokens = self._preprocess_text(query)

            if not query_tokens:
                return []

            # Query expansion
            if expand_query:
                query_tokens = self._expand_query(query_tokens, expansion_factor=3)

            # Get initial keyword matches
            keyword_matches = self.index.search(
                query_tokens, top_k * 2, score_threshold
            )

            if not keyword_matches:
                return []

            # Apply scoring method
            if self.scoring_method == "tfidf":
                results = await self._score_tfidf(query, keyword_matches, top_k)
            elif self.scoring_method == "bm25":
                results = await self._score_bm25(query_tokens, keyword_matches, top_k)
            elif self.scoring_method == "hybrid":
                results = await self._score_hybrid(
                    query, query_tokens, keyword_matches, top_k
                )
            else:
                # Default to BM25
                results = await self._score_bm25(query_tokens, keyword_matches, top_k)

            # Apply metadata filters
            if filter_metadata:
                results = self._filter_by_metadata(results, filter_metadata)

            # Ensure we have document content
            for result in results:
                doc_id = result["document_id"]
                if "content" not in result and doc_id in self.index.documents:
                    result["content"] = self.index.documents[doc_id]["text"]

            return results[:top_k]

        except Exception as e:
            logger.error(f"Error in keyword retrieval: {e}")
            raise RetrievalError(f"Keyword retrieval failed: {e}")

    async def _score_tfidf(
        self, query: str, keyword_matches: List[KeywordMatch], top_k: int
    ) -> List[Dict[str, Any]]:
        """Score documents using TF-IDF"""
        if not self.tfidf_vectorizer or not self.document_texts:
            # Fall back to basic keyword scoring
            return [match.to_dict() for match in keyword_matches[:top_k]]

        try:
            # Transform query
            query_vector = self.tfidf_vectorizer.transform([query])

            # Get document vectors for matched documents
            doc_indices = []
            doc_vectors = []

            for match in keyword_matches:
                if match.document_id in self.document_ids:
                    idx = self.document_ids.index(match.document_id)
                    doc_indices.append(idx)

            if not doc_indices:
                return []

            # Get TF-IDF vectors for matched documents
            doc_texts = [self.document_texts[i] for i in doc_indices]
            doc_vectors = self.tfidf_vectorizer.transform(doc_texts)

            # Calculate cosine similarities
            similarities = (doc_vectors * query_vector.T).toarray().flatten()

            # Combine with keyword scores
            results = []
            for i, match in enumerate(keyword_matches[: len(similarities)]):
                tfidf_score = float(similarities[i])
                combined_score = (match.score + tfidf_score) / 2

                result = match.to_dict()
                result["score"] = combined_score
                result["tfidf_score"] = tfidf_score
                result["keyword_score"] = match.score
                results.append(result)

            # Sort by combined score
            results.sort(key=lambda x: x["score"], reverse=True)
            return results[:top_k]

        except Exception as e:
            logger.error(f"TF-IDF scoring failed: {e}")
            # Fall back to keyword scoring
            return [match.to_dict() for match in keyword_matches[:top_k]]

    async def _score_bm25(
        self, query_tokens: List[str], keyword_matches: List[KeywordMatch], top_k: int
    ) -> List[Dict[str, Any]]:
        """Score documents using BM25"""
        if not self.bm25:
            # Fall back to basic keyword scoring
            return [match.to_dict() for match in keyword_matches[:top_k]]

        try:
            # Get BM25 scores
            bm25_scores = self.bm25.get_scores(query_tokens)

            # Map document IDs to indices
            doc_id_to_index = {
                doc_id: idx for idx, doc_id in enumerate(self.document_ids)
            }

            # Combine scores
            results = []
            for match in keyword_matches:
                if match.document_id in doc_id_to_index:
                    idx = doc_id_to_index[match.document_id]
                    bm25_score = float(bm25_scores[idx])

                    # Normalize and combine
                    if bm25_score > 0:
                        combined_score = (match.score + bm25_score) / 2
                    else:
                        combined_score = match.score

                    result = match.to_dict()
                    result["score"] = combined_score
                    result["bm25_score"] = bm25_score
                    result["keyword_score"] = match.score
                    results.append(result)

            # Sort by combined score
            results.sort(key=lambda x: x["score"], reverse=True)
            return results[:top_k]

        except Exception as e:
            logger.error(f"BM25 scoring failed: {e}")
            # Fall back to keyword scoring
            return [match.to_dict() for match in keyword_matches[:top_k]]

    async def _score_hybrid(
        self,
        query: str,
        query_tokens: List[str],
        keyword_matches: List[KeywordMatch],
        top_k: int,
    ) -> List[Dict[str, Any]]:
        """Score documents using hybrid TF-IDF + BM25 approach"""
        if not self.tfidf_vectorizer or not self.bm25:
            # Fall back to basic keyword scoring
            return [match.to_dict() for match in keyword_matches[:top_k]]

        try:
            # Get TF-IDF scores
            tfidf_results = await self._score_tfidf(
                query, keyword_matches, len(keyword_matches)
            )

            # Get BM25 scores
            bm25_results = await self._score_bm25(
                query_tokens, keyword_matches, len(keyword_matches)
            )

            # Create mapping for quick lookup
            tfidf_scores = {
                r["document_id"]: r.get("tfidf_score", 0) for r in tfidf_results
            }
            bm25_scores = {
                r["document_id"]: r.get("bm25_score", 0) for r in bm25_results
            }

            # Combine scores with weights
            results = []
            for match in keyword_matches:
                doc_id = match.document_id

                tfidf_score = tfidf_scores.get(doc_id, 0)
                bm25_score = bm25_scores.get(doc_id, 0)
                keyword_score = match.score

                # Weighted combination (adjust weights as needed)
                combined_score = (
                    0.3 * keyword_score + 0.4 * tfidf_score + 0.3 * bm25_score
                )

                result = match.to_dict()
                result["score"] = combined_score
                result["keyword_score"] = keyword_score
                result["tfidf_score"] = tfidf_score
                result["bm25_score"] = bm25_score
                results.append(result)

            # Sort by combined score
            results.sort(key=lambda x: x["score"], reverse=True)
            return results[:top_k]

        except Exception as e:
            logger.error(f"Hybrid scoring failed: {e}")
            # Fall back to keyword scoring
            return [match.to_dict() for match in keyword_matches[:top_k]]

    def _filter_by_metadata(
        self, results: List[Dict[str, Any]], filter_metadata: Dict[str, Any]
    ) -> List[Dict[str, Any]]:
        """Filter results by metadata criteria"""
        filtered = []

        for result in results:
            metadata = result.get("metadata", {})

            # Check if all filter conditions are met
            matches_all = True
            for key, value in filter_metadata.items():
                if key not in metadata:
                    matches_all = False
                    break

                # Handle different comparison types
                if isinstance(value, dict):
                    # Complex filter (e.g., {"$gt": 10})
                    for op, op_value in value.items():
                        if op == "$gt":
                            if not (metadata[key] > op_value):
                                matches_all = False
                                break
                        elif op == "$lt":
                            if not (metadata[key] < op_value):
                                matches_all = False
                                break
                        elif op == "$gte":
                            if not (metadata[key] >= op_value):
                                matches_all = False
                                break
                        elif op == "$lte":
                            if not (metadata[key] <= op_value):
                                matches_all = False
                                break
                        elif op == "$in":
                            if metadata[key] not in op_value:
                                matches_all = False
                                break
                        elif op == "$eq":
                            if metadata[key] != op_value:
                                matches_all = False
                                break
                else:
                    # Simple equality check
                    if metadata[key] != value:
                        matches_all = False
                        break

            if matches_all:
                filtered.append(result)

        return filtered

    async def batch_retrieve(
        self, queries: List[str], top_k: int = 5, score_threshold: float = 0.1
    ) -> List[List[Dict[str, Any]]]:
        """Retrieve documents for multiple queries in batch"""
        tasks = []
        for query in queries:
            task = self.retrieve(query, top_k, score_threshold)
            tasks.append(task)

        results = await asyncio.gather(*tasks, return_exceptions=True)

        # Handle exceptions
        processed_results = []
        for i, result in enumerate(results):
            if isinstance(result, Exception):
                logger.error(f"Batch retrieval failed for query {i}: {result}")
                processed_results.append([])
            else:
                processed_results.append(result)

        return processed_results

    async def get_similar_documents(
        self, document_id: str, top_k: int = 10
    ) -> List[Dict[str, Any]]:
        """Find documents similar to a given document"""
        try:
            if document_id not in self.index.documents:
                return []

            # Use document text as query
            document = self.index.documents[document_id]
            query_text = document["text"]

            # Retrieve similar documents (excluding the document itself)
            results = await self.retrieve(
                query_text, top_k + 1, 0.05, expand_query=False
            )

            # Filter out the original document
            results = [r for r in results if r["document_id"] != document_id]

            return results[:top_k]

        except Exception as e:
            logger.error(f"Failed to find similar documents: {e}")
            return []

    async def get_document_by_id(self, document_id: str) -> Optional[Dict[str, Any]]:
        """Get a document by its ID"""
        if document_id in self.index.documents:
            doc = self.index.documents[document_id]
            return {
                "document_id": document_id,
                "content": doc["text"],
                "metadata": doc.get("metadata", {}),
                "token_count": doc.get("token_count", 0),
                "added_at": doc.get("added_at"),
            }
        return None

    async def delete_document(self, document_id: str) -> bool:
        """Delete a document from the retriever"""
        try:
            # Remove from index
            if self.index.remove_document(document_id):
                # Remove from document lists
                if document_id in self.document_ids:
                    idx = self.document_ids.index(document_id)
                    self.document_ids.pop(idx)
                    self.document_texts.pop(idx)

                logger.info(f"Deleted document {document_id} from keyword retriever")
                return True

            return False

        except Exception as e:
            logger.error(f"Failed to delete document {document_id}: {e}")
            return False

    async def clear(self):
        """Clear all documents from the retriever"""
        self.index.clear()
        self.document_texts.clear()
        self.document_ids.clear()
        self.tfidf_vectorizer = None
        self.bm25 = None
        logger.info("Cleared all documents from keyword retriever")

    async def get_stats(self) -> Dict[str, Any]:
        """Get retriever statistics"""
        index_stats = self.index.get_stats()

        stats = {
            **index_stats,
            "scoring_method": self.scoring_method,
            "enable_stemming": self.enable_stemming,
            "enable_stopwords": self.enable_stopwords,
            "min_word_length": self.min_word_length,
            "max_word_length": self.max_word_length,
            "stopword_count": len(self.stopwords),
            "stemming_enabled": self.stemmer is not None,
            "scoring_models_initialized": self.index.is_initialized,
        }

        return stats

    async def export_index(self, filepath: str) -> bool:
        """Export index to file for persistence"""
        try:
            import pickle

            data = {
                "index": self.index,
                "document_texts": self.document_texts,
                "document_ids": self.document_ids,
                "scoring_method": self.scoring_method,
                "config": {
                    "enable_stemming": self.enable_stemming,
                    "enable_stopwords": self.enable_stopwords,
                    "min_word_length": self.min_word_length,
                    "max_word_length": self.max_word_length,
                },
            }

            with open(filepath, "wb") as f:
                pickle.dump(data, f)

            logger.info(f"Exported keyword index to {filepath}")
            return True

        except Exception as e:
            logger.error(f"Failed to export index: {e}")
            return False

    async def import_index(self, filepath: str) -> bool:
        """Import index from file"""
        try:
            import pickle

            with open(filepath, "rb") as f:
                data = pickle.load(f)

            # Restore state
            self.index = data["index"]
            self.document_texts = data["document_texts"]
            self.document_ids = data["document_ids"]
            self.scoring_method = data["scoring_method"]

            # Restore config
            config = data.get("config", {})
            self.enable_stemming = config.get("enable_stemming", True)
            self.enable_stopwords = config.get("enable_stopwords", True)
            self.min_word_length = config.get("min_word_length", 2)
            self.max_word_length = config.get("max_word_length", 50)

            # Reinitialize scoring models
            await self._initialize_scoring_models()

            logger.info(f"Imported keyword index from {filepath}")
            return True

        except Exception as e:
            logger.error(f"Failed to import index: {e}")
            return False


class MultiKeywordRetriever:
    """
    Manages multiple keyword retrievers for different document collections.
    Provides unified interface for retrieval across multiple indices.
    """

    def __init__(self):
        self.retrievers: Dict[str, KeywordRetriever] = {}
        self.default_retriever_name = "default"

    async def create_retriever(
        self, name: str, scoring_method: str = "bm25", **kwargs
    ) -> KeywordRetriever:
        """Create a new keyword retriever"""
        if name in self.retrievers:
            logger.warning(f"Retriever {name} already exists")
            return self.retrievers[name]

        retriever = KeywordRetriever(
            index_name=name, scoring_method=scoring_method, **kwargs
        )

        self.retrievers[name] = retriever
        logger.info(f"Created keyword retriever: {name}")
        return retriever

    async def get_retriever(self, name: str) -> Optional[KeywordRetriever]:
        """Get a retriever by name"""
        return self.retrievers.get(name)

    async def delete_retriever(self, name: str) -> bool:
        """Delete a retriever"""
        if name in self.retrievers:
            retriever = self.retrievers[name]
            await retriever.clear()
            del self.retrievers[name]
            logger.info(f"Deleted keyword retriever: {name}")
            return True
        return False

    async def retrieve_from_all(
        self,
        query: str,
        top_k_per_retriever: int = 5,
        merge_strategy: str = "weighted",  # weighted, round_robin, score_based
    ) -> List[Dict[str, Any]]:
        """Retrieve from all retrievers and merge results"""
        all_results = []

        for name, retriever in self.retrievers.items():
            try:
                results = await retriever.retrieve(query, top_k_per_retriever)

                # Add retriever name to results
                for result in results:
                    result["retriever"] = name

                all_results.extend(results)

            except Exception as e:
                logger.error(f"Retrieval failed for retriever {name}: {e}")

        # Merge results based on strategy
        if merge_strategy == "score_based":
            # Sort by score descending
            all_results.sort(key=lambda x: x.get("score", 0), reverse=True)
        elif merge_strategy == "round_robin":
            # Interleave results from different retrievers
            merged = []
            max_len = max(
                len(results)
                for results in [
                    [r for r in all_results if r["retriever"] == name]
                    for name in self.retrievers.keys()
                ]
            )

            for i in range(max_len):
                for name in self.retrievers.keys():
                    retriever_results = [
                        r for r in all_results if r["retriever"] == name
                    ]
                    if i < len(retriever_results):
                        merged.append(retriever_results[i])

            all_results = merged

        return all_results

    async def get_all_stats(self) -> Dict[str, Any]:
        """Get statistics from all retrievers"""
        stats = {"total_retrievers": len(self.retrievers), "retrievers": {}}

        for name, retriever in self.retrievers.items():
            try:
                retriever_stats = await retriever.get_stats()
                stats["retrievers"][name] = retriever_stats
            except Exception as e:
                logger.error(f"Failed to get stats for retriever {name}: {e}")
                stats["retrievers"][name] = {"error": str(e)}

        return stats


# Factory function for easy creation
def create_keyword_retriever(
    scoring_method: str = "bm25", **kwargs
) -> KeywordRetriever:
    """Factory function to create a keyword retriever"""
    return KeywordRetriever(scoring_method=scoring_method, **kwargs)
