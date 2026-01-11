# src/agents/rag/synthesis_agent.py
import asyncio
import json
from collections import defaultdict
from datetime import datetime
from typing import Any, Dict, List, Optional, Tuple

from src.config import get_logger
from src.core.schemas import Message
from src.rag.core.knowledge_synthesizer import KnowledgeSynthesizer
from src.rag.retrievers.hybrid_retriever import HybridRetriever
from src.utils.llm.prompt_templates import AgentRole

from .base_rag_agent import BaseRAGAgent

logger = get_logger(__name__)


class SynthesisAgent(BaseRAGAgent):
    """Specialized RAG agent for synthesizing information from multiple sources"""

    def __init__(
        self,
        knowledge_synthesizer: KnowledgeSynthesizer = None,
        enable_cross_referencing: bool = True,
        enable_contradiction_detection: bool = True,
        synthesis_strategies: List[str] = None,
    ):
        super().__init__(
            role=AgentRole.SYNTHESIS,
            name="Knowledge Synthesis Expert",
            description="Specializes in synthesizing information from multiple sources into coherent insights",
            capabilities=[
                "multi_source_synthesis",
                "contradiction_detection",
                "insight_generation",
                "knowledge_integration",
                "evidence_evaluation",
                "summary_generation",
                "trend_synthesis",
            ],
            collection_name="synthesis_knowledge",
            retriever_type="hybrid",
            # Better for understanding relationships
            embedding_model="text-embedding-3-large",
        )

        self.knowledge_synthesizer = knowledge_synthesizer or KnowledgeSynthesizer()
        self.enable_cross_referencing = enable_cross_referencing
        self.enable_contradiction_detection = enable_contradiction_detection

        self.synthesis_strategies = synthesis_strategies or [
            "integrate",
            "compare",
            "summarize",
            "analyze",
            "evaluate",
        ]

        # Source credibility weights
        self.source_credibility = {
            "company_documents": 0.9,
            "industry_reports": 0.8,
            "government_data": 0.85,
            "academic_research": 0.8,
            "news_articles": 0.6,
            "user_generated": 0.4,
        }

        # Enhanced system prompt
        self.system_prompt = self._synthesis_system_prompt()

        # Initialize synthesis tools
        self._initialize_synthesis_tools()

        # Cross-reference index
        self.cross_reference_index: Dict[str, List[str]] = defaultdict(list)

    def _synthesis_system_prompt(self) -> str:
        """Synthesis specific system prompt"""
        return f"""{super()._rag_system_prompt()}

You are a Knowledge Synthesis Expert for Beaver's Choice Paper Company.
Your primary function is to synthesize information from multiple sources into coherent, actionable insights.

Synthesis Strategies:
1. INTEGRATE: Combine complementary information from different sources
2. COMPARE: Identify similarities and differences between sources
3. SUMMARIZE: Create concise summaries while preserving key information
4. ANALYZE: Extract patterns, trends, and relationships
5. EVALUATE: Assess source credibility and information quality

Guidelines:
- Always cite your sources
- Highlight agreements and contradictions between sources
- Assess source credibility and recency
- Provide confidence levels for synthesized information
- Acknowledge information gaps and limitations
- Generate actionable insights and recommendations

Your goal is to transform fragmented information into valuable business intelligence.
"""

    def _initialize_synthesis_tools(self):
        """Initialize synthesis tools"""
        self.add_tool(
            name="synthesize_information",
            tool_func=self._synthesize_information,
            description="Synthesize information from multiple sources on a specific topic",
        )

        self.add_tool(
            name="detect_contradictions",
            tool_func=self._detect_contradictions,
            description="Detect and analyze contradictions between different information sources",
        )

        self.add_tool(
            name="generate_insights",
            tool_func=self._generate_insights,
            description="Generate actionable insights from synthesized information",
        )

        self.add_tool(
            name="evaluate_sources",
            tool_func=self._evaluate_sources,
            description="Evaluate the credibility and reliability of information sources",
        )

        self.add_tool(
            name="create_comprehensive_summary",
            tool_func=self._create_comprehensive_summary,
            description="Create comprehensive summaries from multiple documents or sources",
        )

        self.add_tool(
            name="cross_reference_information",
            tool_func=self._cross_reference_information,
            description="Cross-reference information across different sources and domains",
        )

        self.add_tool(
            name="identify_knowledge_gaps",
            tool_func=self._identify_knowledge_gaps,
            description="Identify gaps in knowledge and information coverage",
        )

        self.add_tool(
            name="build_knowledge_graph",
            tool_func=self._build_knowledge_graph,
            description="Build relationships between different pieces of information",
        )

    async def _synthesize_information(
        self,
        topic: str,
        sources: List[Dict[str, Any]] = None,
        strategy: str = "integrate",
        depth: str = "comprehensive",
    ) -> Dict[str, Any]:
        """Synthesize information from multiple sources"""
        try:
            # Validate strategy
            if strategy not in self.synthesis_strategies:
                strategy = "integrate"

            # If sources not provided, retrieve them
            if not sources:
                sources = await self._retrieve_sources_for_topic(topic, depth)

            if not sources:
                return {"error": "No sources found for synthesis", "topic": topic}

            # Evaluate sources
            source_evaluation = await self._evaluate_sources_internal(sources)

            # Apply synthesis strategy
            if strategy == "integrate":
                synthesis_result = await self._integrate_information(sources, topic)
            elif strategy == "compare":
                synthesis_result = await self._compare_information(sources, topic)
            elif strategy == "summarize":
                synthesis_result = await self._summarize_information(sources, topic)
            elif strategy == "analyze":
                synthesis_result = await self._analyze_information(sources, topic)
            elif strategy == "evaluate":
                synthesis_result = await self._evaluate_information(sources, topic)
            else:
                synthesis_result = await self._integrate_information(sources, topic)

            # Detect contradictions if enabled
            contradictions = []
            if self.enable_contradiction_detection:
                contradictions = await self._detect_contradictions_internal(sources)

            # Generate insights
            insights = await self._generate_insights_internal(
                synthesis_result, source_evaluation, contradictions
            )

            # Build cross-references
            if self.enable_cross_referencing:
                await self._build_cross_references(topic, sources)

            return {
                "topic": topic,
                "synthesis_strategy": strategy,
                "depth": depth,
                "sources_used": len(sources),
                "source_evaluation": source_evaluation,
                "contradictions_detected": len(contradictions),
                "contradictions": contradictions,
                "synthesis_result": synthesis_result,
                "insights": insights,
                "confidence_score": await self._calculate_confidence_score(
                    source_evaluation, contradictions
                ),
                "synthesis_timestamp": datetime.now().isoformat(),
            }

        except Exception as e:
            logger.error(f"Failed to synthesize information: {e}")
            return {"error": f"Synthesis failed: {str(e)}", "topic": topic}

    async def _retrieve_sources_for_topic(
        self, topic: str, depth: str = "comprehensive"
    ) -> List[Dict[str, Any]]:
        """Retrieve sources for a given topic"""
        # Determine retrieval parameters based on depth
        if depth == "quick":
            top_k = 5
            similarity_threshold = 0.7
        elif depth == "moderate":
            top_k = 10
            similarity_threshold = 0.6
        else:  # comprehensive
            top_k = 15
            similarity_threshold = 0.5

        # Retrieve from multiple collections
        collections = [
            "product_knowledge",
            "market_research",
            "sales_history",
            "company_policies",
            "general_knowledge",
        ]

        retrieval_tasks = []
        for collection in collections:
            task = self.retrieve_information(
                query=topic,
                filters={"collection": collection},
                # Distribute across collections
                top_k=top_k // len(collections),
                use_cache=False,
            )
            retrieval_tasks.append(task)

        # Execute all retrievals
        results_lists = await asyncio.gather(*retrieval_tasks, return_exceptions=True)

        # Combine results
        all_sources = []
        for i, results in enumerate(results_lists):
            if isinstance(results, Exception):
                continue

            collection = collections[i]
            for result in results:
                result["collection"] = collection
                all_sources.append(result)

        # Filter by similarity threshold
        filtered_sources = [
            source
            for source in all_sources
            if source.get("score", 0) >= similarity_threshold
        ]

        # Sort by relevance
        filtered_sources.sort(key=lambda x: x.get("score", 0), reverse=True)

        # Limit results
        max_sources = 20 if depth == "comprehensive" else 10
        return filtered_sources[:max_sources]

    async def _evaluate_sources_internal(
        self, sources: List[Dict[str, Any]]
    ) -> Dict[str, Any]:
        """Evaluate source credibility and quality"""
        evaluations = []

        for i, source in enumerate(sources):
            evaluation = {
                "source_id": i,
                "content_preview": source.get("content", "")[:200],
                "collection": source.get("collection", "unknown"),
                "relevance_score": source.get("score", 0),
                "credibility_score": await self._calculate_credibility_score(source),
                "recency_score": await self._calculate_recency_score(source),
                "completeness_score": await self._calculate_completeness_score(source),
            }

            # Overall quality score
            evaluation["overall_quality"] = (
                evaluation["relevance_score"] * 0.4
                + evaluation["credibility_score"] * 0.3
                + evaluation["recency_score"] * 0.2
                + evaluation["completeness_score"] * 0.1
            )

            evaluations.append(evaluation)

        # Sort by overall quality
        evaluations.sort(key=lambda x: x["overall_quality"], reverse=True)

        return {
            "evaluations": evaluations,
            "average_quality": (
                sum(e["overall_quality"] for e in evaluations) / len(evaluations)
                if evaluations
                else 0
            ),
            "high_quality_count": sum(
                1 for e in evaluations if e["overall_quality"] >= 0.7
            ),
            "source_types": list(set(e["collection"] for e in evaluations)),
        }

    async def _calculate_credibility_score(self, source: Dict[str, Any]) -> float:
        """Calculate credibility score for a source"""
        source_type = source.get("collection", "unknown")
        base_score = self.source_credibility.get(source_type, 0.5)

        # Adjust based on metadata
        metadata = source.get("metadata", {})

        # Author/authority
        if metadata.get("authoritative", False):
            base_score += 0.1

        # Peer-reviewed
        if metadata.get("peer_reviewed", False):
            base_score += 0.15

        # Official source
        if metadata.get("official", False):
            base_score += 0.1

        # Cap at 1.0
        return min(base_score, 1.0)

    async def _calculate_recency_score(self, source: Dict[str, Any]) -> float:
        """Calculate recency score for a source"""
        metadata = source.get("metadata", {})
        date_str = (
            metadata.get("date") or metadata.get("timestamp") or metadata.get("created")
        )

        if not date_str:
            return 0.5  # Unknown date

        try:
            if isinstance(date_str, str):
                source_date = datetime.fromisoformat(date_str.replace("Z", "+00:00"))
            else:
                source_date = date_str

            current_date = datetime.now()
            age_days = (current_date - source_date).days

            # Calculate score based on age
            if age_days <= 30:  # Last month
                return 1.0
            elif age_days <= 90:  # Last quarter
                return 0.8
            elif age_days <= 365:  # Last year
                return 0.6
            elif age_days <= 730:  # Last 2 years
                return 0.4
            else:
                return 0.2

        except:
            return 0.5  # Default for parsing errors

    async def _calculate_completeness_score(self, source: Dict[str, Any]) -> float:
        """Calculate completeness score for a source"""
        content = source.get("content", "")

        # Simple completeness metrics
        score = 0.5  # Base score

        # Length indicator
        if len(content) > 500:
            score += 0.2
        elif len(content) > 200:
            score += 0.1

        # Structure indicators
        if any(marker in content for marker in ["##", "•", "1.", "- "]):
            score += 0.1  # Structured content

        # Reference indicators
        if any(marker in content for marker in ["source:", "reference:", "citation:"]):
            score += 0.1

        # Data indicators
        if any(
            marker in content for marker in ["data:", "statistics:", "percentage", "%"]
        ):
            score += 0.1

        return min(score, 1.0)

    async def _integrate_information(
        self, sources: List[Dict[str, Any]], topic: str
    ) -> Dict[str, Any]:
        """Integrate complementary information from sources"""
        try:
            # Prepare source content for integration
            source_contents = []
            for i, source in enumerate(sources):
                content = source.get("content", "")
                if content:
                    source_contents.append(f"[Source {i}] {content[:500]}")

            if not source_contents:
                return {"integrated_content": "No content available for integration"}

            # Use LLM for integration
            prompt = f"""Integrate the following information about '{topic}' from multiple sources.

Sources:
{chr(10).join(source_contents)}

Create a coherent, integrated summary that:
1. Combines complementary information
2. Resolves minor inconsistencies
3. Preserves key facts from each source
4. Organizes information logically
5. Highlights areas of strong agreement

Provide the integrated summary:"""

            integrated_summary = await self.llm_client.generate(prompt, max_tokens=800)

            # Extract key points
            key_points = await self._extract_key_points_from_summary(integrated_summary)

            # Identify supporting sources for key points
            source_support = await self._identify_source_support(key_points, sources)

            return {
                "integrated_summary": integrated_summary,
                "key_points": key_points,
                "source_support": source_support,
                "integration_method": "llm_based_integration",
            }

        except Exception as e:
            logger.error(f"Failed to integrate information: {e}")
            return {
                "error": f"Integration failed: {str(e)}",
                "integration_method": "failed",
            }

    async def _extract_key_points_from_summary(
        self, summary: str
    ) -> List[Dict[str, Any]]:
        """Extract key points from integrated summary"""
        try:
            prompt = f"""Extract key points from this summary:

Summary: {summary}

Extract 5-10 key points. For each point, include:
1. The key point text
2. Type (fact, insight, recommendation, etc.)
3. Importance (high/medium/low)

Return as JSON array:"""

            response = await self.llm_client.generate(prompt, max_tokens=400)

            import json

            key_points = json.loads(response)

            # Validate structure
            if isinstance(key_points, list):
                return key_points
            else:
                return []

        except:
            # Fallback: simple extraction
            sentences = summary.split(". ")
            key_points = []
            for i, sentence in enumerate(sentences[:8]):
                if len(sentence.strip()) > 10:
                    key_points.append(
                        {
                            "text": sentence.strip(),
                            "type": "information",
                            "importance": "medium",
                        }
                    )
            return key_points

    async def _identify_source_support(
        self, key_points: List[Dict[str, Any]], sources: List[Dict[str, Any]]
    ) -> Dict[str, List[int]]:
        """Identify which sources support each key point"""
        source_support = {}

        for i, key_point in enumerate(key_points):
            point_text = key_point.get("text", "")
            supporting_sources = []

            # Simple keyword matching (in production, use more sophisticated matching)
            for j, source in enumerate(sources):
                content = source.get("content", "").lower()
                point_lower = point_text.lower()

                # Check for keyword overlap
                point_words = set(point_lower.split())
                content_words = set(content.split())

                overlap = len(point_words.intersection(content_words))
                if overlap >= 2:  # At least 2 matching words
                    supporting_sources.append(j)

            source_support[f"point_{i}"] = supporting_sources

        return source_support

    async def _detect_contradictions_internal(
        self, sources: List[Dict[str, Any]]
    ) -> List[Dict[str, Any]]:
        """Detect contradictions between sources"""
        if len(sources) < 2:
            return []

        try:
            # Prepare source pairs for comparison
            source_pairs = []
            for i in range(len(sources)):
                for j in range(i + 1, len(sources)):
                    source_pairs.append((i, j, sources[i], sources[j]))

            # Limit number of comparisons
            source_pairs = source_pairs[:10]

            contradiction_tasks = []
            for i, j, source1, source2 in source_pairs:
                task = self._compare_two_sources(i, j, source1, source2)
                contradiction_tasks.append(task)

            # Execute comparisons
            comparison_results = await asyncio.gather(
                *contradiction_tasks, return_exceptions=True
            )

            # Extract contradictions
            contradictions = []
            for result in comparison_results:
                if isinstance(result, Exception):
                    continue

                if result.get("has_contradiction", False):
                    contradictions.append(result)

            return contradictions

        except Exception as e:
            logger.error(f"Failed to detect contradictions: {e}")
            return []

    async def _compare_two_sources(
        self,
        source1_id: int,
        source2_id: int,
        source1: Dict[str, Any],
        source2: Dict[str, Any],
    ) -> Dict[str, Any]:
        """Compare two sources for contradictions"""
        try:
            content1 = source1.get("content", "")[:500]
            content2 = source2.get("content", "")[:500]

            prompt = f"""Compare these two sources and identify any contradictions:

Source 1: {content1}

Source 2: {content2}

Analyze and return:
1. has_contradiction: true/false
2. contradiction_description: if any
3. contradiction_type: factual/temporal/quantitative/other
4. severity: high/medium/low
5. suggested_resolution: how to resolve if possible

Return as JSON:"""

            response = await self.llm_client.generate(prompt, max_tokens=300)

            import json

            comparison = json.loads(response)

            comparison["source1_id"] = source1_id
            comparison["source2_id"] = source2_id
            comparison["source1_type"] = source1.get("collection", "unknown")
            comparison["source2_type"] = source2.get("collection", "unknown")

            return comparison

        except Exception as e:
            logger.error(f"Failed to compare sources: {e}")
            return {
                "source1_id": source1_id,
                "source2_id": source2_id,
                "has_contradiction": False,
                "error": str(e),
            }

    async def _generate_insights_internal(
        self,
        synthesis_result: Dict[str, Any],
        source_evaluation: Dict[str, Any],
        contradictions: List[Dict[str, Any]],
    ) -> List[Dict[str, Any]]:
        """Generate insights from synthesis results"""
        try:
            # Prepare insight generation prompt
            key_points = synthesis_result.get("key_points", [])
            key_points_text = "\n".join([kp.get("text", "") for kp in key_points])

            prompt = f"""Generate 3-5 actionable insights based on this synthesized information:

Key Points:
{key_points_text}

Source Quality: {source_evaluation.get('average_quality', 0):.2f}/1.0
Contradictions Detected: {len(contradictions)}

For each insight, include:
1. Insight text
2. Basis (which key points support it)
3. Actionability (high/medium/low)
4. Confidence (high/medium/low)
5. Potential impact (high/medium/low)

Return as JSON array:"""

            response = await self.llm_client.generate(prompt, max_tokens=500)

            import json

            insights = json.loads(response)

            # Validate and enhance insights
            if isinstance(insights, list):
                for insight in insights:
                    # Add timestamp
                    insight["generated_at"] = datetime.now().isoformat()
                    # Add source quality consideration
                    insight["source_quality_considered"] = source_evaluation.get(
                        "average_quality", 0
                    )

                return insights
            else:
                return []

        except Exception as e:
            logger.error(f"Failed to generate insights: {e}")
            return []

    async def _calculate_confidence_score(
        self, source_evaluation: Dict[str, Any], contradictions: List[Dict[str, Any]]
    ) -> float:
        """Calculate overall confidence score for synthesis"""
        # Base confidence from source quality
        avg_quality = source_evaluation.get("average_quality", 0)

        # Penalize for contradictions
        contradiction_penalty = min(len(contradictions) * 0.1, 0.3)

        # High quality sources boost confidence
        high_quality_count = source_evaluation.get("high_quality_count", 0)
        high_quality_boost = min(high_quality_count * 0.05, 0.2)

        confidence = avg_quality - contradiction_penalty + high_quality_boost

        # Ensure within bounds
        return max(0.1, min(confidence, 1.0))

    async def _build_cross_references(self, topic: str, sources: List[Dict[str, Any]]):
        """Build cross-reference index for topics"""
        for source in sources:
            source_id = source.get("id") or hash(source.get("content", ""))
            self.cross_reference_index[topic].append(str(source_id))

        # Limit index size
        if len(self.cross_reference_index) > 1000:
            # Remove oldest entries
            oldest_topics = sorted(
                self.cross_reference_index.keys(),
                key=lambda k: len(self.cross_reference_index[k]),
            )[:100]
            for topic in oldest_topics:
                del self.cross_reference_index[topic]

    async def process(
        self, message: Message, context: Dict[str, Any] = None
    ) -> Message:
        """Enhanced processing with synthesis capabilities"""
        # Extract synthesis request
        synthesis_request = await self._parse_synthesis_request(message.content)

        if synthesis_request["type"] == "synthesis":
            # Perform synthesis
            result = await self._synthesize_information(
                topic=synthesis_request["topic"],
                strategy=synthesis_request.get("strategy", "integrate"),
                depth=synthesis_request.get("depth", "comprehensive"),
            )

            # Format response
            response_content = self._format_synthesis_response(result)

            return Message(
                role=self.name,
                content=response_content,
                metadata={
                    "synthesis_result": result,
                    "agent_id": self.agent_id,
                    "request_type": "synthesis",
                },
            )
        else:
            # Use base processing for other requests
            return await super().process(message, context)

    async def _parse_synthesis_request(self, content: str) -> Dict[str, Any]:
        """Parse synthesis request from natural language"""
        prompt = f"""Parse this synthesis request:

Request: "{content}"

Extract:
1. Type (synthesis, comparison, summary, analysis)
2. Topic or subject
3. Strategy if mentioned (integrate, compare, summarize, analyze, evaluate)
4. Depth if mentioned (quick, moderate, comprehensive)

Return as JSON:"""

        try:
            response = await self.llm_client.generate(prompt, max_tokens=200)
            import json

            return json.loads(response)
        except:
            # Default parsing
            return {
                "type": "synthesis",
                "topic": content,
                "strategy": "integrate",
                "depth": "comprehensive",
            }

    def _format_synthesis_response(self, result: Dict[str, Any]) -> str:
        """Format synthesis result into natural language response"""
        if "error" in result:
            return f"I encountered an error during synthesis: {result['error']}"

        synthesis = result.get("synthesis_result", {})
        summary = synthesis.get("integrated_summary", "No summary available")

        # Add insights
        insights = result.get("insights", [])
        if insights:
            summary += "\n\nKey Insights:\n"
            for i, insight in enumerate(insights, 1):
                summary += f"{i}. {insight.get('text', '')}\n"

        # Add confidence indicator
        confidence = result.get("confidence_score", 0)
        if confidence >= 0.8:
            confidence_note = "High confidence"
        elif confidence >= 0.6:
            confidence_note = "Moderate confidence"
        else:
            confidence_note = "Low confidence"

        summary += f"\n\nConfidence: {confidence_note} ({confidence:.1%})"

        return summary

    async def _detect_contradictions(
        self, sources: List[Dict[str, Any]] = None, topic: str = None
    ) -> Dict[str, Any]:
        """Tool method: Detect and analyze contradictions between sources"""
        try:
            if not sources and topic:
                sources = await self._retrieve_sources_for_topic(topic)

            if not sources:
                return {"error": "No sources provided for contradiction detection"}

            contradictions = await self._detect_contradictions_internal(sources)

            return {
                "contradictions_found": len(contradictions),
                "contradictions": contradictions,
                "sources_analyzed": len(sources),
                "timestamp": datetime.now().isoformat(),
            }
        except Exception as e:
            logger.error(f"Contradiction detection failed: {e}")
            return {"error": str(e)}

    async def _generate_insights(
        self, synthesis_data: Dict[str, Any] = None, topic: str = None
    ) -> Dict[str, Any]:
        """Tool method: Generate actionable insights"""
        try:
            if not synthesis_data and topic:
                synthesis_data = await self._synthesize_information(topic)

            if not synthesis_data:
                return {"error": "No data provided for insight generation"}

            insights = await self._generate_insights_internal(
                synthesis_data.get("synthesis_result", {}),
                synthesis_data.get("source_evaluation", {}),
                synthesis_data.get("contradictions", []),
            )

            return {
                "insights": insights,
                "insight_count": len(insights),
                "timestamp": datetime.now().isoformat(),
            }
        except Exception as e:
            logger.error(f"Insight generation failed: {e}")
            return {"error": str(e)}

    async def _evaluate_sources(
        self, sources: List[Dict[str, Any]] = None, topic: str = None
    ) -> Dict[str, Any]:
        """Tool method: Evaluate source credibility and reliability"""
        try:
            if not sources and topic:
                sources = await self._retrieve_sources_for_topic(topic)

            if not sources:
                return {"error": "No sources provided for evaluation"}

            evaluation = await self._evaluate_sources_internal(sources)

            return {
                "evaluation": evaluation,
                "sources_evaluated": len(sources),
                "timestamp": datetime.now().isoformat(),
            }
        except Exception as e:
            logger.error(f"Source evaluation failed: {e}")
            return {"error": str(e)}

    async def _create_comprehensive_summary(
        self,
        sources: List[Dict[str, Any]] = None,
        topic: str = None,
        max_length: int = 500,
    ) -> Dict[str, Any]:
        """Tool method: Create comprehensive summaries from multiple documents"""
        try:
            if not sources and topic:
                sources = await self._retrieve_sources_for_topic(
                    topic, depth="comprehensive"
                )

            if not sources:
                return {"error": "No sources provided for summarization"}

            # Combine all content
            all_content = []
            for i, source in enumerate(sources):
                content = source.get("content", "")
                if content:
                    all_content.append(f"[Document {i+1}] {content[:1000]}")

            combined_text = "\n\n".join(all_content)

            prompt = f"""Create a comprehensive summary of the following documents about '{topic or "the subject"}':

{combined_text}

Requirements:
- Maximum {max_length} words
- Cover all major points
- Maintain factual accuracy
- Organize logically
- Include key statistics or data points

Summary:"""

            summary = await self.llm_client.generate(prompt, max_tokens=max_length * 2)

            # Extract key themes
            themes_prompt = f"Identify 3-5 key themes from this summary: {summary}\nReturn as comma-separated list:"
            themes_response = await self.llm_client.generate(
                themes_prompt, max_tokens=100
            )
            key_themes = [theme.strip() for theme in themes_response.split(",")]

            return {
                "summary": summary,
                "key_themes": key_themes,
                "sources_summarized": len(sources),
                "word_count": len(summary.split()),
                "timestamp": datetime.now().isoformat(),
            }
        except Exception as e:
            logger.error(f"Summary creation failed: {e}")
            return {"error": str(e)}

    async def _cross_reference_information(
        self, topic: str, domains: List[str] = None
    ) -> Dict[str, Any]:
        """Tool method: Cross-reference information across sources and domains"""
        try:
            domains = domains or [
                "product_knowledge",
                "market_research",
                "company_policies",
            ]

            # Retrieve from each domain
            domain_results = {}
            for domain in domains:
                results = await self.retrieve_information(
                    query=topic, filters={"collection": domain}, top_k=5
                )
                domain_results[domain] = results

            # Find common entities/concepts
            common_concepts = await self._find_common_concepts(domain_results)

            # Build cross-reference map
            cross_refs = {}
            for concept in common_concepts:
                cross_refs[concept] = []
                for domain, results in domain_results.items():
                    for result in results:
                        if concept.lower() in result.get("content", "").lower():
                            cross_refs[concept].append(
                                {
                                    "domain": domain,
                                    "source_id": result.get("id", "unknown"),
                                    "relevance": result.get("score", 0),
                                }
                            )

            return {
                "topic": topic,
                "domains_analyzed": domains,
                "common_concepts": common_concepts,
                "cross_references": cross_refs,
                "timestamp": datetime.now().isoformat(),
            }
        except Exception as e:
            logger.error(f"Cross-referencing failed: {e}")
            return {"error": str(e)}

    async def _find_common_concepts(
        self, domain_results: Dict[str, List[Dict[str, Any]]]
    ) -> List[str]:
        """Find common concepts across domains"""
        try:
            all_texts = []
            for domain, results in domain_results.items():
                for result in results:
                    all_texts.append(result.get("content", "")[:300])

            combined = " ".join(all_texts)

            prompt = f"""Extract 5-10 key concepts/entities from this text:

{combined[:2000]}

Return only the concepts as a comma-separated list:"""

            response = await self.llm_client.generate(prompt, max_tokens=150)
            concepts = [c.strip() for c in response.split(",") if c.strip()]

            return concepts[:10]
        except:
            return []

    async def _identify_knowledge_gaps(
        self, topic: str, expected_areas: List[str] = None
    ) -> Dict[str, Any]:
        """Tool method: Identify gaps in knowledge coverage"""
        try:
            # Retrieve existing knowledge
            sources = await self._retrieve_sources_for_topic(
                topic, depth="comprehensive"
            )

            # Define expected knowledge areas
            if not expected_areas:
                expected_areas = [
                    "definition",
                    "benefits",
                    "challenges",
                    "implementation",
                    "costs",
                    "timeline",
                    "requirements",
                    "best_practices",
                ]

            # Analyze coverage
            coverage = {}
            for area in expected_areas:
                coverage[area] = await self._check_area_coverage(area, sources)

            # Identify gaps
            gaps = [area for area, covered in coverage.items() if not covered]
            partial_gaps = [
                area for area, covered in coverage.items() if covered == "partial"
            ]

            return {
                "topic": topic,
                "expected_areas": expected_areas,
                "coverage": coverage,
                "gaps": gaps,
                "partial_coverage": partial_gaps,
                "coverage_percentage": (len(expected_areas) - len(gaps))
                / len(expected_areas)
                * 100,
                "timestamp": datetime.now().isoformat(),
            }
        except Exception as e:
            logger.error(f"Gap identification failed: {e}")
            return {"error": str(e)}

    async def _check_area_coverage(
        self, area: str, sources: List[Dict[str, Any]]
    ) -> str:
        """Check if an area is covered in sources"""
        area_keywords = {
            "definition": ["definition", "what is", "defined as", "refers to"],
            "benefits": ["benefit", "advantage", "positive", "improve"],
            "challenges": ["challenge", "problem", "difficulty", "issue"],
            "implementation": ["implement", "deploy", "execute", "setup"],
            "costs": ["cost", "price", "budget", "expense"],
            "timeline": ["timeline", "schedule", "duration", "timeframe"],
            "requirements": ["require", "need", "prerequisite", "necessary"],
            "best_practices": [
                "best practice",
                "recommendation",
                "should",
                "guideline",
            ],
        }

        keywords = area_keywords.get(area, [area])
        coverage_count = 0

        for source in sources:
            content = source.get("content", "").lower()
            if any(keyword in content for keyword in keywords):
                coverage_count += 1

        if coverage_count >= 3:
            return True
        elif coverage_count >= 1:
            return "partial"
        else:
            return False

    async def _build_knowledge_graph(
        self, topic: str, depth: int = 2
    ) -> Dict[str, Any]:
        """Tool method: Build relationships between information pieces"""
        try:
            # Retrieve sources
            sources = await self._retrieve_sources_for_topic(topic)

            if not sources:
                return {"error": "No sources found to build knowledge graph"}

            # Extract entities and relationships
            nodes = []
            edges = []

            # Central topic node
            nodes.append({"id": "topic", "label": topic, "type": "topic"})

            # Extract entities from each source
            for i, source in enumerate(sources[:10]):  # Limit to 10 sources
                content = source.get("content", "")[:500]

                # Extract entities
                entities = await self._extract_entities(content)

                for entity in entities:
                    entity_id = f"entity_{entity.lower().replace(' ', '_')}"
                    if entity_id not in [n["id"] for n in nodes]:
                        nodes.append(
                            {
                                "id": entity_id,
                                "label": entity,
                                "type": "entity",
                                "source_id": i,
                            }
                        )

                    # Create edge from topic to entity
                    edges.append(
                        {
                            "from": "topic",
                            "to": entity_id,
                            "weight": source.get("score", 0.5),
                        }
                    )

            # Find relationships between entities
            entity_relationships = await self._find_entity_relationships(
                [n for n in nodes if n["type"] == "entity"], sources
            )
            edges.extend(entity_relationships)

            return {
                "topic": topic,
                "nodes": nodes,
                "edges": edges,
                "node_count": len(nodes),
                "edge_count": len(edges),
                "timestamp": datetime.now().isoformat(),
            }
        except Exception as e:
            logger.error(f"Knowledge graph building failed: {e}")
            return {"error": str(e)}

    async def _extract_entities(self, text: str) -> List[str]:
        """Extract key entities from text"""
        try:
            prompt = f"""Extract 3-5 key entities (people, organizations, concepts, products) from:

{text}

Return only entity names as comma-separated list:"""

            response = await self.llm_client.generate(prompt, max_tokens=100)
            entities = [e.strip() for e in response.split(",") if e.strip()]
            return entities[:5]
        except:
            return []

    async def _find_entity_relationships(
        self, entity_nodes: List[Dict[str, Any]], sources: List[Dict[str, Any]]
    ) -> List[Dict[str, Any]]:
        """Find relationships between entities"""
        relationships = []

        # Simple co-occurrence based relationship detection
        for i, entity1 in enumerate(entity_nodes):
            for entity2 in entity_nodes[i + 1 :]:
                # Check if entities co-occur in sources
                cooccurrence = 0
                for source in sources:
                    content = source.get("content", "").lower()
                    if (
                        entity1["label"].lower() in content
                        and entity2["label"].lower() in content
                    ):
                        cooccurrence += 1

                if cooccurrence >= 1:
                    relationships.append(
                        {
                            "from": entity1["id"],
                            "to": entity2["id"],
                            "weight": min(cooccurrence / len(sources), 1.0),
                            "type": "co-occurrence",
                        }
                    )

        return relationships

    async def _compare_information(
        self, sources: List[Dict[str, Any]], topic: str
    ) -> Dict[str, Any]:
        """Compare information across sources"""
        try:
            comparison_aspects = []

            # Prepare comparison matrix
            for i in range(min(len(sources), 5)):
                for j in range(i + 1, min(len(sources), 5)):
                    comparison = await self._compare_two_sources(
                        i, j, sources[i], sources[j]
                    )
                    comparison_aspects.append(comparison)

            # Summarize comparisons
            similarities = [
                c for c in comparison_aspects if not c.get("has_contradiction")
            ]
            differences = [c for c in comparison_aspects if c.get("has_contradiction")]

            return {
                "comparison_summary": f"Compared {len(sources)} sources on '{topic}'",
                "similarities_found": len(similarities),
                "differences_found": len(differences),
                "detailed_comparisons": comparison_aspects[:5],
                "comparison_method": "pairwise_comparison",
            }
        except Exception as e:
            logger.error(f"Comparison failed: {e}")
            return {"error": str(e)}

    async def _summarize_information(
        self, sources: List[Dict[str, Any]], topic: str
    ) -> Dict[str, Any]:
        """Create concise summary preserving key information"""
        try:
            # Extract key sentences from each source
            key_sentences = []
            for source in sources[:10]:
                content = source.get("content", "")
                sentences = content.split(". ")[:3]  # Top 3 sentences
                key_sentences.extend(sentences)

            combined = ". ".join(key_sentences)

            prompt = f"""Create a concise summary about '{topic}' from these key points:

{combined[:2000]}

Requirements:
- 3-5 sentences maximum
- Preserve most important facts
- Clear and direct language

Summary:"""

            summary = await self.llm_client.generate(prompt, max_tokens=200)

            return {
                "concise_summary": summary,
                "sources_summarized": len(sources),
                "summary_method": "extractive_abstractive",
            }
        except Exception as e:
            logger.error(f"Summarization failed: {e}")
            return {"error": str(e)}

    async def _analyze_information(
        self, sources: List[Dict[str, Any]], topic: str
    ) -> Dict[str, Any]:
        """Analyze information for patterns and trends"""
        try:
            # Collect all content
            all_content = " ".join([s.get("content", "")[:500] for s in sources])

            prompt = f"""Analyze the following information about '{topic}':

{all_content[:2000]}

Identify:
1. Key patterns or trends
2. Recurring themes
3. Numerical data or statistics
4. Temporal patterns (if any)
5. Causal relationships

Provide structured analysis:"""

            analysis = await self.llm_client.generate(prompt, max_tokens=400)

            return {
                "analysis": analysis,
                "sources_analyzed": len(sources),
                "analysis_method": "llm_pattern_detection",
            }
        except Exception as e:
            logger.error(f"Analysis failed: {e}")
            return {"error": str(e)}

    async def _evaluate_information(
        self, sources: List[Dict[str, Any]], topic: str
    ) -> Dict[str, Any]:
        """Evaluate information quality and reliability"""
        try:
            evaluation = await self._evaluate_sources_internal(sources)

            # Additional quality metrics
            content_lengths = [len(s.get("content", "")) for s in sources]
            avg_length = (
                sum(content_lengths) / len(content_lengths) if content_lengths else 0
            )

            # Diversity score
            source_types = set(s.get("collection", "unknown") for s in sources)
            diversity_score = len(source_types) / max(len(sources), 1)

            return {
                "quality_evaluation": evaluation,
                "average_content_length": avg_length,
                "source_diversity": diversity_score,
                "total_sources": len(sources),
                "evaluation_method": "multi_factor_assessment",
            }
        except Exception as e:
            logger.error(f"Evaluation failed: {e}")
            return {"error": str(e)}
