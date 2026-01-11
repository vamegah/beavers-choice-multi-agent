# src/utils/llm/response_parser.py
"""
LLM Response Parsing and Validation Utilities
"""
import json
import logging
import re
from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Type, TypeVar, Union

from pydantic import BaseModel, ValidationError

logger = logging.getLogger(__name__)

T = TypeVar("T", bound=BaseModel)


class ResponseParser:
    """Base response parser with common utilities"""

    @staticmethod
    def extract_json(text: str) -> Dict[str, Any]:
        """
        Extract JSON from text that may contain markdown or other formatting.
        Handles code blocks, multiple JSON objects, and malformed JSON.
        """
        # Remove markdown code blocks
        text = re.sub(r"```json\s*", "", text)
        text = re.sub(r"```\s*", "", text)

        # Find JSON-like content
        json_pattern = r"\{.*\}"
        matches = re.findall(json_pattern, text, re.DOTALL)

        for match in matches:
            try:
                # Clean up the match
                cleaned = match.strip()
                # Try to parse
                return json.loads(cleaned)
            except json.JSONDecodeError:
                # Try to fix common issues
                try:
                    # Remove trailing commas
                    cleaned = re.sub(r",\s*}", "}", cleaned)
                    cleaned = re.sub(r",\s*]", "]", cleaned)
                    return json.loads(cleaned)
                except json.JSONDecodeError:
                    continue

        # If no JSON found, try to parse the entire text
        try:
            return json.loads(text.strip())
        except json.JSONDecodeError:
            raise ValueError(f"Could not extract JSON from text: {text[:200]}...")

    @staticmethod
    def extract_list(text: str, pattern: Optional[str] = None) -> List[str]:
        """Extract list items from text"""
        if pattern:
            return re.findall(pattern, text)

        # Try to find bullet points or numbered lists
        items = re.findall(
            r"(?:^|\n)[•\-*]\s*(.+?)(?=\n[•\-*]|\n\n|$)", text, re.DOTALL
        )
        if items:
            return [item.strip() for item in items]

        # Try numbered lists
        items = re.findall(r"(?:^|\n)\d+\.\s*(.+?)(?=\n\d+\.|\n\n|$)", text, re.DOTALL)
        return [item.strip() for item in items]

    @staticmethod
    def extract_key_value_pairs(text: str) -> Dict[str, str]:
        """Extract key-value pairs from text"""
        pairs = {}

        # Look for pattern: key: value
        pattern = r"(\w+)\s*:\s*(.+?)(?=\n\w+\s*:|$)"
        matches = re.findall(pattern, text, re.DOTALL | re.MULTILINE)

        for key, value in matches:
            pairs[key.strip()] = value.strip()

        return pairs

    @staticmethod
    def validate_response_structure(
        response: Dict[str, Any],
        required_fields: List[str],
        optional_fields: List[str] = None,
    ) -> bool:
        """Validate response has required structure"""
        missing = [field for field in required_fields if field not in response]

        if missing:
            logger.warning(f"Missing required fields: {missing}")
            return False

        # Check for unexpected fields
        all_allowed = set(required_fields + (optional_fields or []))
        unexpected = [field for field in response.keys() if field not in all_allowed]

        if unexpected:
            logger.debug(f"Unexpected fields found: {unexpected}")

        return True


class JSONResponseParser(ResponseParser):
    """Specialized parser for JSON responses"""

    @staticmethod
    def parse_and_validate(
        text: str, schema: Type[T], strict: bool = True
    ) -> Optional[T]:
        """Parse JSON and validate against Pydantic schema"""
        try:
            data = ResponseParser.extract_json(text)

            if strict:
                # Remove extra fields not in schema
                schema_fields = schema.__fields__.keys()
                data = {k: v for k, v in data.items() if k in schema_fields}

            return schema(**data)

        except (ValueError, ValidationError) as e:
            logger.error(f"Failed to parse and validate JSON: {e}")
            return None

    @staticmethod
    def parse_list_of_models(
        text: str, schema: Type[T], array_key: str = "items"
    ) -> List[T]:
        """Parse a list of models from JSON response"""
        try:
            data = ResponseParser.extract_json(text)

            if array_key in data:
                items = data[array_key]
            else:
                # Assume the entire response is the array
                items = data if isinstance(data, list) else [data]

            models = []
            for item in items:
                try:
                    model = schema(**item)
                    models.append(model)
                except ValidationError as e:
                    logger.warning(f"Skipping invalid item: {e}")
                    continue

            return models

        except (ValueError, ValidationError) as e:
            logger.error(f"Failed to parse list of models: {e}")
            return []


class StructuredOutputParser:
    """Parser for structured outputs with validation rules"""

    def __init__(self, validation_rules: Optional[Dict[str, Any]] = None):
        self.validation_rules = validation_rules or {}

    def parse_agent_response(
        self, response_text: str, expected_format: str = "json"
    ) -> Dict[str, Any]:
        """Parse agent response based on expected format"""

        if expected_format == "json":
            return self._parse_json_response(response_text)
        elif expected_format == "yaml":
            return self._parse_yaml_response(response_text)
        elif expected_format == "markdown":
            return self._parse_markdown_response(response_text)
        else:
            # Try to auto-detect format
            return self._auto_detect_format(response_text)

    def _parse_json_response(self, text: str) -> Dict[str, Any]:
        """Parse JSON response"""
        try:
            data = ResponseParser.extract_json(text)

            # Apply validation rules if any
            if self.validation_rules:
                self._validate_data(data)

            return data

        except Exception as e:
            logger.error(f"Failed to parse JSON response: {e}")
            return {"error": str(e), "raw_text": text[:500]}

    def _parse_yaml_response(self, text: str) -> Dict[str, Any]:
        """Parse YAML response"""
        try:
            import yaml

            # Remove markdown code blocks
            cleaned = re.sub(r"```yaml\s*", "", text)
            cleaned = re.sub(r"```\s*", "", cleaned)
            return yaml.safe_load(cleaned)
        except ImportError:
            logger.error("PyYAML not installed. Cannot parse YAML.")
            return {"error": "YAML parsing not available"}
        except Exception as e:
            logger.error(f"Failed to parse YAML response: {e}")
            return {"error": str(e)}

    def _parse_markdown_response(self, text: str) -> Dict[str, Any]:
        """Parse Markdown response into structured data"""
        result = {}

        # Extract headers as sections
        headers = re.findall(r"^#+\s*(.+?)$", text, re.MULTILINE)
        result["sections"] = headers

        # Extract key-value pairs
        result.update(ResponseParser.extract_key_value_pairs(text))

        # Extract lists
        result["lists"] = ResponseParser.extract_list(text)

        return result

    def _auto_detect_format(self, text: str) -> Dict[str, Any]:
        """Auto-detect format and parse"""
        # Check for JSON
        if text.strip().startswith("{") or text.strip().startswith("["):
            return self._parse_json_response(text)

        # Check for YAML
        if re.search(r"^\s*\w+:\s", text, re.MULTILINE):
            return self._parse_yaml_response(text)

        # Default to markdown
        return self._parse_markdown_response(text)

    def _validate_data(self, data: Dict[str, Any]):
        """Validate data against validation rules"""
        for field, rules in self.validation_rules.items():
            if field in data:
                value = data[field]

                # Type validation
                if "type" in rules:
                    expected_type = rules["type"]
                    if not isinstance(value, expected_type):
                        raise ValueError(
                            f"Field {field} should be {expected_type}, got {type(value)}"
                        )

                # Range validation for numbers
                if isinstance(value, (int, float)):
                    if "min" in rules and value < rules["min"]:
                        raise ValueError(f"Field {field} should be >= {rules['min']}")
                    if "max" in rules and value > rules["max"]:
                        raise ValueError(f"Field {field} should be <= {rules['max']}")

                # String length validation
                if isinstance(value, str):
                    if "min_length" in rules and len(value) < rules["min_length"]:
                        raise ValueError(
                            f"Field {field} should have min length {rules['min_length']}"
                        )
                    if "max_length" in rules and len(value) > rules["max_length"]:
                        raise ValueError(
                            f"Field {field} should have max length {rules['max_length']}"
                        )

                # Enum validation
                if "enum" in rules and value not in rules["enum"]:
                    raise ValueError(f"Field {field} should be one of {rules['enum']}")

    @staticmethod
    def extract_action_items(text: str) -> List[Dict[str, str]]:
        """Extract action items from agent response"""
        action_items = []

        # Look for action item patterns
        patterns = [
            r"ACTION:\s*(.+?)(?=\nACTION:|\n\n|$)",
            r"Next Steps?:\s*(.+?)(?=\nNext Steps?:|\n\n|$)",
            r"Action Items?:\s*(.+?)(?=\nAction Items?:|\n\n|$)",
            r"TODO:\s*(.+?)(?=\nTODO:|\n\n|$)",
        ]

        for pattern in patterns:
            matches = re.findall(pattern, text, re.DOTALL | re.IGNORECASE)
            for match in matches:
                # Parse each action item
                lines = match.strip().split("\n")
                for line in lines:
                    line = line.strip()
                    if line and not line.startswith("- ") and not line.startswith("* "):
                        # Clean up
                        line = re.sub(r"^[•\-*]\s*", "", line)
                        line = re.sub(r"^\d+\.\s*", "", line)

                        if line:
                            action_items.append(
                                {
                                    "action": line,
                                    "status": "pending",
                                    "assigned_to": None,
                                }
                            )

        return action_items

    @staticmethod
    def extract_decisions(text: str) -> Dict[str, Any]:
        """Extract decisions made by agent"""
        decisions = {}

        # Look for decision patterns
        decision_patterns = [
            r"DECISION:\s*(.+?)\s*\nREASON:\s*(.+?)(?=\nDECISION:|\n\n|$)",
            r"Decision:\s*(.+?)\s*\nReason:\s*(.+?)(?=\nDecision:|\n\n|$)",
            r"Recommended:\s*(.+?)\s*\nBecause:\s*(.+?)(?=\nRecommended:|\n\n|$)",
        ]

        for pattern in decision_patterns:
            matches = re.findall(pattern, text, re.DOTALL | re.IGNORECASE)
            for decision, reason in matches:
                decision_key = decision.strip().lower().replace(" ", "_")
                decisions[decision_key] = {
                    "decision": decision.strip(),
                    "reason": reason.strip(),
                    "confidence": None,
                }

        # Extract confidence if present
        confidence_pattern = r"confidence[:\s]*(\d+(?:\.\d+)?%?|\w+)"
        confidence_matches = re.findall(confidence_pattern, text, re.IGNORECASE)

        if confidence_matches and decisions:
            # Apply confidence to last decision
            last_key = list(decisions.keys())[-1]
            decisions[last_key]["confidence"] = confidence_matches[0]

        return decisions
