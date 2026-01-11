# src/rag/utils/query_rewriter.py
"""
Query rewriting and expansion utilities for improved RAG retrieval.
"""
import asyncio
import json
import logging
import re
from datetime import datetime, timedelta
from enum import Enum
from typing import Any, Dict, List, Optional, Tuple, Union

from src.config.logging import get_logger
from src.core.exceptions import QueryProcessingError
from src.utils.helpers import format_helpers
from src.utils.llm.client import LLMClient

logger = get_logger(__name__)


class QueryType(Enum):
    """Types of queries for classification"""

    FACTUAL = "factual"
    ANALYTICAL = "analytical"
    COMPARATIVE = "comparative"
    TEMPORAL = "temporal"
    SPATIAL = "spatial"
    CAUSAL = "causal"
    PROCEDURAL = "procedural"
    OPINION = "opinion"
    GENERIC = "generic"


class QueryIntent(Enum):
    """Query intent classification"""

    INFORMATION_RETRIEVAL = "information_retrieval"
    RECOMMENDATION = "recommendation"
    DECISION_SUPPORT = "decision_support"
    PROBLEM_SOLVING = "problem_solving"
    EXPLANATION = "explanation"
    COMPARISON = "comparison"
    PREDICTION = "prediction"
    CREATION = "creation"


class QueryRewriter:
    """
    Rewrites user queries to improve RAG retrieval effectiveness.
    Handles query decomposition, clarification, and optimization.
    """

    def __init__(
        self,
        llm_client: Optional[LLMClient] = None,
        enable_decomposition: bool = True,
        enable_clarification: bool = True,
        max_subqueries: int = 5,
    ):
        self.llm_client = llm_client
        self.enable_decomposition = enable_decomposition
        self.enable_clarification = enable_clarification
        self.max_subqueries = max_subqueries

        # Query patterns for classification
        self.query_patterns = {
            QueryType.FACTUAL: [
                r"what (is|are)",
                r"who (is|are)",
                r"when (did|does)",
                r"where (is|are)",
                r"how (much|many|often)",
                r"define",
                r"explain",
            ],
            QueryType.COMPARATIVE: [
                r"compare",
                r"vs\.",
                r"versus",
                r"difference between",
                r"better than",
                r"worse than",
            ],
            QueryType.TEMPORAL: [
                r"since",
                r"until",
                r"before",
                r"after",
                r"during",
                r"last (year|month|week)",
                r"next (year|month|week)",
                r"trend",
            ],
            QueryType.PROCEDURAL: [
                r"how to",
                r"step by step",
                r"procedure",
                r"process",
                r"instructions",
            ],
        }

        # Domain-specific rewriting rules for paper company
        self.domain_rules = {
            "product": {
                "patterns": [r"paper", r"cardstock", r"envelope", r"stationery"],
                "expansions": ["specifications", "features", "applications", "grades"],
            },
            "pricing": {
                "patterns": [r"price", r"cost", r"quote", r"estimate"],
                "expansions": ["discount", "bulk pricing", "shipping cost", "tax"],
            },
            "order": {
                "patterns": [r"order", r"ship", r"deliver", r"track"],
                "expansions": ["status", "timeline", "tracking", "fulfillment"],
            },
            "quality": {
                "patterns": [r"quality", r"durability", r"strength", r"thickness"],
                "expansions": ["standards", "certifications", "testing", "guarantee"],
            },
            "sustainability": {
                "patterns": [r"eco", r"green", r"sustainable", r"recycl"],
                "expansions": ["certifications", "sourcing", "environmental impact"],
            },
        }

        # Query history for context
        self.query_history: List[Dict[str, Any]] = []
        self.max_history_size = 100

        logger.info("QueryRewriter initialized")

    async def rewrite_query(
        self,
        query: str,
        context: Optional[Dict[str, Any]] = None,
        user_id: Optional[str] = None,
        conversation_history: Optional[List[Dict[str, Any]]] = None,
    ) -> Dict[str, Any]:
        """
        Rewrite a query for better retrieval.

        Args:
            query: Original user query
            context: Additional context (user preferences, domain, etc.)
            user_id: User identifier for personalization
            conversation_history: Previous conversation messages

        Returns:
            Dictionary containing rewritten queries and metadata
        """
        try:
            logger.info(f"Rewriting query: {query[:100]}...")

            # Classify query
            query_type = self._classify_query_type(query)
            query_intent = await self._classify_query_intent(query, context)

            # Apply domain-specific rewriting
            domain_optimized = self._apply_domain_rules(query, context)

            # Decompose if needed
            subqueries = []
            if self.enable_decomposition:
                subqueries = await self._decompose_query(
                    query, query_type, query_intent, context
                )

            # Generate clarification questions if needed
            clarification_questions = []
            if self.enable_clarification:
                clarification_questions = await self._generate_clarification_questions(
                    query, query_type, context
                )

            # Generate alternative formulations
            alternatives = await self._generate_alternatives(query, query_type, context)

            # Build result
            result = {
                "original_query": query,
                "rewritten_query": domain_optimized,
                "query_type": query_type.value,
                "query_intent": query_intent.value if query_intent else None,
                "subqueries": subqueries[: self.max_subqueries],
                "alternatives": alternatives,
                "clarification_questions": clarification_questions,
                "domain_tags": self._extract_domain_tags(query),
                "complexity_score": self._calculate_complexity(query),
                "requires_clarification": len(clarification_questions) > 0,
                "timestamp": datetime.utcnow().isoformat(),
                "metadata": {
                    "user_id": user_id,
                    "context": context or {},
                    "conversation_length": len(conversation_history)
                    if conversation_history
                    else 0,
                },
            }

            # Update history
            self._update_query_history(query, result)

            logger.info(
                f"Query rewritten successfully. Type: {query_type.value}, "
                f"Subqueries: {len(subqueries)}, "
                f"Alternatives: {len(alternatives)}"
            )

            return result

        except Exception as e:
            logger.error(f"Error rewriting query: {e}")
            raise QueryProcessingError(f"Failed to rewrite query: {str(e)}")

    def _classify_query_type(self, query: str) -> QueryType:
        """Classify query type based on patterns"""
        query_lower = query.lower()

        for query_type, patterns in self.query_patterns.items():
            for pattern in patterns:
                if re.search(pattern, query_lower):
                    return query_type

        # Check for analytical queries (often contain "why", "analyze", etc.)
        analytical_indicators = ["why", "analyze", "evaluate", "assess", "interpret"]
        if any(indicator in query_lower for indicator in analytical_indicators):
            return QueryType.ANALYTICAL

        return QueryType.GENERIC

    async def _classify_query_intent(
        self, query: str, context: Optional[Dict[str, Any]] = None
    ) -> Optional[QueryIntent]:
        """Classify query intent using LLM or rules"""
        if not self.llm_client:
            return self._classify_intent_rules(query)

        try:
            prompt = f"""
            Classify the intent of this query: "{query}"
            
            Available intents:
            - information_retrieval: Looking for specific information
            - recommendation: Seeking suggestions or recommendations
            - decision_support: Need help making a decision
            - problem_solving: Trying to solve a specific problem
            - explanation: Want an explanation of something
            - comparison: Comparing multiple options
            - prediction: Asking for predictions or forecasts
            - creation: Wanting to create something
            
            Context: {context or 'No context provided'}
            
            Return only the intent name from the list above.
            """

            response = await self.llm_client.complete(prompt, temperature=0.1)

            try:
                return QueryIntent(response.strip().lower())
            except ValueError:
                return self._classify_intent_rules(query)

        except Exception as e:
            logger.warning(
                f"LLM intent classification failed: {e}. Falling back to rules."
            )
            return self._classify_intent_rules(query)

    def _classify_intent_rules(self, query: str) -> QueryIntent:
        """Classify intent using rule-based approach"""
        query_lower = query.lower()

        intent_keywords = {
            QueryIntent.RECOMMENDATION: [
                "recommend",
                "suggest",
                "best",
                "good",
                "which one should",
                "what would you recommend",
                "looking for",
            ],
            QueryIntent.DECISION_SUPPORT: [
                "should i",
                "which is better",
                "choose between",
                "decision",
                "help me decide",
            ],
            QueryIntent.PROBLEM_SOLVING: [
                "problem",
                "issue",
                "error",
                "fix",
                "solve",
                "troubleshoot",
                "not working",
            ],
            QueryIntent.COMPARISON: [
                "compare",
                "vs",
                "versus",
                "difference",
                "pros and cons",
                "advantages disadvantages",
            ],
            QueryIntent.PREDICTION: [
                "predict",
                "forecast",
                "future",
                "will",
                "going to happen",
                "likely",
            ],
            QueryIntent.CREATION: [
                "create",
                "make",
                "build",
                "design",
                "develop",
                "write",
            ],
            QueryIntent.EXPLANATION: [
                "explain",
                "how does",
                "why does",
                "work",
                "mechanism",
                "process",
            ],
        }

        for intent, keywords in intent_keywords.items():
            for keyword in keywords:
                if keyword in query_lower:
                    return intent

        return QueryIntent.INFORMATION_RETRIEVAL

    def _apply_domain_rules(
        self, query: str, context: Optional[Dict[str, Any]] = None
    ) -> str:
        """Apply domain-specific rewriting rules"""
        query_lower = query.lower()
        rewritten_parts = []

        # Track which domains have been matched
        matched_domains = set()

        for domain, rules in self.domain_rules.items():
            # Check if domain patterns match
            domain_matched = False
            for pattern in rules["patterns"]:
                if re.search(pattern, query_lower, re.IGNORECASE):
                    domain_matched = True
                    matched_domains.add(domain)
                    break

            # If domain matched, add expansions
            if domain_matched and "expansions" in rules:
                # Add domain-specific expansions
                for expansion in rules["expansions"]:
                    if expansion not in query_lower:
                        rewritten_parts.append(expansion)

        # If no domain expansions, return original query
        if not rewritten_parts:
            return query

        # Add expansions to query
        expanded_query = query
        if rewritten_parts:
            expansions_str = " ".join(rewritten_parts[:3])  # Limit to 3 expansions
            expanded_query = f"{query} {expansions_str}"

        # Apply business-specific transformations
        expanded_query = self._apply_business_transformations(expanded_query)

        return expanded_query.strip()

    def _apply_business_transformations(self, query: str) -> str:
        """Apply business-specific query transformations"""
        transformations = {
            # Map informal terms to formal product names
            r"\bthick paper\b": "cardstock",
            r"\bthin paper\b": "bond paper",
            r"\bwriting paper\b": "stationery",
            r"\bprinting paper\b": "copy paper",
            r"\bwrapping paper\b": "gift wrap",
            # Expand abbreviations
            r"\bgsm\b": "gram per square meter",
            r"\blbs\b": "pound",
            r"\bcoated\b": "coated finish",
            r"\buncoated\b": "uncoated finish",
            # Add quality indicators
            r"\bpaper\b(?!.*(quality|grade|type))": r"paper quality",
            r"\bcardstock\b(?!.*(weight|thickness))": r"cardstock weight",
        }

        transformed = query
        for pattern, replacement in transformations.items():
            transformed = re.sub(pattern, replacement, transformed, flags=re.IGNORECASE)

        return transformed

    async def _decompose_query(
        self,
        query: str,
        query_type: QueryType,
        query_intent: QueryIntent,
        context: Optional[Dict[str, Any]] = None,
    ) -> List[str]:
        """Decompose complex query into subqueries"""
        if query_type in [QueryType.FACTUAL, QueryType.GENERIC]:
            # Simple queries don't need decomposition
            return []

        if not self.llm_client:
            return self._decompose_query_rules(query, query_type)

        try:
            prompt = f"""
            Decompose this query into simpler subqueries that can be answered independently:
            Query: "{query}"
            Query Type: {query_type.value}
            Query Intent: {query_intent.value}
            
            Context: {context or 'No context'}
            
            Guidelines:
            1. Break down complex questions into 2-5 simpler questions
            2. Each subquery should be answerable independently
            3. Maintain the original intent
            4. Use clear, specific language
            5. Focus on information retrieval aspects
            
            Return each subquery on a new line, prefixed with "- "
            """

            response = await self.llm_client.complete(prompt, temperature=0.3)

            # Parse response
            subqueries = []
            for line in response.strip().split("\n"):
                line = line.strip()
                if line.startswith("- "):
                    subquery = line[2:].strip()
                    if subquery:
                        subqueries.append(subquery)

            # Limit number of subqueries
            return subqueries[: self.max_subqueries]

        except Exception as e:
            logger.warning(f"LLM decomposition failed: {e}. Falling back to rules.")
            return self._decompose_query_rules(query, query_type)

    def _decompose_query_rules(self, query: str, query_type: QueryType) -> List[str]:
        """Rule-based query decomposition"""
        subqueries = []
        query_lower = query.lower()

        if query_type == QueryType.COMPARATIVE:
            # Extract items being compared
            comparisons = re.findall(
                r"compare\s+(.+?)\s+(?:and|with|to)\s+(.+)", query_lower
            )
            if comparisons:
                item1, item2 = comparisons[0]
                subqueries.extend(
                    [
                        f"What are the features of {item1.strip()}?",
                        f"What are the features of {item2.strip()}?",
                        f"What are the differences between {item1.strip()} and {item2.strip()}?",
                    ]
                )

        elif query_type == QueryType.PROCEDURAL:
            # Break down procedural questions
            if "how to" in query_lower:
                base_query = query_lower.replace("how to", "").strip()
                subqueries.extend(
                    [
                        f"What are the requirements for {base_query}?",
                        f"What are the steps for {base_query}?",
                        f"What are common mistakes in {base_query}?",
                    ]
                )

        elif query_type == QueryType.ANALYTICAL:
            # Break down analytical questions
            if "why" in query_lower:
                base_query = query_lower.replace("why", "").strip()
                subqueries.extend(
                    [
                        f"What are the causes of {base_query}?",
                        f"What are the effects of {base_query}?",
                        f"What solutions exist for {base_query}?",
                    ]
                )

        # If no rule-based decomposition, try simple splitting
        if not subqueries and len(query.split()) > 10:
            # Split long queries into clauses
            clauses = re.split(r"\band\b|\bor\b|,", query)
            subqueries = [
                clause.strip() for clause in clauses if len(clause.strip()) > 10
            ]

        return subqueries[: self.max_subqueries]

    async def _generate_clarification_questions(
        self,
        query: str,
        query_type: QueryType,
        context: Optional[Dict[str, Any]] = None,
    ) -> List[str]:
        """Generate clarification questions for ambiguous queries"""
        if query_type not in [QueryType.GENERIC, QueryType.ANALYTICAL]:
            return []

        if not self.llm_client:
            return self._generate_clarification_rules(query)

        try:
            prompt = f"""
            Generate clarification questions for this ambiguous query:
            Query: "{query}"
            
            The query might be ambiguous or need more context. Generate 1-3 clarification questions
            that would help provide a better answer.
            
            Focus on:
            1. Specificity - what exact information is needed
            2. Context - what constraints or preferences exist
            3. Scope - what aspects are most important
            
            Return each question on a new line, prefixed with "- "
            """

            response = await self.llm_client.complete(prompt, temperature=0.4)

            # Parse response
            questions = []
            for line in response.strip().split("\n"):
                line = line.strip()
                if line.startswith("- "):
                    question = line[2:].strip()
                    if question:
                        questions.append(question)

            return questions[:3]  # Max 3 clarification questions

        except Exception as e:
            logger.warning(f"LLM clarification generation failed: {e}")
            return self._generate_clarification_rules(query)

    def _generate_clarification_rules(self, query: str) -> List[str]:
        """Rule-based clarification question generation"""
        questions = []
        query_lower = query.lower()

        # Check for ambiguous terms
        ambiguous_terms = {
            "best": [
                "What criteria are important for 'best'? (Price, quality, sustainability, etc.)"
            ],
            "good": ["What specific requirements do you have?"],
            "cheap": ["What is your budget range?"],
            "fast": ["What is your timeframe?"],
            "easy": ["What is your experience level?"],
        }

        for term, clarifications in ambiguous_terms.items():
            if term in query_lower:
                questions.extend(clarifications)

        # Check for missing context
        if "paper" in query_lower and not any(
            term in query_lower for term in ["type", "kind", "for"]
        ):
            questions.append(
                "What will the paper be used for? (Printing, writing, packaging, etc.)"
            )

        if "price" in query_lower and not any(
            term in query_lower for term in ["quantity", "amount", "how much"]
        ):
            questions.append("What quantity do you need?")

        return questions[:3]

    async def _generate_alternatives(
        self,
        query: str,
        query_type: QueryType,
        context: Optional[Dict[str, Any]] = None,
    ) -> List[str]:
        """Generate alternative query formulations"""
        alternatives = []

        # Add basic alternatives
        alternatives.append(query)  # Original is always first alternative

        # Generate synonyms-based alternatives
        synonyms_alternatives = self._generate_synonym_alternatives(query)
        alternatives.extend(synonyms_alternatives)

        # Generate rephrased alternatives using LLM if available
        if self.llm_client:
            llm_alternatives = await self._generate_llm_alternatives(query, query_type)
            alternatives.extend(llm_alternatives)
        else:
            # Rule-based rephrasing
            rule_alternatives = self._generate_rule_alternatives(query, query_type)
            alternatives.extend(rule_alternatives)

        # Remove duplicates while preserving order
        seen = set()
        unique_alternatives = []
        for alt in alternatives:
            if alt not in seen and len(alt) > 5:  # Filter very short alternatives
                seen.add(alt)
                unique_alternatives.append(alt)

        return unique_alternatives[:10]  # Limit to 10 alternatives

    def _generate_synonym_alternatives(self, query: str) -> List[str]:
        """Generate alternatives using synonyms"""
        # Domain-specific synonym mapping for paper company
        synonym_map = {
            "paper": ["cardstock", "stationery", "sheet", "folio"],
            "price": ["cost", "rate", "fee", "charge", "quotation"],
            "quality": ["grade", "standard", "caliber", "excellence"],
            "order": ["purchase", "request", "booking", "reservation"],
            "delivery": ["shipping", "dispatch", "transport", "fulfillment"],
            "product": ["item", "goods", "merchandise", "material"],
            "specifications": ["specs", "details", "features", "properties"],
            "sustainable": ["eco-friendly", "green", "environmental", "recyclable"],
        }

        alternatives = []
        query_lower = query.lower()

        for term, synonyms in synonym_map.items():
            if term in query_lower:
                for synonym in synonyms:
                    alternative = re.sub(
                        r"\b" + re.escape(term) + r"\b",
                        synonym,
                        query_lower,
                        flags=re.IGNORECASE,
                    )
                    alternatives.append(alternative.capitalize())

        return alternatives

    async def _generate_llm_alternatives(
        self, query: str, query_type: QueryType
    ) -> List[str]:
        """Generate alternatives using LLM"""
        try:
            prompt = f"""
            Generate 3-5 alternative ways to ask this query for better information retrieval:
            Original query: "{query}"
            Query type: {query_type.value}
            
            Guidelines:
            1. Create variations that might retrieve different but relevant information
            2. Include both broader and narrower formulations
            3. Use different terminology while maintaining the same intent
            4. Consider different user perspectives (beginner vs expert)
            
            Return each alternative on a new line, prefixed with "- "
            """

            response = await self.llm_client.complete(prompt, temperature=0.5)

            # Parse response
            alternatives = []
            for line in response.strip().split("\n"):
                line = line.strip()
                if line.startswith("- "):
                    alternative = line[2:].strip()
                    if alternative:
                        alternatives.append(alternative)

            return alternatives

        except Exception as e:
            logger.warning(f"LLM alternative generation failed: {e}")
            return []

    def _generate_rule_alternatives(
        self, query: str, query_type: QueryType
    ) -> List[str]:
        """Generate alternatives using rule-based transformations"""
        alternatives = []

        # Question formulation variations
        question_words = ["What", "How", "When", "Where", "Why", "Which"]

        if query.endswith("?"):
            query_base = query.rstrip("?").strip()

            # Reformulate with different question words
            for word in question_words:
                if not query_base.startswith(word):
                    alternatives.append(f"{word} {query_base.lower()}?")

            # Add statement form
            alternatives.append(f"Information about {query_base.lower()}.")

        # Add specificity variations
        if query_type == QueryType.GENERIC:
            # Try to make generic queries more specific
            if "paper" in query.lower():
                alternatives.append(f"{query} types and specifications")
                alternatives.append(f"{query} for different applications")

        return alternatives

    def _extract_domain_tags(self, query: str) -> List[str]:
        """Extract domain-specific tags from query"""
        tags = []
        query_lower = query.lower()

        # Map query to domain tags
        domain_mapping = {
            "product": ["paper", "cardstock", "envelope", "stationery", "folio"],
            "pricing": ["price", "cost", "quote", "estimate", "budget"],
            "order": ["order", "purchase", "buy", "cart", "checkout"],
            "shipping": ["ship", "deliver", "delivery", "transport", "logistics"],
            "quality": [
                "quality",
                "grade",
                "standard",
                "specification",
                "certification",
            ],
            "sustainability": ["sustainable", "eco", "green", "recycle", "environment"],
            "customer": ["account", "profile", "history", "preference", "service"],
            "technical": ["gsm", "weight", "thickness", "coating", "finish"],
        }

        for domain, keywords in domain_mapping.items():
            if any(keyword in query_lower for keyword in keywords):
                tags.append(domain)

        return list(set(tags))  # Remove duplicates

    def _calculate_complexity(self, query: str) -> float:
        """Calculate query complexity score (0-1)"""
        # Factors for complexity
        factors = {
            "word_count": min(len(query.split()) / 50, 1.0),  # Max 50 words = 1.0
            "sentence_count": min(
                query.count(".") + query.count("?") + query.count("!"), 3
            )
            / 3,
            "domain_terms": len(self._extract_domain_tags(query))
            / 5,  # Max 5 domains = 1.0
            "has_comparison": 0.3
            if any(term in query.lower() for term in ["compare", "vs", "versus"])
            else 0,
            "has_condition": 0.2
            if any(term in query.lower() for term in ["if", "when", "unless"])
            else 0,
        }

        # Weighted average
        weights = {
            "word_count": 0.3,
            "sentence_count": 0.2,
            "domain_terms": 0.3,
            "has_comparison": 0.1,
            "has_condition": 0.1,
        }

        complexity = sum(factors[factor] * weights[factor] for factor in factors)

        return min(complexity, 1.0)

    def _update_query_history(self, original_query: str, result: Dict[str, Any]):
        """Update query history"""
        history_entry = {
            "original_query": original_query,
            "rewritten_query": result["rewritten_query"],
            "query_type": result["query_type"],
            "timestamp": result["timestamp"],
            "complexity": result["complexity_score"],
            "domain_tags": result["domain_tags"],
        }

        self.query_history.append(history_entry)

        # Limit history size
        if len(self.query_history) > self.max_history_size:
            self.query_history = self.query_history[-self.max_history_size :]

    async def get_similar_queries(
        self, query: str, limit: int = 5
    ) -> List[Dict[str, Any]]:
        """Find similar queries from history"""
        if not self.query_history:
            return []

        # Simple similarity based on shared domain tags
        current_tags = set(self._extract_domain_tags(query))

        similar_queries = []
        for entry in self.query_history:
            entry_tags = set(entry.get("domain_tags", []))

            # Calculate Jaccard similarity
            if current_tags and entry_tags:
                similarity = len(current_tags.intersection(entry_tags)) / len(
                    current_tags.union(entry_tags)
                )

                if similarity > 0.3:  # Threshold
                    similar_queries.append({**entry, "similarity_score": similarity})

        # Sort by similarity and limit
        similar_queries.sort(key=lambda x: x.get("similarity_score", 0), reverse=True)

        return similar_queries[:limit]

    async def analyze_query_patterns(self) -> Dict[str, Any]:
        """Analyze query patterns from history"""
        if not self.query_history:
            return {"message": "No query history available"}

        # Count query types
        type_counts = {}
        tag_counts = {}
        complexity_scores = []

        for entry in self.query_history:
            # Query type counts
            q_type = entry.get("query_type", "unknown")
            type_counts[q_type] = type_counts.get(q_type, 0) + 1

            # Domain tag counts
            for tag in entry.get("domain_tags", []):
                tag_counts[tag] = tag_counts.get(tag, 0) + 1

            # Complexity scores
            complexity_scores.append(entry.get("complexity", 0))

        # Calculate statistics
        avg_complexity = (
            sum(complexity_scores) / len(complexity_scores) if complexity_scores else 0
        )

        return {
            "total_queries": len(self.query_history),
            "query_type_distribution": type_counts,
            "domain_tag_distribution": tag_counts,
            "average_complexity": avg_complexity,
            "most_common_tags": sorted(
                tag_counts.items(), key=lambda x: x[1], reverse=True
            )[:5],
            "analysis_timestamp": datetime.utcnow().isoformat(),
        }

    def clear_history(self):
        """Clear query history"""
        self.query_history.clear()
        logger.info("Query history cleared")

    async def close(self):
        """Cleanup resources"""
        if self.llm_client:
            await self.llm_client.close()
        logger.info("QueryRewriter closed")


class QueryExpander:
    """
    Expands queries with related terms, synonyms, and context.
    Enhances recall in RAG systems.
    """

    def __init__(
        self,
        llm_client: Optional[LLMClient] = None,
        expansion_factor: float = 1.5,
        include_synonyms: bool = True,
        include_related: bool = True,
        include_context: bool = True,
    ):
        self.llm_client = llm_client
        self.expansion_factor = expansion_factor
        self.include_synonyms = include_synonyms
        self.include_related = include_related
        self.include_context = include_context

        # Domain-specific expansion knowledge base
        self.domain_knowledge = {
            "paper_types": [
                "bond paper",
                "copy paper",
                "cardstock",
                "kraft paper",
                "recycled paper",
                "glossy paper",
                "matte paper",
                "textured paper",
                "watercolor paper",
                "tracing paper",
                "vellum",
                "parchment",
                "newsprint",
                "construction paper",
            ],
            "paper_properties": [
                "weight",
                "thickness",
                "gsm",
                "brightness",
                "opacity",
                "smoothness",
                "porosity",
                "stiffness",
                "tear strength",
                "burst strength",
                "folding endurance",
            ],
            "paper_applications": [
                "printing",
                "writing",
                "packaging",
                "art",
                "crafts",
                "office use",
                "industrial use",
                "commercial printing",
                "personal use",
                "educational",
            ],
            "sustainability_terms": [
                "FSC certified",
                "recycled content",
                "biodegradable",
                "carbon neutral",
                "sustainable forestry",
                "eco-label",
                "environmental impact",
                "life cycle assessment",
            ],
            "business_terms": [
                "bulk pricing",
                "volume discount",
                "MOQ",
                "lead time",
                "delivery schedule",
                "payment terms",
                "warranty",
                "return policy",
                "customer support",
                "technical specifications",
            ],
        }

        # Synonym dictionaries for paper domain
        self.synonym_dict = {
            "paper": ["sheet", "folio", "leaf", "page", "stationery"],
            "cardstock": ["cover stock", "paperboard", "heavy paper", "thick paper"],
            "envelope": ["mailer", "wrapper", "packet", "sleeve"],
            "price": ["cost", "rate", "charge", "fee", "quotation"],
            "quality": ["grade", "standard", "caliber", "excellence", "superiority"],
            "sustainable": [
                "eco-friendly",
                "green",
                "environmentally friendly",
                "ecological",
            ],
            "durable": ["strong", "sturdy", "long-lasting", "resilient", "tough"],
        }

        # Related term mappings
        self.related_terms = {
            "paper": [
                "printer",
                "ink",
                "toner",
                "copier",
                "stationery",
                "office supplies",
            ],
            "cardstock": [
                "invitation",
                "business card",
                "brochure",
                "poster",
                "signage",
            ],
            "envelope": ["mailing", "shipping", "packaging", "address", "postage"],
            "recycled": [
                "sustainability",
                "environment",
                "conservation",
                "waste reduction",
            ],
            "coated": ["glossy", "matte", "finish", "surface treatment", "lamination"],
        }

        logger.info("QueryExpander initialized")

    async def expand_query(
        self,
        query: str,
        expansion_type: str = "balanced",
        max_expansions: int = 10,
        context: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        """
        Expand a query with related terms and synonyms.

        Args:
            query: Original query to expand
            expansion_type: Type of expansion ("aggressive", "balanced", "conservative")
            max_expansions: Maximum number of expansion terms to add
            context: Additional context for expansion

        Returns:
            Dictionary containing expanded queries and metadata
        """
        try:
            logger.info(f"Expanding query: {query[:100]}...")

            # Parse query
            original_terms = self._extract_terms(query)

            # Apply expansion strategy
            expansion_terms = []

            if self.include_synonyms:
                synonym_terms = self._expand_with_synonyms(original_terms)
                expansion_terms.extend(synonym_terms)

            if self.include_related:
                related_terms = self._expand_with_related_terms(original_terms)
                expansion_terms.extend(related_terms)

            if self.include_context and context:
                context_terms = await self._expand_with_context(query, context)
                expansion_terms.extend(context_terms)

            # Apply expansion type
            filtered_terms = self._filter_by_expansion_type(
                expansion_terms, expansion_type, max_expansions
            )

            # Generate expanded queries
            expanded_queries = self._generate_expanded_queries(query, filtered_terms)

            # Calculate metrics
            expansion_metrics = self._calculate_expansion_metrics(
                original_terms, filtered_terms
            )

            result = {
                "original_query": query,
                "expanded_queries": expanded_queries,
                "expansion_terms": filtered_terms,
                "expansion_type": expansion_type,
                "expansion_metrics": expansion_metrics,
                "original_term_count": len(original_terms),
                "expansion_term_count": len(filtered_terms),
                "timestamp": datetime.utcnow().isoformat(),
                "context_used": context is not None,
            }

            logger.info(
                f"Query expanded successfully. "
                f"Original terms: {len(original_terms)}, "
                f"Expanded terms: {len(filtered_terms)}"
            )

            return result

        except Exception as e:
            logger.error(f"Error expanding query: {e}")
            raise QueryProcessingError(f"Failed to expand query: {str(e)}")

    def _extract_terms(self, query: str) -> List[str]:
        """Extract meaningful terms from query"""
        # Convert to lowercase and remove punctuation
        clean_query = re.sub(r"[^\w\s]", " ", query.lower())

        # Split into words
        words = clean_query.split()

        # Remove stop words (simplified list)
        stop_words = {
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
            "about",
            "as",
            "is",
            "are",
            "was",
            "were",
            "be",
            "been",
            "being",
            "have",
            "has",
            "had",
            "do",
            "does",
            "did",
            "will",
            "would",
            "should",
            "could",
            "can",
            "may",
            "might",
            "must",
            "shall",
        }

        # Filter stop words and short words
        terms = [word for word in words if word not in stop_words and len(word) > 2]

        return terms

    def _expand_with_synonyms(self, terms: List[str]) -> List[str]:
        """Expand terms with synonyms"""
        synonyms = []

        for term in terms:
            # Check direct synonyms
            if term in self.synonym_dict:
                synonyms.extend(self.synonym_dict[term])

            # Check plural forms
            if term.endswith("s"):
                singular = term.rstrip("s")
                if singular in self.synonym_dict:
                    synonyms.extend([f"{s}s" for s in self.synonym_dict[singular]])

        return list(set(synonyms))  # Remove duplicates

    def _expand_with_related_terms(self, terms: List[str]) -> List[str]:
        """Expand with related terms"""
        related = []

        for term in terms:
            # Check related terms mapping
            if term in self.related_terms:
                related.extend(self.related_terms[term])

            # Check domain knowledge
            for category, category_terms in self.domain_knowledge.items():
                if term in category_terms:
                    # Add other terms from the same category
                    related.extend([t for t in category_terms if t != term])

        return list(set(related))

    async def _expand_with_context(
        self, query: str, context: Dict[str, Any]
    ) -> List[str]:
        """Expand query based on context"""
        context_terms = []

        # Extract terms from context
        if isinstance(context, dict):
            # Business context terms
            if context.get("business_type"):
                context_terms.append(context["business_type"])

            if context.get("industry"):
                context_terms.append(context["industry"])

            if context.get("use_case"):
                context_terms.append(context["use_case"])

            # User preferences
            if context.get("preferences"):
                prefs = context["preferences"]
                if isinstance(prefs, dict):
                    for key, value in prefs.items():
                        if value and isinstance(value, (str, bool)):
                            context_terms.append(f"{key}_{value}")

            # Geographic context
            if context.get("location"):
                context_terms.append(context["location"])

            # Temporal context
            if context.get("timeframe"):
                context_terms.append(context["timeframe"])

        # Use LLM for contextual expansion if available
        if self.llm_client:
            llm_terms = await self._expand_with_llm_context(query, context)
            context_terms.extend(llm_terms)

        return list(set(context_terms))

    async def _expand_with_llm_context(
        self, query: str, context: Dict[str, Any]
    ) -> List[str]:
        """Use LLM to generate context-aware expansion terms"""
        try:
            prompt = f"""
            Given this query and context, generate relevant expansion terms:
            
            Query: "{query}"
            
            Context: {json.dumps(context, indent=2)}
            
            Generate 5-10 expansion terms that are contextually relevant to the query.
            Consider:
            1. Industry-specific terminology
            2. User needs based on context
            3. Related products/services
            4. Business considerations
            
            Return each term on a new line, no numbering or bullet points.
            """

            response = await self.llm_client.complete(prompt, temperature=0.3)

            # Parse response
            terms = []
            for line in response.strip().split("\n"):
                term = line.strip()
                if term and len(term) > 2:
                    terms.append(term.lower())

            return terms[:10]  # Limit to 10 terms

        except Exception as e:
            logger.warning(f"LLM context expansion failed: {e}")
            return []

    def _filter_by_expansion_type(
        self, terms: List[str], expansion_type: str, max_terms: int
    ) -> List[str]:
        """Filter expansion terms based on expansion type"""
        if not terms:
            return []

        # Different filtering strategies
        if expansion_type == "conservative":
            # Only include high-confidence expansions
            # For now, just limit number
            return terms[: max(3, max_terms // 3)]

        elif expansion_type == "aggressive":
            # Include all expansions up to limit
            return terms[:max_terms]

        else:  # balanced (default)
            # Moderate expansion
            balanced_limit = min(len(terms), max_terms)
            return terms[:balanced_limit]

    def _generate_expanded_queries(
        self, original_query: str, expansion_terms: List[str]
    ) -> List[str]:
        """Generate multiple expanded query variations"""
        if not expansion_terms:
            return [original_query]

        expanded_queries = []

        # 1. Original query with all expansions
        if expansion_terms:
            all_expansions = " ".join(expansion_terms)
            expanded_queries.append(f"{original_query} {all_expansions}")

        # 2. Original query with top expansions
        if len(expansion_terms) > 3:
            top_expansions = " ".join(expansion_terms[:3])
            expanded_queries.append(f"{original_query} {top_expansions}")

        # 3. Query-focused expansions (one per domain)
        domain_expansions = self._group_by_domain(expansion_terms)
        for domain, terms in domain_expansions.items():
            if terms:
                domain_query = f"{original_query} {' '.join(terms[:2])}"
                expanded_queries.append(domain_query)

        # 4. Boolean query expansions
        boolean_queries = self._generate_boolean_queries(
            original_query, expansion_terms
        )
        expanded_queries.extend(boolean_queries)

        # Remove duplicates and ensure original is first
        unique_queries = []
        seen = set()

        # Always include original first
        unique_queries.append(original_query)
        seen.add(original_query.lower())

        for query in expanded_queries:
            if query.lower() not in seen:
                unique_queries.append(query)
                seen.add(query.lower())

        return unique_queries[:10]  # Limit to 10 queries

    def _group_by_domain(self, terms: List[str]) -> Dict[str, List[str]]:
        """Group expansion terms by domain"""
        domains = {}

        for term in terms:
            # Determine domain for term
            domain = self._classify_term_domain(term)

            if domain not in domains:
                domains[domain] = []

            if term not in domains[domain]:
                domains[domain].append(term)

        return domains

    def _classify_term_domain(self, term: str) -> str:
        """Classify a term into a domain"""
        term_lower = term.lower()

        # Check domain knowledge
        for domain, terms in self.domain_knowledge.items():
            if term_lower in [t.lower() for t in terms]:
                return domain

        # Check synonym domains
        for word, synonyms in self.synonym_dict.items():
            if term_lower in [s.lower() for s in synonyms]:
                return "general"

        # Check related term domains
        for word, related in self.related_terms.items():
            if term_lower in [r.lower() for r in related]:
                return "related"

        return "other"

    def _generate_boolean_queries(
        self, original_query: str, expansion_terms: List[str]
    ) -> List[str]:
        """Generate boolean query expansions"""
        boolean_queries = []

        if not expansion_terms:
            return boolean_queries

        # Create AND queries
        for i in range(min(3, len(expansion_terms))):
            boolean_queries.append(f"{original_query} AND {expansion_terms[i]}")

        # Create OR queries for synonyms
        synonym_groups = []
        for term in expansion_terms[:5]:
            synonyms = self._get_synonyms(term)
            if synonyms:
                synonym_groups.append(synonyms)

        for group in synonym_groups[:2]:
            if len(group) > 1:
                or_query = f"{original_query} ({' OR '.join(group[:3])})"
                boolean_queries.append(or_query)

        return boolean_queries

    def _get_synonyms(self, term: str) -> List[str]:
        """Get synonyms for a term"""
        synonyms = []

        # Check direct mapping
        if term in self.synonym_dict:
            synonyms.extend(self.synonym_dict[term])

        # Check reverse mapping
        for key, values in self.synonym_dict.items():
            if term in values:
                synonyms.append(key)

        return list(set(synonyms))

    def _calculate_expansion_metrics(
        self, original_terms: List[str], expansion_terms: List[str]
    ) -> Dict[str, Any]:
        """Calculate expansion metrics"""
        if not original_terms:
            return {"expansion_ratio": 0, "novelty_score": 0, "diversity_score": 0}

        # Expansion ratio
        expansion_ratio = len(expansion_terms) / len(original_terms)

        # Novelty score (percentage of new terms)
        overlap = set(original_terms) & set(expansion_terms)
        novelty_score = (
            1.0 - (len(overlap) / len(expansion_terms)) if expansion_terms else 0
        )

        # Diversity score (based on domain coverage)
        domains_covered = set()
        for term in expansion_terms:
            domain = self._classify_term_domain(term)
            domains_covered.add(domain)

        diversity_score = len(domains_covered) / 5  # Max 5 domains = 1.0

        return {
            "expansion_ratio": round(expansion_ratio, 3),
            "novelty_score": round(novelty_score, 3),
            "diversity_score": round(diversity_score, 3),
            "domains_covered": list(domains_covered),
        }

    async def batch_expand(
        self,
        queries: List[str],
        expansion_type: str = "balanced",
        max_expansions: int = 10,
    ) -> List[Dict[str, Any]]:
        """Expand multiple queries in batch"""
        results = []

        for query in queries:
            try:
                result = await self.expand_query(query, expansion_type, max_expansions)
                results.append(result)
            except Exception as e:
                logger.error(f"Failed to expand query '{query[:50]}...': {e}")
                results.append(
                    {
                        "original_query": query,
                        "error": str(e),
                        "expanded_queries": [query],  # Fallback to original
                    }
                )

        return results

    async def optimize_expansion(
        self, query: str, feedback: Dict[str, Any], learning_rate: float = 0.1
    ) -> Dict[str, Any]:
        """
        Optimize expansion based on feedback.

        Args:
            query: Original query
            feedback: Feedback containing relevance scores for expansions
            learning_rate: How much to adjust based on feedback

        Returns:
            Optimized expansion result
        """
        # This is a simplified implementation
        # In production, you'd update expansion weights based on feedback

        logger.info(
            f"Optimizing expansion based on feedback for query: {query[:50]}..."
        )

        # For now, just return regular expansion
        return await self.expand_query(query, "balanced", 10)

    async def get_expansion_stats(self) -> Dict[str, Any]:
        """Get expansion statistics"""
        return {
            "synonym_dict_size": sum(len(v) for v in self.synonym_dict.values()),
            "related_terms_size": sum(len(v) for v in self.related_terms.values()),
            "domain_knowledge_size": sum(
                len(v) for v in self.domain_knowledge.values()
            ),
            "expansion_factor": self.expansion_factor,
            "features_enabled": {
                "include_synonyms": self.include_synonyms,
                "include_related": self.include_related,
                "include_context": self.include_context,
            },
            "timestamp": datetime.utcnow().isoformat(),
        }

    async def close(self):
        """Cleanup resources"""
        if self.llm_client:
            await self.llm_client.close()
        logger.info("QueryExpander closed")
