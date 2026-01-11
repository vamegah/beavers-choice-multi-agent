# src/rag/core/knowledge_synthesizer.py
import asyncio
from typing import Any, Dict, List, Optional

from openai import AsyncOpenAI

from src.config.settings import settings
from src.core.exceptions import SynthesisError
from src.utils.llm.client import LLMClient


class KnowledgeSynthesizer:
    """Synthesizes information from multiple knowledge sources"""

    def __init__(self):
        # Use factory to create concrete client
        from src.utils.llm.client import LLMClientFactory

        self.llm_client = LLMClientFactory.create_client(
            provider="mock", model="gpt-4"  # Use mock client for development
        )
        self.initialized = False

    async def initialize(self):
        """Initialize the synthesizer"""
        if not self.initialized:
            await self.llm_client.initialize()
            self.initialized = True

    async def synthesize_information(
        self,
        query: str,
        retrieved_documents: List[Dict[str, Any]],
        context: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        """Synthesize information from retrieved documents"""
        try:
            if not self.initialized:
                await self.initialize()

            # Prepare context
            context = context or {}

            # Format documents for synthesis
            formatted_docs = self._format_documents_for_synthesis(retrieved_documents)

            # Generate synthesis prompt
            prompt = self._create_synthesis_prompt(query, formatted_docs, context)

            # Get synthesis from LLM
            synthesis = await self.llm_client.generate(
                prompt, max_tokens=1000, temperature=0.1
            )

            # Extract key information
            key_points = await self._extract_key_points(synthesis, retrieved_documents)

            # Generate confidence score
            confidence = self._calculate_confidence(retrieved_documents)

            return {
                "query": query,
                "synthesis": synthesis,
                "key_points": key_points,
                "confidence": confidence,
                "sources": [
                    {
                        "document_id": doc.get("document_id"),
                        "score": doc.get("score", 0),
                        "source": doc.get("source", "unknown"),
                    }
                    for doc in retrieved_documents[:5]  # Top 5 sources
                ],
                "document_count": len(retrieved_documents),
            }

        except Exception as e:
            raise SynthesisError(f"Synthesis failed: {e}")

    def _format_documents_for_synthesis(self, documents: List[Dict[str, Any]]) -> str:
        """Format documents for the synthesis prompt"""
        formatted = []

        for i, doc in enumerate(documents[:10]):  # Limit to top 10
            text = doc.get("text", "")
            score = doc.get("score", 0)
            source = doc.get("source", "unknown")

            formatted.append(
                f"[Document {i+1}, Score: {score:.3f}, Source: {source}]\n"
                f"{text[:500]}...\n"
                f"{'-' * 50}"
            )

        return "\n\n".join(formatted)

    def _create_synthesis_prompt(
        self, query: str, documents_text: str, context: Dict[str, Any]
    ) -> str:
        """Create prompt for synthesis"""
        return f"""You are a knowledge synthesis assistant for Beaver's Choice Paper Company.
Your task is to synthesize information from multiple documents to answer the query.

Query: {query}

Context:
- User role: {context.get('user_role', 'sales_agent')}
- Urgency: {context.get('urgency', 'normal')}
- Previous interactions: {context.get('previous_interactions', 'none')}

Retrieved Documents:
{documents_text}

Instructions:
1. Synthesize the information from the documents to answer the query
2. If information is conflicting, note the conflicts
3. If information is insufficient, state what's missing
4. Provide citations to document numbers where applicable
5. Keep the response concise and focused on the query
6. If the query requires action, provide clear next steps

Synthesis:"""

    async def _extract_key_points(
        self, synthesis: str, documents: List[Dict[str, Any]]
    ) -> List[Dict[str, Any]]:
        """Extract key points from synthesis"""
        # Use LLM to extract key points
        prompt = f"""Extract the key points from the following synthesis.
For each key point, note which documents support it.

Synthesis:
{synthesis}

Format as JSON list with keys: "point", "confidence", "supporting_documents"
Supporting documents should be referenced by their indices (1-based)."""

        try:
            response = await self.llm_client.generate(
                prompt, max_tokens=500, temperature=0.1, response_format="json"
            )

            # Parse JSON response
            import json

            key_points = json.loads(response)
            return key_points

        except:
            # Fallback: simple extraction
            lines = synthesis.split("\n")
            key_points = []

            for i, line in enumerate(lines):
                if line.strip() and not line.startswith((" ", "\t", "-", "*")):
                    key_points.append(
                        {
                            "point": line.strip(),
                            "confidence": 0.7,
                            "supporting_documents": [1],  # Default to first document
                        }
                    )

            return key_points[:5]  # Return top 5

    def _calculate_confidence(self, documents: List[Dict[str, Any]]) -> float:
        """Calculate confidence score based on retrieved documents"""
        if not documents:
            return 0.0

        # Calculate average score
        scores = [doc.get("score", 0) for doc in documents[:5]]
        avg_score = sum(scores) / len(scores)

        # Adjust based on number of documents
        doc_count = min(len(documents), 10)
        count_factor = min(doc_count / 5, 1.0)  # Max confidence at 5+ docs

        # Calculate final confidence
        confidence = avg_score * count_factor

        # Cap at 0.95 to allow for uncertainty
        return min(confidence, 0.95)

    async def synthesize_multi_source(
        self,
        query: str,
        sources: Dict[str, List[Dict[str, Any]]],
        context: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        """Synthesize information from multiple knowledge sources"""
        try:
            if not self.initialized:
                await self.initialize()

            # Combine documents from all sources
            all_documents = []
            for source_name, docs in sources.items():
                for doc in docs:
                    doc["source_type"] = source_name
                all_documents.extend(docs)

            # Sort by score
            all_documents.sort(key=lambda x: x.get("score", 0), reverse=True)

            # Synthesize
            return await self.synthesize_information(query, all_documents, context)

        except Exception as e:
            raise SynthesisError(f"Multi-source synthesis failed: {e}")

    async def generate_summary(
        self, documents: List[Dict[str, Any]], max_length: int = 500
    ) -> str:
        """Generate a summary of multiple documents"""
        try:
            if not self.initialized:
                await self.initialize()

            # Combine document texts
            combined_text = "\n\n".join(
                f"[Document {i+1}]\n{doc.get('text', '')[:300]}..."
                for i, doc in enumerate(documents[:5])
            )

            prompt = f"""Summarize the key information from these documents.
Focus on facts, figures, and important details.
Keep the summary under {max_length} characters.

Documents:
{combined_text}

Summary:"""

            summary = await self.llm_client.generate(
                prompt, max_tokens=300, temperature=0.1
            )

            return summary

        except Exception as e:
            raise SynthesisError(f"Summary generation failed: {e}")

    async def close(self):
        """Cleanup resources"""
        await self.llm_client.close()
        self.initialized = False
