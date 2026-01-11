# src/routing/analyzers/sentiment_analyzer.py
import asyncio
import re
from typing import Any, Dict

from src.config.logging import get_logger
from src.utils.llm.client import LLMClient

logger = get_logger(__name__)


class SentimentAnalyzer:
    """Analyzes sentiment of user messages"""

    def __init__(self, llm_client: LLMClient = None):
        # Use factory to create concrete client
        if llm_client is None:
            from src.utils.llm.client import LLMClientFactory

            llm_client = LLMClientFactory.create_client(
                provider="openai",  # Use OpenAI for real sentiment analysis
                model="gpt-4",
            )
        self.llm_client = llm_client
        self.sentiment_lexicon = self._load_sentiment_lexicon()

    def _load_sentiment_lexicon(self) -> Dict[str, float]:
        """Load sentiment lexicon for basic analysis"""
        return {
            # Positive words with scores
            "great": 0.8,
            "good": 0.7,
            "excellent": 0.9,
            "happy": 0.7,
            "satisfied": 0.6,
            "thanks": 0.5,
            "thank": 0.5,
            "appreciate": 0.6,
            "helpful": 0.5,
            "awesome": 0.8,
            "perfect": 0.8,
            "wonderful": 0.7,
            "pleased": 0.6,
            "fantastic": 0.8,
            "superb": 0.8,
            # Negative words with scores
            "bad": -0.7,
            "poor": -0.6,
            "terrible": -0.8,
            "angry": -0.7,
            "frustrated": -0.6,
            "disappointed": -0.7,
            "unsatisfied": -0.6,
            "complaint": -0.5,
            "problem": -0.5,
            "issue": -0.4,
            "wrong": -0.5,
            "horrible": -0.8,
            "awful": -0.8,
            "upset": -0.6,
            "unhappy": -0.6,
            # Intensity modifiers
            "very": 1.5,
            "extremely": 2.0,
            "really": 1.3,
            "so": 1.2,
            "too": 1.1,
            "somewhat": 0.8,
            "slightly": 0.7,
            "not": -1.0,
        }

    async def analyze(
        self, content: str, use_llm: bool = True, context: Dict[str, Any] = None
    ) -> Dict[str, Any]:
        """
        Enhanced sentiment analysis with emotion detection and context awareness
        Args:
            content: Text to analyze
            use_llm: Whether to use LLM for advanced analysis
            context: Additional context for analysis
        Returns:
            Comprehensive sentiment analysis with emotions, intensity, and confidence
        """
        try:
            # Preprocess content
            cleaned_content = self._preprocess_text(content)

            # Multi-layered sentiment analysis
            lexicon_result = self._advanced_lexicon_analysis(cleaned_content)
            pattern_result = self._pattern_based_analysis(cleaned_content)

            # Combine basic results
            basic_result = self._combine_basic_analyses(lexicon_result, pattern_result)

            # Enhanced LLM analysis for deeper insights
            if use_llm and len(cleaned_content.split()) > 3:
                try:
                    llm_result = await self._enhanced_llm_analysis(
                        cleaned_content, context
                    )
                    final_result = self._merge_analyses(basic_result, llm_result)
                except Exception as e:
                    logger.warning(f"LLM sentiment analysis failed: {e}")
                    final_result = basic_result
            else:
                final_result = basic_result

            # Apply business context adjustments
            if context:
                final_result = self._apply_business_context(final_result, context)

            logger.debug(
                f"Sentiment analyzed: {final_result['sentiment']} (score: {final_result.get('score', 0.0):.2f})"
            )

            return final_result

        except Exception as e:
            logger.error(f"Sentiment analysis failed: {e}")
            return self._fallback_analysis(content)

    def _preprocess_text(self, content: str) -> str:
        """Advanced text preprocessing for sentiment analysis"""
        import string

        # Remove extra whitespace
        content = " ".join(content.split())

        # Normalize punctuation (preserve emotional indicators)
        content = re.sub(r"[!]{2,}", "!", content)  # Multiple exclamations to single
        content = re.sub(r"[?]{2,}", "?", content)  # Multiple questions to single
        content = re.sub(r"[.]{3,}", "...", content)  # Multiple dots to ellipsis

        # Handle emoticons and basic emoji (preserve sentiment)
        emoticon_sentiment = {
            ":)": " positive_emoticon ",
            ":-)": " positive_emoticon ",
            ":(": " negative_emoticon ",
            ":-(": " negative_emoticon ",
            ":D": " very_positive_emoticon ",
            ":-D": " very_positive_emoticon ",
            ";)": " positive_emoticon ",
            ":P": " playful_emoticon ",
            ":/": " confused_emoticon ",
            ":|": " neutral_emoticon ",
        }

        for emoticon, replacement in emoticon_sentiment.items():
            content = content.replace(emoticon, replacement)

        return content.strip()

    def _advanced_lexicon_analysis(self, content: str) -> Dict[str, Any]:
        """Enhanced lexicon-based sentiment analysis with intensity and negation handling"""
        words = content.lower().split()
        sentiment_scores = []
        emotions = {
            "anger": 0,
            "joy": 0,
            "fear": 0,
            "sadness": 0,
            "surprise": 0,
            "disgust": 0,
        }

        # Extended emotional lexicon
        emotion_lexicon = {
            # Joy emotions
            "happy": {"sentiment": 0.8, "emotion": "joy"},
            "excited": {"sentiment": 0.7, "emotion": "joy"},
            "delighted": {"sentiment": 0.9, "emotion": "joy"},
            "pleased": {"sentiment": 0.6, "emotion": "joy"},
            "satisfied": {"sentiment": 0.6, "emotion": "joy"},
            "thrilled": {"sentiment": 0.9, "emotion": "joy"},
            # Anger emotions
            "angry": {"sentiment": -0.8, "emotion": "anger"},
            "frustrated": {"sentiment": -0.6, "emotion": "anger"},
            "annoyed": {"sentiment": -0.5, "emotion": "anger"},
            "furious": {"sentiment": -0.9, "emotion": "anger"},
            "irritated": {"sentiment": -0.5, "emotion": "anger"},
            # Sadness emotions
            "sad": {"sentiment": -0.7, "emotion": "sadness"},
            "disappointed": {"sentiment": -0.6, "emotion": "sadness"},
            "upset": {"sentiment": -0.6, "emotion": "sadness"},
            "depressed": {"sentiment": -0.8, "emotion": "sadness"},
            "heartbroken": {"sentiment": -0.9, "emotion": "sadness"},
            # Fear emotions
            "worried": {"sentiment": -0.5, "emotion": "fear"},
            "anxious": {"sentiment": -0.6, "emotion": "fear"},
            "concerned": {"sentiment": -0.4, "emotion": "fear"},
            "nervous": {"sentiment": -0.5, "emotion": "fear"},
            # Surprise emotions
            "surprised": {"sentiment": 0.1, "emotion": "surprise"},
            "amazed": {"sentiment": 0.7, "emotion": "surprise"},
            "shocked": {"sentiment": -0.2, "emotion": "surprise"},
            # Disgust emotions
            "disgusted": {"sentiment": -0.8, "emotion": "disgust"},
            "revolted": {"sentiment": -0.9, "emotion": "disgust"},
        }

        # Intensity modifiers
        intensifiers = {
            "extremely": 2.0,
            "very": 1.5,
            "really": 1.3,
            "so": 1.2,
            "too": 1.1,
            "quite": 1.1,
            "rather": 1.1,
            "pretty": 1.1,
            "fairly": 0.9,
            "somewhat": 0.8,
            "slightly": 0.7,
            "barely": 0.5,
            "hardly": 0.3,
        }

        # Negation handling
        negation_words = {
            "not",
            "no",
            "never",
            "none",
            "nothing",
            "nowhere",
            "nobody",
            "n't",
        }

        i = 0
        while i < len(words):
            word = words[i]

            # Check for negation
            negated = False
            if i > 0 and words[i - 1] in negation_words:
                negated = True
            elif word.endswith("n't"):
                negated = True

            # Check for intensity
            intensity = 1.0
            if i > 0 and words[i - 1] in intensifiers:
                intensity = intensifiers[words[i - 1]]

            # Analyze sentiment
            if word in self.sentiment_lexicon:
                score = self.sentiment_lexicon[word] * intensity
                if negated:
                    score = (
                        -score * 0.8
                    )  # Negation flips and slightly reduces intensity
                sentiment_scores.append(score)

            # Analyze emotions
            if word in emotion_lexicon:
                emotion_data = emotion_lexicon[word]
                emotion_score = emotion_data["sentiment"] * intensity
                if negated:
                    emotion_score = -emotion_score * 0.8
                emotions[emotion_data["emotion"]] += abs(emotion_score)

            i += 1

        # Calculate overall sentiment
        if sentiment_scores:
            avg_sentiment = sum(sentiment_scores) / len(sentiment_scores)
            confidence = min(
                1.0, len(sentiment_scores) / 10.0
            )  # More words = higher confidence
        else:
            avg_sentiment = 0.0
            confidence = 0.1

        # Determine primary emotion
        primary_emotion = max(emotions.items(), key=lambda x: x[1])

        return {
            "sentiment_score": avg_sentiment,
            "confidence": confidence,
            "emotions": emotions,
            "primary_emotion": primary_emotion[0]
            if primary_emotion[1] > 0
            else "neutral",
            "method": "lexicon",
        }

    def _pattern_based_analysis(self, content: str) -> Dict[str, Any]:
        """Pattern-based sentiment analysis for specific business contexts"""

        patterns = {
            "complaint": {
                "patterns": [
                    r"(complaint|complain|dissatisfied|unhappy with|poor quality)",
                    r"(not happy|not satisfied|want refund|terrible service)",
                    r"(worst|horrible|awful|unacceptable|ridiculous)",
                ],
                "sentiment": -0.7,
            },
            "praise": {
                "patterns": [
                    r"(excellent|outstanding|perfect|amazing|wonderful)",
                    r"(love it|highly recommend|very satisfied|exceeded expectations)",
                    r"(great job|thank you|appreciate|fantastic)",
                ],
                "sentiment": 0.8,
            },
            "urgency": {
                "patterns": [
                    r"(urgent|asap|immediately|right now|emergency)",
                    r"(need it today|deadline|time sensitive)",
                ],
                "sentiment": -0.3,  # Slightly negative due to stress
                "urgency": True,
            },
            "frustration": {
                "patterns": [
                    r"(still waiting|how long|when will|tired of waiting)",
                    r"(this is taking|been waiting|no response)",
                ],
                "sentiment": -0.5,
            },
        }

        detected_patterns = []
        total_sentiment = 0.0
        has_urgency = False

        content_lower = content.lower()

        for pattern_type, pattern_data in patterns.items():
            for pattern in pattern_data["patterns"]:
                if re.search(pattern, content_lower):
                    detected_patterns.append(pattern_type)
                    total_sentiment += pattern_data["sentiment"]
                    if pattern_data.get("urgency"):
                        has_urgency = True
                    break  # Only count each pattern type once

        if detected_patterns:
            avg_sentiment = total_sentiment / len(detected_patterns)
            confidence = min(1.0, len(detected_patterns) / 3.0)
        else:
            avg_sentiment = 0.0
            confidence = 0.0

        return {
            "sentiment_score": avg_sentiment,
            "confidence": confidence,
            "patterns": detected_patterns,
            "urgency": has_urgency,
            "method": "pattern",
        }

    async def _enhanced_llm_analysis(
        self, content: str, context: Dict = None
    ) -> Dict[str, Any]:
        """Enhanced LLM-based sentiment analysis with emotion detection"""

        context_str = ""
        if context:
            context_str = (
                f"\nContext: Customer interaction #{context.get('interaction_count', 1)}, "
                + f"Customer type: {context.get('customer_type', 'standard')}"
            )

        prompt = f"""
        Analyze the sentiment and emotions in this customer message. Consider business context.

        Message: "{content}"{context_str}

        Provide detailed analysis including:
        1. Overall sentiment (positive/negative/neutral) and score (-1.0 to 1.0)
        2. Emotional state (joy, anger, fear, sadness, surprise, disgust, neutral)
        3. Urgency level (low/medium/high)
        4. Customer satisfaction indicators
        5. Confidence in analysis (0.0 to 1.0)
        6. Key emotional triggers or phrases

        Respond in JSON format with these exact keys:
        - sentiment: string (positive/negative/neutral)
        - sentiment_score: number (-1.0 to 1.0)
        - primary_emotion: string
        - emotions: object with emotion scores
        - urgency: string (low/medium/high)
        - satisfaction: string (satisfied/neutral/dissatisfied)
        - confidence: number (0.0 to 1.0)
        - key_phrases: array of strings
        - reasoning: string

        JSON Response:
        """

        try:
            response = await self.llm_client.generate_response(
                prompt=prompt, max_tokens=600, temperature=0.2
            )

            return self._parse_llm_sentiment_response(response)

        except Exception as e:
            logger.error(f"LLM sentiment analysis failed: {e}")
            raise

    def _parse_llm_sentiment_response(self, response: str) -> Dict[str, Any]:
        """Parse LLM sentiment analysis response"""
        try:
            import json

            # Extract JSON from response
            json_start = response.find("{")
            json_end = response.rfind("}") + 1

            if json_start == -1 or json_end == 0:
                raise ValueError("No JSON found in response")

            json_str = response[json_start:json_end]
            result = json.loads(json_str)

            # Normalize and validate
            result.setdefault("sentiment", "neutral")
            result.setdefault("sentiment_score", 0.0)
            result.setdefault("primary_emotion", "neutral")
            result.setdefault("emotions", {})
            result.setdefault("urgency", "low")
            result.setdefault("satisfaction", "neutral")
            result.setdefault("confidence", 0.8)
            result.setdefault("key_phrases", [])
            result.setdefault("reasoning", "LLM analysis")

            # Normalize sentiment score
            result["sentiment_score"] = max(
                -1.0, min(1.0, float(result["sentiment_score"]))
            )
            result["confidence"] = max(0.0, min(1.0, float(result["confidence"])))

            result["method"] = "llm"
            return result

        except (json.JSONDecodeError, ValueError) as e:
            logger.warning(f"Failed to parse LLM sentiment response: {e}")
            return {
                "sentiment": "neutral",
                "sentiment_score": 0.0,
                "primary_emotion": "neutral",
                "emotions": {},
                "urgency": "low",
                "confidence": 0.3,
                "method": "llm_fallback",
            }

    def _lexicon_analysis(self, content: str) -> Dict[str, Any]:
        """Perform lexicon-based sentiment analysis"""
        words = content.lower().split()
        sentiment_score = 0.0
        word_count = len(words)

        positive_words = []
        negative_words = []
        intensity_modifiers = []

        # Analyze each word
        for i, word in enumerate(words):
            base_word = re.sub(r"[^\w]", "", word)  # Remove punctuation

            if base_word in self.sentiment_lexicon:
                score = self.sentiment_lexicon[base_word]

                # Check for intensity modifiers before this word
                if i > 0 and words[i - 1] in [
                    "very",
                    "extremely",
                    "really",
                    "so",
                    "too",
                ]:
                    modifier = self.sentiment_lexicon.get(words[i - 1], 1.0)
                    score *= modifier
                    intensity_modifiers.append(words[i - 1])

                # Handle negation
                if i > 0 and words[i - 1] == "not":
                    score *= -1.0

                sentiment_score += score

                # Categorize words
                if score > 0:
                    positive_words.append(word)
                elif score < 0:
                    negative_words.append(word)

        # Normalize score
        if word_count > 0:
            normalized_score = sentiment_score / word_count
        else:
            normalized_score = 0.0

        # Determine sentiment category
        if normalized_score > 0.1:
            sentiment = "positive"
        elif normalized_score < -0.1:
            sentiment = "negative"
        else:
            sentiment = "neutral"

        # Calculate confidence
        confidence = min(abs(normalized_score) * 5, 1.0)

        return {
            "sentiment": sentiment,
            "score": normalized_score,
            "confidence": confidence,
            "positive_words": positive_words,
            "negative_words": negative_words,
            "intensity_modifiers": intensity_modifiers,
            "method": "lexicon",
        }

    async def _llm_analysis(self, content: str) -> Dict[str, Any]:
        """Perform LLM-based sentiment analysis"""
        prompt = f"""
        Analyze the sentiment of the following customer message:
        
        Message: "{content}"
        
        Consider:
        1. Overall sentiment (positive, negative, neutral)
        2. Emotional intensity (low, medium, high)
        3. Urgency level (low, medium, high, critical)
        4. Customer satisfaction level (very dissatisfied, dissatisfied, neutral, satisfied, very satisfied)
        5. Whether escalation might be needed (yes/no)
        
        Respond in JSON format:
        {{
            "sentiment": "positive/negative/neutral",
            "emotional_intensity": "low/medium/high",
            "urgency": "low/medium/high/critical",
            "satisfaction": "very dissatisfied/dissatisfied/neutral/satisfied/very satisfied",
            "needs_escalation": true/false,
            "key_emotional_phrases": ["phrase1", "phrase2"]
        }}
        """

        try:
            response = await self.llm_client.complete(
                prompt=prompt, temperature=0.1, max_tokens=200
            )

            # Parse JSON response
            import json

            result = json.loads(response.strip())

            # Add method indicator
            result["method"] = "llm"

            return result

        except Exception as e:
            logger.error(f"LLM sentiment analysis failed: {e}")
            raise

    def _combine_basic_analyses(
        self, lexicon_result: Dict, pattern_result: Dict
    ) -> Dict[str, Any]:
        """Combine lexicon and pattern-based analyses"""

        # Weight the different methods
        lexicon_weight = 0.6
        pattern_weight = 0.4

        # Combine sentiment scores
        combined_score = (
            lexicon_result["sentiment_score"] * lexicon_weight
            + pattern_result["sentiment_score"] * pattern_weight
        )

        # Combine confidence
        combined_confidence = (
            lexicon_result["confidence"] * lexicon_weight
            + pattern_result["confidence"] * pattern_weight
        )

        # Determine overall sentiment
        if combined_score > 0.1:
            sentiment = "positive"
        elif combined_score < -0.1:
            sentiment = "negative"
        else:
            sentiment = "neutral"

        # Combine emotions
        emotions = lexicon_result.get("emotions", {})

        # Check for urgency
        urgency = "high" if pattern_result.get("urgency", False) else "low"

        return {
            "sentiment": sentiment,
            "sentiment_score": combined_score,
            "confidence": combined_confidence,
            "primary_emotion": lexicon_result.get("primary_emotion", "neutral"),
            "emotions": emotions,
            "urgency": urgency,
            "detected_patterns": pattern_result.get("patterns", []),
            "method": "combined_basic",
        }

    def _merge_analyses(self, basic_result: Dict, llm_result: Dict) -> Dict[str, Any]:
        """Merge basic and LLM analysis results"""

        # LLM gets higher weight for complex analysis
        llm_weight = 0.7
        basic_weight = 0.3

        # Combine sentiment scores
        final_score = (
            basic_result["sentiment_score"] * basic_weight
            + llm_result["sentiment_score"] * llm_weight
        )

        # Use LLM confidence if higher
        final_confidence = max(
            basic_result["confidence"],
            llm_result["confidence"] * 0.9,  # Slight discount for LLM overconfidence
        )

        # Determine final sentiment
        if final_score > 0.1:
            sentiment = "positive"
        elif final_score < -0.1:
            sentiment = "negative"
        else:
            sentiment = "neutral"

        # Prefer LLM's detailed analysis
        primary_emotion = llm_result.get(
            "primary_emotion", basic_result.get("primary_emotion", "neutral")
        )
        emotions = llm_result.get("emotions", basic_result.get("emotions", {}))

        # Combine urgency assessment
        basic_urgency = basic_result.get("urgency", "low")
        llm_urgency = llm_result.get("urgency", "low")

        urgency_map = {"low": 1, "medium": 2, "high": 3}
        final_urgency_level = max(
            urgency_map.get(basic_urgency, 1), urgency_map.get(llm_urgency, 1)
        )
        final_urgency = {v: k for k, v in urgency_map.items()}[final_urgency_level]

        return {
            "sentiment": sentiment,
            "sentiment_score": final_score,
            "confidence": final_confidence,
            "primary_emotion": primary_emotion,
            "emotions": emotions,
            "urgency": final_urgency,
            "satisfaction": llm_result.get("satisfaction", "neutral"),
            "key_phrases": llm_result.get("key_phrases", []),
            "detected_patterns": basic_result.get("detected_patterns", []),
            "reasoning": llm_result.get("reasoning", "Combined analysis"),
            "method": "combined_enhanced",
        }

    def _apply_business_context(self, result: Dict, context: Dict) -> Dict[str, Any]:
        """Apply business context to adjust sentiment analysis"""

        # Adjust sentiment based on customer context
        customer_type = context.get("customer_type", "standard")
        interaction_count = context.get("interaction_count", 1)
        order_value = context.get("order_value", 0)

        # VIP customers get priority treatment
        if customer_type in ["premium", "vip", "enterprise"]:
            if result["sentiment"] == "negative":
                result["urgency"] = "high"  # Escalate VIP issues

        # Multiple interactions suggest ongoing issue
        if interaction_count > 3:
            if result["sentiment"] != "positive":
                result["urgency"] = "medium" if result["urgency"] == "low" else "high"
                result["satisfaction"] = "dissatisfied"

        # High-value orders get special attention
        if order_value > 10000:
            if result["sentiment"] in ["negative", "neutral"]:
                result["urgency"] = "medium" if result["urgency"] == "low" else "high"

        # Add business insights
        result["business_insights"] = {
            "requires_escalation": result["urgency"] == "high",
            "vip_customer": customer_type in ["premium", "vip", "enterprise"],
            "repeat_contact": interaction_count > 1,
            "high_value_interaction": order_value > 5000,
        }

        return result

    def _fallback_analysis(self, content: str) -> Dict[str, Any]:
        """Fallback analysis when all other methods fail"""

        # Very basic sentiment using simple keywords
        positive_words = ["good", "great", "excellent", "happy", "satisfied", "thank"]
        negative_words = ["bad", "poor", "terrible", "angry", "frustrated", "hate"]

        words = content.lower().split()
        positive_count = sum(1 for word in words if word in positive_words)
        negative_count = sum(1 for word in words if word in negative_words)

        if positive_count > negative_count:
            sentiment = "positive"
            score = 0.3
        elif negative_count > positive_count:
            sentiment = "negative"
            score = -0.3
        else:
            sentiment = "neutral"
            score = 0.0

        return {
            "sentiment": sentiment,
            "sentiment_score": score,
            "confidence": 0.2,
            "primary_emotion": "neutral",
            "emotions": {},
            "urgency": "low",
            "method": "fallback",
        }

    def _combine_analyses(
        self, lexicon_result: Dict[str, Any], llm_result: Dict[str, Any]
    ) -> Dict[str, Any]:
        """Combine lexicon and LLM analysis results"""
        combined = {
            "sentiment": llm_result.get("sentiment", lexicon_result["sentiment"]),
            "score": lexicon_result["score"],
            "confidence": (lexicon_result["confidence"] + 0.8)
            / 2,  # LLM adds confidence
            "positive_words": lexicon_result["positive_words"],
            "negative_words": lexicon_result["negative_words"],
            "emotional_intensity": llm_result.get("emotional_intensity", "medium"),
            "urgency": llm_result.get("urgency", "medium"),
            "satisfaction": llm_result.get("satisfaction", "neutral"),
            "needs_escalation": llm_result.get("needs_escalation", False),
            "key_emotional_phrases": llm_result.get("key_emotional_phrases", []),
            "method": "combined",
        }

        # Resolve conflicts between lexicon and LLM
        if (
            lexicon_result["sentiment"] == "positive"
            and llm_result.get("sentiment") == "negative"
        ):
            # Trust LLM more for complex sentiments
            combined["sentiment"] = llm_result["sentiment"]
            combined["confidence_note"] = "LLM overrode lexicon due to context"

        return combined

    def detect_anger_level(self, content: str) -> Dict[str, Any]:
        """Specifically detect anger level in content"""
        anger_keywords = {
            "low": ["upset", "disappointed", "unhappy"],
            "medium": ["angry", "frustrated", "annoyed"],
            "high": ["furious", "outraged", "livid", "enraged"],
        }

        content_lower = content.lower()
        anger_level = "none"
        found_keywords = []

        for level, keywords in anger_keywords.items():
            for keyword in keywords:
                if keyword in content_lower:
                    anger_level = level
                    found_keywords.append(keyword)

        # Check for ALL CAPS (shouting)
        if re.search(r"\b[A-Z]{4,}\b", content):
            anger_level = "high" if anger_level == "none" else anger_level
            found_keywords.append("ALL_CAPS")

        # Check for multiple exclamation marks
        if content.count("!") >= 3:
            anger_level = "medium" if anger_level == "none" else anger_level
            found_keywords.append("MULTIPLE_EXCLAMATIONS")

        return {
            "anger_level": anger_level,
            "found_keywords": found_keywords,
            "requires_immediate_attention": anger_level in ["medium", "high"],
        }
