# src/rag/__init__.py
"""
Multi-Agent RAG System for Beaver's Choice Paper Company
"""

from src.rag.core.knowledge_synthesizer import KnowledgeSynthesizer
from src.rag.core.multi_agent_rag import MultiAgentRAG
from src.rag.knowledge.company_policies import CompanyPoliciesKnowledgeBase
from src.rag.knowledge.product_knowledge import ProductKnowledgeBase
from src.rag.knowledge.sales_knowledge import SalesKnowledgeBase
from src.rag.retrievers.document_retriever import DocumentRetriever
from src.rag.retrievers.hybrid_retriever import HybridRetriever
from src.rag.retrievers.specialized_retriever import SpecializedRetriever
from src.rag.retrievers.vector_retriever import VectorRetriever
from src.rag.store.embedding_manager import EmbeddingManager
from src.rag.store.index_manager import IndexManager
from src.rag.store.vector_store import VectorStoreFactory

__version__ = "1.0.0"
__all__ = [
    "MultiAgentRAG",
    "KnowledgeSynthesizer",
    "DocumentRetriever",
    "VectorRetriever",
    "HybridRetriever",
    "SpecializedRetriever",
    "VectorStoreFactory",
    "EmbeddingManager",
    "IndexManager",
    "ProductKnowledgeBase",
    "SalesKnowledgeBase",
    "CompanyPoliciesKnowledgeBase",
]
