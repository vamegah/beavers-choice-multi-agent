# src/routing/analyzers/content_analyzer.py
import asyncio
import re
from collections import Counter
from typing import Any, Dict, List

from src.config.logging import get_logger
from src.utils.llm.client import LLMClient

logger = get_logger(__name__)


class ContentAnalyzer:
    """Analyzes content for routing decisions"""

    def __init__(self, llm_client: LLMClient = None):
        # Use factory to create concrete client
        if llm_client is None:
            from src.utils.llm.client import LLMClientFactory

            llm_client = LLMClientFactory.create_client(
                provider="mock", model="gpt-4"  # Use mock client for development
            )
        self.llm_client = llm_client
        self.keyword_categories = self._load_keyword_categories()

    def _load_keyword_categories(self) -> Dict[str, List[str]]:
        """Load keyword categories for analysis"""
        return {
            "urgency": [
                "urgent",
                "asap",
                "immediately",
                "now",
                "critical",
                "emergency",
            ],
            "complexity": [
                "complex",
                "complicated",
                "detailed",
                "technical",
                "advanced",
            ],
            "emotion": ["angry", "frustrated", "happy", "satisfied", "disappointed"],
            "product_types": [
                "paper",
                "cardstock",
                "recycled",
                "glossy",
                "matte",
                "bond",
            ],
            "quantities": ["bulk", "pallet", "carton", "ream", "case", "ton"],
            "time_frames": ["today", "tomorrow", "week", "month", "quarter", "year"],
        }

    async def analyze(self, content: str) -> Dict[str, Any]:
        """Analyze content for routing decisions"""
        try:
            # Basic analysis
            basic_analysis = self._basic_analysis(content)

            # Keyword extraction
            keyword_analysis = self._extract_keywords(content)

            # Complexity assessment
            complexity = self._assess_complexity(content)

            # Sentiment clues (basic)
            sentiment_clues = self._detect_sentiment_clues(content)

            # Combine all analyses
            analysis_result = {
                "length": len(content),
                "word_count": len(content.split()),
                "has_questions": "?" in content,
                "has_exclamations": "!" in content,
                "keywords": keyword_analysis["found_keywords"],
                "keyword_categories": keyword_analysis["categories"],
                "complexity": complexity,
                "sentiment_clues": sentiment_clues,
                "contains_numbers": bool(re.search(r"\d+", content)),
                "contains_dates": bool(
                    re.search(r"\d{1,2}[-/]\d{1,2}[-/]\d{2,4}", content)
                ),
                "contains_prices": bool(
                    re.search(r"\$\d+|\d+\s*(dollars|USD)", content, re.IGNORECASE)
                ),
            }

            # Enhanced analysis with LLM if content is complex
            if complexity in ["high", "very_high"] and len(content) > 50:
                enhanced_analysis = await self._enhanced_analysis(content)
                analysis_result.update(enhanced_analysis)

            logger.debug(f"Content analysis completed for: {content[:50]}...")
            return analysis_result

        except Exception as e:
            logger.error(f"Content analysis failed: {e}")
            return self._default_analysis()

    def _basic_analysis(self, content: str) -> Dict[str, Any]:
        """Perform basic content analysis"""
        words = content.split()
        sentences = re.split(r"[.!?]+", content)

        return {
            "word_count": len(words),
            "sentence_count": len([s for s in sentences if s.strip()]),
            "avg_word_length": sum(len(w) for w in words) / len(words) if words else 0,
            "capitalization_ratio": (
                sum(1 for w in words if w[0].isupper()) / len(words) if words else 0
            ),
        }

    def _extract_keywords(self, content: str) -> Dict[str, Any]:
        """Extract keywords from content"""
        content_lower = content.lower()
        found_keywords = []
        categories_present = {}

        for category, keywords in self.keyword_categories.items():
            category_keywords = []
            for keyword in keywords:
                if re.search(rf"\b{keyword}\b", content_lower):
                    found_keywords.append(keyword)
                    category_keywords.append(keyword)

            if category_keywords:
                categories_present[category] = category_keywords

        return {"found_keywords": found_keywords, "categories": categories_present}

    def _assess_complexity(self, content: str) -> str:
        """Assess complexity of content"""
        words = content.split()

        if len(words) < 10:
            return "low"

        # Check for technical terms
        technical_terms = [
            "specification",
            "requirement",
            "technical",
            "parameter",
            "tolerance",
            "certification",
            "compliance",
            "regulation",
        ]

        technical_count = sum(
            1 for word in words if any(term in word.lower() for term in technical_terms)
        )

        # Check sentence structure
        sentences = re.split(r"[.!?]+", content)
        avg_sentence_length = len(words) / len(sentences) if sentences else 0

        if technical_count >= 3 or avg_sentence_length > 20:
            return "very_high"
        elif technical_count >= 1 or avg_sentence_length > 15:
            return "high"
        elif len(words) > 30:
            return "medium"
        else:
            return "low"

    def _detect_sentiment_clues(self, content: str) -> Dict[str, Any]:
        """Detect sentiment clues from content"""
        positive_words = [
            "great",
            "good",
            "excellent",
            "happy",
            "satisfied",
            "thanks",
            "thank you",
            "appreciate",
            "helpful",
        ]
        negative_words = [
            "bad",
            "poor",
            "terrible",
            "angry",
            "frustrated",
            "disappointed",
            "unsatisfied",
            "complaint",
            "problem",
        ]

        content_lower = content.lower()

        positive_count = sum(1 for word in positive_words if word in content_lower)
        negative_count = sum(1 for word in negative_words if word in content_lower)

        return {
            "positive_indicators": positive_count,
            "negative_indicators": negative_count,
            "overall_sentiment": (
                "positive"
                if positive_count > negative_count
                else "negative"
                if negative_count > positive_count
                else "neutral"
            ),
        }

    async def _enhanced_analysis(self, content: str) -> Dict[str, Any]:
        """Perform enhanced analysis using LLM"""
        prompt = f"""
        Analyze the following customer message for routing purposes:
        
        Message: "{content}"
        
        Please provide:
        1. Main topics discussed (comma-separated)
        2. Urgency level (low, medium, high, critical)
        3. Technical complexity (low, medium, high)
        4. Key entities mentioned (products, dates, numbers, etc.)
        
        Respond in JSON format:
        {{
            "topics": ["topic1", "topic2"],
            "urgency": "low/medium/high/critical",
            "technical_complexity": "low/medium/high",
            "entities": {{
                "products": ["product1"],
                "dates": ["date1"],
                "numbers": ["number1"]
            }}
        }}
        """

        try:
            response = await self.llm_client.complete(
                prompt=prompt, temperature=0.1, max_tokens=200
            )

            # Parse JSON response
            import json

            return json.loads(response.strip())

        except Exception as e:
            logger.error(f"Enhanced analysis failed: {e}")
            return {}

    def _default_analysis(self) -> Dict[str, Any]:
        """Return default analysis when analysis fails"""
        return {
            "length": 0,
            "word_count": 0,
            "has_questions": False,
            "has_exclamations": False,
            "keywords": [],
            "keyword_categories": {},
            "complexity": "low",
            "sentiment_clues": {
                "positive_indicators": 0,
                "negative_indicators": 0,
                "overall_sentiment": "neutral",
            },
            "contains_numbers": False,
            "contains_dates": False,
            "contains_prices": False,
        }
