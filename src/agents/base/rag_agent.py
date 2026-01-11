# src/agents/base/rag_agent.py
import json
import logging
from typing import Any, Dict, List, Optional

from src.core.schemas import Message
from src.rag.core.multi_agent_rag import MultiAgentRAG
from src.rag.retrievers.document_retriever import DocumentRetriever
from src.utils.llm.prompt_templates import AgentRole

from .specialized_agent import SpecializedAgent

logger = logging.getLogger(__name__)


class RagAgent(SpecializedAgent):
    """Base class for RAG-enabled agents with retrieval capabilities"""

    def __init__(
        self,
        role: AgentRole,
        name: str = None,
        description: str = None,
        capabilities: List[str] = None,
        rag_system: MultiAgentRAG = None,
        collection_name: str = None,
        retrieval_top_k: int = 5,
        similarity_threshold: float = 0.7,
        **kwargs,
    ):
        super().__init__(
            role=role,
            name=name,
            description=description,
            capabilities=capabilities,
            **kwargs,
        )

        self.rag_system = rag_system or MultiAgentRAG()
        self.collection_name = collection_name or self.role.value
        self.retrieval_top_k = retrieval_top_k
        self.similarity_threshold = similarity_threshold

        # Initialize retriever
        self.retriever = DocumentRetriever(
            collection_name=self.collection_name,
            top_k=self.retrieval_top_k,
            similarity_threshold=self.similarity_threshold,
        )

        # Add RAG-specific capabilities
        self.capabilities.extend(
            ["information_retrieval", "knowledge_query", "document_search"]
        )

        # Update system prompt with RAG capabilities
        self.system_prompt = self._rag_system_prompt()

    def _rag_system_prompt(self) -> str:
        """System prompt for RAG agents"""
        base_prompt = super()._default_system_prompt()
        rag_instructions = f"""

You are equipped with a Retrieval-Augmented Generation (RAG) system.
You can retrieve and reference documents from the knowledge base.
When answering questions:
1. First try to retrieve relevant information
2. Cite sources when appropriate
3. Acknowledge if information is not found
4. Provide accurate information based on retrieved documents

Available knowledge collections: {self.collection_name}
        """

        return base_prompt + rag_instructions

    async def retrieve_information(
        self, query: str, filters: Dict[str, Any] = None
    ) -> List[Dict[str, Any]]:
        """Retrieve information from knowledge base"""
        try:
            results = await self.retriever.retrieve(
                query=query, filters=filters, top_k=self.retrieval_top_k
            )

            # Filter by similarity threshold
            filtered_results = [
                result
                for result in results
                if result.get("score", 0) >= self.similarity_threshold
            ]

            return filtered_results

        except Exception as e:
            logger.error(f"Retrieval failed for query '{query}': {e}")
            return []

    async def _generate_rag_response(
        self, request: str, context: Dict[str, Any]
    ) -> str:
        """Generate response using RAG system"""
        # Retrieve relevant information
        retrieved_docs = await self.retrieve_information(request)

        if not retrieved_docs:
            # Fallback to regular LLM response
            return await super()._generate_llm_response(request, context)

        # Format retrieved documents for prompt
        formatted_docs = self._format_retrieved_documents(retrieved_docs)

        # Generate response with retrieved context
        prompt = self._create_rag_prompt(request, formatted_docs, context)

        return await self.llm_client.generate(prompt)

    def _format_retrieved_documents(self, documents: List[Dict[str, Any]]) -> str:
        """Format retrieved documents for LLM prompt"""
        formatted = ["Retrieved Information:"]

        for i, doc in enumerate(documents, 1):
            content = doc.get("content", "").strip()
            source = doc.get("source", "Unknown")
            score = doc.get("score", 0)

            formatted.append(f"\n[{i}] Source: {source} (Relevance: {score:.2f})")
            formatted.append(
                f"Content: {content[:500]}{'...' if len(content) > 500 else ''}"
            )

        return "\n".join(formatted)

    def _create_rag_prompt(
        self, request: str, retrieved_info: str, context: Dict[str, Any]
    ) -> str:
        """Create prompt with retrieved information"""
        history = self._format_conversation_history()

        prompt = f"""{self.system_prompt}

Conversation History:
{history}

Retrieved Information:
{retrieved_info}

User Query: {request}

Context: {json.dumps(context or {})}

Based on the retrieved information and conversation history, provide a comprehensive and accurate response.
If the retrieved information doesn't fully answer the query, acknowledge this and provide the best answer possible.
Always cite sources when using retrieved information:"""

        return prompt

    async def process(
        self, message: Message, context: Dict[str, Any] = None
    ) -> Message:
        """Override process method to include RAG capabilities"""
        # First check if this is an information-seeking query
        is_information_query = await self._is_information_query(message.content)

        if is_information_query:
            # Use RAG-enhanced response
            response_content = await self._generate_rag_response(
                message.content, context
            )
        else:
            # Use standard processing
            response_content = await self._generate_llm_response(
                message.content, context
            )

        return Message(
            role=self.name,
            content=response_content,
            metadata={
                "agent_id": self.agent_id,
                "rag_used": is_information_query,
                "retrieval_count": (
                    len(self.conversation_memory) if is_information_query else 0
                ),
            },
        )

    async def _is_information_query(self, query: str) -> bool:
        """Determine if query is information-seeking"""
        prompt = f"""Classify if this query is seeking factual information that might be in a knowledge base:
        
Query: "{query}"

Is this query seeking factual information? (yes/no)

Consider:
- Questions about products, policies, procedures
- Requests for specifications, details, data
- Historical information requests
- Factual verification requests

Respond with only "yes" or "no":"""

        response = await self.llm_client.generate(prompt, max_tokens=10)
        return "yes" in response.lower()


# Alias for backwards compatibility
RAGAgent = RagAgent
