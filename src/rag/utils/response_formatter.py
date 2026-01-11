# src/rag/utils/response_formatter.py
"""
Response formatting utilities for RAG system.
"""
import json
from datetime import datetime, timezone
from enum import Enum
from typing import Any, Dict, List, Optional, Union

from src.config.logging import get_logger

logger = get_logger(__name__)


class ResponseFormat(Enum):
    """Response format options"""

    PLAIN_TEXT = "plain_text"
    STRUCTURED = "structured"
    BULLET_POINTS = "bullet_points"
    JSON = "json"
    HTML = "html"
    MARKDOWN = "markdown"


class ResponseFormatter:
    """
    Formats RAG responses based on query type, user preferences, and context.
    """

    def __init__(self):
        self.templates = self._load_templates()
        logger.info("ResponseFormatter initialized")

    def _load_templates(self) -> Dict[str, Any]:
        """Load response templates"""
        return {
            "factual": {
                "plain_text": "{answer}",
                "structured": "Based on the information available: {answer}",
                "bullet_points": "- {answer}",
            },
            "comparative": {
                "plain_text": "Comparison of {items}:\n{answer}",
                "structured": "Comparison Results:\n{answer}",
                "bullet_points": "Comparison Points:\n{bullet_points}",
            },
            "procedural": {
                "plain_text": "Steps to {action}:\n{answer}",
                "structured": "Procedure:\n{answer}",
                "bullet_points": "Steps:\n{bullet_points}",
            },
            "analytical": {
                "plain_text": "Analysis:\n{answer}",
                "structured": "Analytical Summary:\n{answer}",
                "bullet_points": "Key Findings:\n{bullet_points}",
            },
            "error": {
                "plain_text": "I'm sorry, I couldn't find specific information about that. {suggestion}",
                "structured": "Information Not Found:\n{suggestion}",
                "bullet_points": "- Could not retrieve specific information\n- {suggestion}",
            },
        }

    async def format_response(
        self,
        query_result: Dict[str, Any],
        response_format: ResponseFormat = ResponseFormat.PLAIN_TEXT,
        user_preferences: Optional[Dict[str, Any]] = None,
        context: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        """
        Format RAG response based on query result and preferences.

        Args:
            query_result: Result from RAG system
            response_format: Desired output format
            user_preferences: User formatting preferences
            context: Additional context

        Returns:
            Formatted response dictionary
        """
        try:
            logger.info(f"Formatting response in {response_format.value} format")

            # Extract information from query result
            query_type = query_result.get("query_type", "factual")
            answer = query_result.get("answer", "")
            confidence = query_result.get("confidence", 0.0)
            sources = query_result.get("sources", [])

            # Apply user preferences if available
            format_config = self._apply_user_preferences(
                response_format, user_preferences
            )

            # Select template based on query type
            template_group = self.templates.get(query_type, self.templates["factual"])
            template = template_group.get(format_config["template_key"], "{answer}")

            # Prepare content for formatting
            formatted_content = self._prepare_content(
                answer, query_type, format_config, sources
            )

            # Apply template
            if isinstance(formatted_content, dict):
                response_text = template.format(**formatted_content)
            else:
                response_text = template.format(answer=formatted_content)

            # Apply final formatting
            final_response = self._apply_final_formatting(
                response_text, format_config, confidence, sources
            )

            result = {
                "formatted_response": final_response,
                "format": response_format.value,
                "query_type": query_type,
                "confidence": confidence,
                "source_count": len(sources),
                "formatted_at": datetime.now(timezone.utc).isoformat(),
                "metadata": {
                    "template_used": template,
                    "user_preferences_applied": user_preferences is not None,
                    "format_config": format_config,
                },
            }

            logger.info(
                f"Response formatted successfully. Length: {len(final_response)} chars"
            )

            return result

        except Exception as e:
            logger.error(f"Error formatting response: {e}")
            # Return error response
            return {
                "formatted_response": f"Error formatting response: {str(e)}",
                "format": "plain_text",
                "error": True,
                "error_message": str(e),
            }

    def _apply_user_preferences(
        self, base_format: ResponseFormat, preferences: Optional[Dict[str, Any]]
    ) -> Dict[str, Any]:
        """Apply user preferences to format configuration"""
        config = {
            "template_key": base_format.value,
            "include_sources": True,
            "include_confidence": True,
            "max_length": 2000,
            "language": "en",
            "tone": "professional",
        }

        if preferences:
            # Apply language preference
            if "language" in preferences:
                config["language"] = preferences["language"]

            # Apply tone preference
            if "tone" in preferences:
                config["tone"] = preferences["tone"]

            # Apply length preference
            if "max_response_length" in preferences:
                config["max_length"] = preferences["max_response_length"]

            # Apply source preference
            if "show_sources" in preferences:
                config["include_sources"] = preferences["show_sources"]

            # Apply confidence preference
            if "show_confidence" in preferences:
                config["include_confidence"] = preferences["show_confidence"]

        return config

    def _prepare_content(
        self,
        answer: Any,
        query_type: str,
        format_config: Dict[str, Any],
        sources: List[Dict[str, Any]],
    ) -> Union[str, Dict[str, Any]]:
        """Prepare content for template formatting"""
        if query_type == "comparative":
            return self._prepare_comparative_content(answer, format_config)

        elif query_type == "procedural":
            return self._prepare_procedural_content(answer, format_config)

        elif query_type == "analytical":
            return self._prepare_analytical_content(answer, format_config)

        else:  # factual or generic
            return self._prepare_factual_content(answer, format_config, sources)

    def _prepare_factual_content(
        self, answer: Any, format_config: Dict[str, Any], sources: List[Dict[str, Any]]
    ) -> Dict[str, Any]:
        """Prepare factual content"""
        # Convert answer to string if needed
        if isinstance(answer, (dict, list)):
            answer_str = json.dumps(answer, indent=2, ensure_ascii=False)
        else:
            answer_str = str(answer)

        # Extract bullet points if answer is long
        bullet_points = []
        if len(answer_str.split()) > 50:
            # Simple sentence splitting for bullet points
            sentences = answer_str.split(". ")
            bullet_points = [s.strip() + "." for s in sentences if len(s.strip()) > 10][
                :10
            ]

        return {
            "answer": answer_str,
            "bullet_points": "\n- ".join(bullet_points)
            if bullet_points
            else answer_str,
            "sources": self._format_sources(sources, format_config["include_sources"]),
        }

    def _prepare_comparative_content(
        self, answer: Any, format_config: Dict[str, Any]
    ) -> Dict[str, Any]:
        """Prepare comparative content"""
        if isinstance(answer, dict) and "comparison" in answer:
            items = answer.get("items", ["Item 1", "Item 2"])
            comparison = answer["comparison"]

            # Format as table or bullet points
            if isinstance(comparison, dict):
                bullet_points = []
                for key, value in comparison.items():
                    bullet_points.append(f"{key}: {value}")

                return {
                    "items": " vs ".join(items),
                    "answer": json.dumps(comparison, indent=2),
                    "bullet_points": "\n- ".join(bullet_points),
                }

        return {"answer": str(answer), "items": "compared items"}

    def _prepare_procedural_content(
        self, answer: Any, format_config: Dict[str, Any]
    ) -> Dict[str, Any]:
        """Prepare procedural content"""
        if isinstance(answer, list):
            steps = [f"Step {i+1}: {step}" for i, step in enumerate(answer)]
            return {
                "action": "complete the task",
                "answer": "\n".join(steps),
                "bullet_points": "\n- ".join(steps),
            }

        return {"action": "complete the task", "answer": str(answer)}

    def _prepare_analytical_content(
        self, answer: Any, format_config: Dict[str, Any]
    ) -> Dict[str, Any]:
        """Prepare analytical content"""
        if isinstance(answer, dict):
            # Extract key findings
            findings = answer.get("findings", [])
            conclusions = answer.get("conclusions", "")

            bullet_points = []
            if findings:
                bullet_points = [f"{finding}" for finding in findings[:5]]

            return {
                "answer": conclusions or str(answer),
                "bullet_points": "\n- ".join(bullet_points)
                if bullet_points
                else conclusions,
            }

        return {"answer": str(answer)}

    def _format_sources(
        self, sources: List[Dict[str, Any]], include_sources: bool
    ) -> str:
        """Format source information"""
        if not include_sources or not sources:
            return ""

        formatted_sources = []
        for i, source in enumerate(sources[:3], 1):  # Limit to 3 sources
            title = source.get("title", f"Source {i}")
            url = source.get("url", "")
            snippet = source.get("snippet", "")[:100]

            if url:
                formatted_sources.append(f"{i}. {title}: {url}")
            else:
                formatted_sources.append(f"{i}. {title}: {snippet}...")

        return "\nSources:\n" + "\n".join(formatted_sources)

    def _apply_final_formatting(
        self,
        response_text: str,
        format_config: Dict[str, Any],
        confidence: float,
        sources_text: str,
    ) -> str:
        """Apply final formatting touches"""
        # Add confidence if configured
        if format_config["include_confidence"] and confidence < 0.9:
            confidence_msg = f"\n\n(Confidence: {confidence:.0%})"
            response_text += confidence_msg

        # Add sources if configured
        if format_config["include_sources"] and sources_text:
            response_text += sources_text

        # Apply tone adjustments
        response_text = self._apply_tone(response_text, format_config["tone"])

        # Truncate if too long
        if len(response_text) > format_config["max_length"]:
            response_text = response_text[: format_config["max_length"]] + "..."

        return response_text.strip()

    def _apply_tone(self, text: str, tone: str) -> str:
        """Apply tone adjustments to text"""
        if tone == "formal":
            # Remove contractions
            contractions = {
                "don't": "do not",
                "can't": "cannot",
                "won't": "will not",
                "it's": "it is",
                "that's": "that is",
            }
            for cont, full in contractions.items():
                text = text.replace(cont, full)

        elif tone == "casual":
            # Add casual markers (simplified)
            if not text.startswith("Hey") and not text.startswith("So"):
                text = "So, " + text.lower()

        return text

    async def batch_format(
        self,
        query_results: List[Dict[str, Any]],
        response_format: ResponseFormat = ResponseFormat.PLAIN_TEXT,
    ) -> List[Dict[str, Any]]:
        """Format multiple responses"""
        formatted_responses = []

        for result in query_results:
            formatted = await self.format_response(result, response_format)
            formatted_responses.append(formatted)

        return formatted_responses

    async def get_formatting_stats(self) -> Dict[str, Any]:
        """Get formatting statistics"""
        template_counts = {}
        for query_type, formats in self.templates.items():
            template_counts[query_type] = len(formats)

        return {
            "template_counts": template_counts,
            "total_templates": sum(template_counts.values()),
            "supported_formats": [fmt.value for fmt in ResponseFormat],
            "timestamp": datetime.now(timezone.utc).isoformat(),
        }
