# src/routing/analyzers/__init__.py
"""
Analyzers for routing decisions
"""

import asyncio

# src/routing/analyzers/intent_classifier.py
import re
from typing import Any, Dict, List, Optional

from src.config.logging import get_logger
from src.config.settings import settings
from src.utils.llm.client import LLMClient

logger = get_logger(__name__)


class IntentClassifier:
    """Classifies intent of user messages"""

    def __init__(self, llm_client: Optional[LLMClient] = None):
        # Use factory to create concrete client
        if llm_client is None:
            from src.utils.llm.client import LLMClientFactory

            llm_client = LLMClientFactory.create_client(
                provider="openai", model="gpt-4"  # Use OpenAI for real NLP
            )
        self.llm_client = llm_client
        self.intent_patterns = self._load_intent_patterns()
        self.cache = {}

    def _load_intent_patterns(self) -> Dict[str, List[str]]:
        """Load intent classification patterns"""
        return {
            "product_inquiry": [
                r"product.*spec",
                r"what.*paper",
                r"type.*of.*paper",
                r"quality.*of",
                r"size.*available",
                r"specification.*of",
                r"tell.*about.*product",
                r"describe.*product",
            ],
            "pricing": [
                r"how.*much",
                r"price.*of",
                r"cost.*of",
                r"quote.*for",
                r"estimate.*for",
                r"pricing.*information",
                r"discount.*available",
                r"bulk.*pricing",
                r"special.*offer",
            ],
            "order_status": [
                r"where.*is.*my.*order",
                r"track.*my.*order",
                r"order.*status",
                r"when.*will.*it.*arrive",
                r"shipping.*status",
                r"delivery.*date",
                r"order.*number.*",
                r"tracking.*number",
            ],
            "inventory_check": [
                r"in.*stock",
                r"available.*quantity",
                r"stock.*level",
                r"when.*back.*in.*stock",
                r"inventory.*of",
                r"do.*you.*have.*available",
                r"quantity.*available",
            ],
            "technical_support": [
                r"problem.*with",
                r"issue.*with",
                r"not.*working",
                r"how.*to.*use",
                r"help.*with",
                r"trouble.*with",
                r"error.*with",
                r"broken.*product",
            ],
            "billing": [
                r"invoice.*for",
                r"payment.*issue",
                r"billing.*question",
                r"charge.*on.*my.*card",
                r"refund.*request",
                r"credit.*note",
                r"payment.*method",
                r"billing.*address",
            ],
            "shipping": [
                r"shipping.*cost",
                r"delivery.*time",
                r"shipping.*method",
                r"international.*shipping",
                r"express.*delivery",
                r"ship.*to",
                r"delivery.*options",
            ],
            "complaint": [
                r"complaint.*about",
                r"not.*satisfied",
                r"poor.*quality",
                r"bad.*service",
                r"want.*to.*speak.*to.*manager",
                r"escalate.*this",
                r"very.*disappointed",
            ],
            "return_request": [
                r"return.*product",
                r"want.*to.*return",
                r"refund.*for",
                r"send.*back",
                r"return.*policy",
                r"how.*to.*return",
                r"return.*authorization",
            ],
        }

    async def classify(
        self, content: str, use_llm: bool = True, context: Dict[str, Any] = None
    ) -> Dict[str, Any]:
        """
        Enhanced NLP-based intent classification with entity extraction
        Args:
            content: User message content
            use_llm: Whether to use LLM for classification (more accurate)
            context: Additional context for classification
        Returns:
            Comprehensive classification result with intent, confidence, entities, etc.
        """
        try:
            # Preprocess text
            cleaned_text = self._preprocess_text(content)

            # Extract entities first
            entities = await self._extract_entities(cleaned_text)

            # Check cache first (with context consideration)
            cache_key = (
                f"{cleaned_text[:50]}_{hash(str(context)) if context else 'no_ctx'}"
            )
            if cache_key in self.cache:
                cached_result = self.cache[cache_key].copy()
                cached_result[
                    "entities"
                ] = entities  # Always update with fresh entities
                return cached_result

            # Get intent classification
            if use_llm:
                result = await self._classify_with_enhanced_llm(
                    cleaned_text, entities, context
                )
            else:
                # Pattern-based fallback
                intent = self._classify_with_patterns(cleaned_text)
                result = {
                    "intent": intent,
                    "confidence": 0.7 if intent != "unknown" else 0.3,
                    "entities": entities,
                    "urgency": "medium",
                    "required_agents": ["customer_support"],
                    "reasoning": "Pattern-based classification",
                }

            # Apply business logic enhancements
            result = await self._enhance_with_business_logic(result, content, context)

            # Cache result
            self.cache[cache_key] = result.copy()

            # Limit cache size
            if len(self.cache) > 1000:
                # Remove oldest entries
                keys_to_remove = list(self.cache.keys())[:100]
                for key in keys_to_remove:
                    del self.cache[key]

            logger.info(
                f"Intent classified: {result['intent']} (confidence: {result['confidence']:.2f})"
            )

            return result

        except Exception as e:
            logger.error(f"Intent classification failed: {e}")
            # Fallback classification
            return self._fallback_classification(content)

    def _preprocess_text(self, text: str) -> str:
        """Preprocess text for better NLP analysis"""
        # Remove extra whitespace
        text = " ".join(text.split())

        # Convert to lowercase for processing
        text_lower = text.lower()

        # Handle common abbreviations
        abbreviations = {
            "w/": "with",
            "w/o": "without",
            "asap": "as soon as possible",
            "fyi": "for your information",
            "qty": "quantity",
            "specs": "specifications",
            "ref": "reference",
            "re:": "regarding",
        }

        for abbrev, expansion in abbreviations.items():
            text_lower = text_lower.replace(abbrev, expansion)

        return text_lower

    async def _extract_entities(self, text: str) -> List[Dict[str, Any]]:
        """Extract named entities from text using pattern matching and NLP"""
        entities = []

        # Product entities
        product_patterns = {
            "paper_type": r"(a4|letter|legal|a3|a5|tabloid|ledger)\s*(?:paper|size)?",
            "paper_weight": r"(\d+)\s*(?:gsm|gram|lb|pound)",
            "paper_finish": r"(matte|glossy|satin|luster|pearl|metallic)",
            "quantity": r"(\d+(?:,\d+)*)\s*(?:sheets?|reams?|pieces?|units?)",
            "color": r"(white|cream|ivory|colored?|bright\s*white)",
        }

        # Business entities
        business_patterns = {
            "customer_id": r"(?:customer|client|account)[\s#-]*(\w+\d+)",
            "order_number": r"(?:order|po|purchase)[\s#-]*(\w+\d+)",
            "invoice_number": r"(?:invoice|inv)[\s#-]*(\w+\d+)",
            "amount": r"\$?(\d+(?:,\d+)*(?:\.\d{2})?)",
            "date": r"(\d{1,2}[/-]\d{1,2}[/-]\d{2,4})",
        }

        # Extract entities using patterns
        all_patterns = {**product_patterns, **business_patterns}
        for entity_type, pattern in all_patterns.items():
            try:
                matches = re.finditer(pattern, text, re.IGNORECASE)
                for match in matches:
                    entities.append(
                        {
                            "type": entity_type,
                            "value": match.group(1)
                            if match.groups()
                            else match.group(0),
                            "start": match.start(),
                            "end": match.end(),
                            "confidence": 0.9,
                        }
                    )
            except re.error as e:
                logger.error(f"Regex error in pattern {entity_type}: {e}")
                continue

        return entities

    async def _classify_with_enhanced_llm(
        self, text: str, entities: List[Dict], context: Dict = None
    ) -> Dict[str, Any]:
        """Enhanced LLM-based classification with structured prompting"""

        # Build comprehensive prompt
        prompt = self._build_enhanced_prompt(text, entities, context)

        try:
            # Use LLM for classification
            response = await self.llm_client.generate_response(
                prompt=prompt,
                max_tokens=500,
                temperature=0.1,  # Low temperature for consistent classification
            )

            # Parse the response
            return self._parse_llm_response(response, entities)

        except Exception as e:
            logger.warning(f"LLM classification failed, using patterns: {e}")
            intent = self._classify_with_patterns(text)
            return {
                "intent": intent,
                "confidence": 0.6,
                "entities": entities,
                "urgency": "medium",
                "required_agents": ["customer_support"],
                "reasoning": "LLM failed, used pattern matching",
            }

    def _build_enhanced_prompt(
        self, text: str, entities: List[Dict], context: Dict = None
    ) -> str:
        """Build comprehensive prompt for intent classification"""

        entity_str = ""
        if entities:
            entity_str = "\\nExtracted entities: " + ", ".join(
                [f"{e['type']}: {e['value']}" for e in entities]
            )

        context_str = ""
        if context:
            context_str = (
                f"\nContext: Customer type: {context.get('customer_type', 'standard')}, "
                + f"Previous interactions: {context.get('interaction_count', 0)}"
            )

        return f"""
        Analyze this customer message and classify the intent. Consider the entities and context.

        INTENT CATEGORIES:
        - product_inquiry: Questions about paper specifications, types, availability
        - pricing: Price requests, quotes, cost information  
        - order_new: New order placement, purchase requests
        - order_status: Existing order status, tracking inquiries
        - support_technical: Product issues, quality problems, usage help
        - support_general: General help, account questions
        - billing: Invoice questions, payment issues, refunds
        - shipping: Delivery questions, shipping options, tracking
        - complaint: Complaints, dissatisfaction, escalation requests
        - return_request: Returns, exchanges, refund requests
        - emergency: Urgent issues requiring immediate attention

        Customer Message: "{text}"{entity_str}{context_str}

        Respond with a JSON object containing:
        - "intent": primary intent category
        - "confidence": confidence score 0.0-1.0
        - "urgency": urgency level (low/medium/high) 
        - "required_agents": array of agent types needed
        - "reasoning": brief explanation

        JSON Response:
        """

    def _parse_llm_response(
        self, response: str, entities: List[Dict]
    ) -> Dict[str, Any]:
        """Parse LLM response into structured result"""
        try:
            import json

            # Extract JSON from response
            json_start = response.find("{")
            json_end = response.rfind("}") + 1

            if json_start == -1 or json_end == 0:
                raise ValueError("No JSON found in response")

            json_str = response[json_start:json_end]
            result = json.loads(json_str)

            # Validate and normalize
            result.setdefault("intent", "general")
            result.setdefault("confidence", 0.5)
            result.setdefault("urgency", "medium")
            result.setdefault("required_agents", ["customer_support"])
            result.setdefault("reasoning", "LLM classification")

            # Normalize confidence
            result["confidence"] = max(0.0, min(1.0, float(result["confidence"])))

            # Add entities
            result["entities"] = entities

            return result

        except (json.JSONDecodeError, ValueError) as e:
            logger.warning(f"Failed to parse LLM response: {e}")
            return self._fallback_classification(response)

    async def _enhance_with_business_logic(
        self, result: Dict, text: str, context: Dict = None
    ) -> Dict[str, Any]:
        """Apply business logic to enhance classification"""

        # Urgency adjustments
        urgent_keywords = [
            "urgent",
            "asap",
            "emergency",
            "critical",
            "immediately",
            "right now",
        ]
        if any(keyword in text.lower() for keyword in urgent_keywords):
            result["urgency"] = "high"
            result["confidence"] = min(1.0, result["confidence"] + 0.1)

        # Agent mapping based on intent
        agent_mapping = {
            "product_inquiry": ["sales", "product_knowledge"],
            "pricing": ["sales", "pricing"],
            "order_new": ["sales", "inventory", "logistics"],
            "order_status": ["customer_support", "logistics"],
            "support_technical": ["technical_support", "product_knowledge"],
            "support_general": ["customer_support"],
            "billing": ["billing", "customer_support"],
            "shipping": ["logistics", "customer_support"],
            "complaint": ["customer_support", "escalation"],
            "return_request": ["customer_support", "logistics"],
            "emergency": ["escalation", "supervisor"],
        }

        intent = result.get("intent", "general")
        if intent in agent_mapping:
            result["required_agents"] = agent_mapping[intent]

        # High-value order detection
        entities = result.get("entities", [])
        for entity in entities:
            if entity["type"] == "amount":
                try:
                    amount = float(entity["value"].replace(",", "").replace("$", ""))
                    if amount > 10000:
                        result["urgency"] = "high"
                        if "sales" not in result["required_agents"]:
                            result["required_agents"].append("sales")
                except ValueError:
                    pass

        # Large quantity detection
        for entity in entities:
            if entity["type"] == "quantity":
                try:
                    qty = int(entity["value"].replace(",", ""))
                    if qty > 1000:
                        result["urgency"] = "high"
                        if "inventory" not in result["required_agents"]:
                            result["required_agents"].append("inventory")
                except ValueError:
                    pass

        return result

    def _fallback_classification(self, text: str) -> Dict[str, Any]:
        """Fallback classification when all else fails"""
        intent = self._classify_with_patterns(text)

        return {
            "intent": intent if intent != "unknown" else "general",
            "confidence": 0.5,
            "entities": [],
            "urgency": "medium",
            "required_agents": ["customer_support"],
            "reasoning": "Fallback pattern matching",
        }

    def _classify_with_patterns(self, content: str) -> str:
        """Classify intent using regex patterns"""
        content_lower = content.lower()

        # Check for emergency keywords first
        emergency_keywords = ["emergency", "urgent", "asap", "immediately", "critical"]
        if any(keyword in content_lower for keyword in emergency_keywords):
            return "emergency"

        # Score each intent
        scores = {}
        for intent, patterns in self.intent_patterns.items():
            score = 0
            for pattern in patterns:
                if re.search(pattern, content_lower):
                    score += 1
            scores[intent] = score

        # Get intent with highest score
        max_score = max(scores.values())
        if max_score == 0:
            return "unknown"

        # If there's a clear winner, return it
        max_intents = [intent for intent, score in scores.items() if score == max_score]
        if len(max_intents) == 1:
            return max_intents[0]

        # Multiple intents with same score
        # Prioritize certain intents
        priority_order = [
            "emergency",
            "complaint",
            "return_request",
            "technical_support",
        ]
        for intent in priority_order:
            if intent in max_intents:
                return intent

        return max_intents[0]  # Return first if no priority match

    async def _classify_with_llm(self, content: str) -> str:
        """Classify intent using LLM"""
        prompt = f"""
        Classify the following customer message into one of these intents:
        
        Available intents:
        - product_inquiry: Questions about product specifications, features, or details
        - pricing: Questions about costs, quotes, estimates, or pricing
        - order_status: Questions about order tracking, delivery status, or shipping
        - inventory_check: Questions about stock availability or quantities
        - technical_support: Requests for help with product issues or usage
        - billing: Questions about invoices, payments, or billing issues
        - shipping: Questions about delivery methods, costs, or timelines
        - complaint: Customer complaints or dissatisfaction
        - return_request: Requests to return products or get refunds
        - emergency: Urgent requests requiring immediate attention
        
        Message: "{content}"
        
        Respond with ONLY the intent name (e.g., "product_inquiry") and nothing else.
        """

        try:
            response = await self.llm_client.complete(
                prompt=prompt, temperature=0.1, max_tokens=20
            )

            intent = response.strip().lower()

            # Validate intent
            valid_intents = list(self.intent_patterns.keys()) + ["emergency", "unknown"]
            if intent in valid_intents:
                return intent
            else:
                logger.warning(f"LLM returned invalid intent: {intent}")
                return "unknown"

        except Exception as e:
            logger.error(f"LLM classification failed: {e}")
            return "unknown"

    async def classify_with_confidence(
        self, content: str, use_llm: bool = True
    ) -> Dict[str, Any]:
        """Classify intent with confidence scores"""
        # Get base intent
        intent = await self.classify(content, use_llm)

        # Calculate confidence
        if use_llm:
            confidence = 0.9  # High confidence for LLM classification
        else:
            # Pattern-based confidence
            content_lower = content.lower()
            scores = {}
            for intent_name, patterns in self.intent_patterns.items():
                score = 0
                for pattern in patterns:
                    if re.search(pattern, content_lower):
                        score += 1
                scores[intent_name] = score

            total_matches = sum(scores.values())
            if total_matches > 0:
                confidence = scores.get(intent, 0) / total_matches
            else:
                confidence = 0.5  # Medium confidence for no pattern matches

        return {
            "intent": intent,
            "confidence": confidence,
            "method": "llm" if use_llm else "pattern",
        }
