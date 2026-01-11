# src/utils/llm/client.py
"""
LLM Client Abstraction with multiple provider support
"""
import asyncio
import json
import logging
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Callable, Dict, List, Optional, Union

import anthropic
from openai import AsyncOpenAI
from tenacity import (
    retry,
    retry_if_exception_type,
    stop_after_attempt,
    wait_exponential,
)

from src.core.exceptions import LLMError, RateLimitError, ValidationError
from src.utils.resilience.retry import RetryConfig, async_retry_with_backoff

logger = logging.getLogger(__name__)


@dataclass
class LLMConfig:
    """Configuration for LLM client"""

    provider: str = "openai"
    model: str = "gpt-4"
    temperature: float = 0.7
    max_tokens: int = 2000
    top_p: float = 0.9
    frequency_penalty: float = 0.0
    presence_penalty: float = 0.0
    timeout: int = 30
    max_retries: int = 3
    cache_enabled: bool = True
    streaming: bool = False


@dataclass
class LLMResponse:
    """Structured LLM response"""

    content: str
    model: str
    usage: Dict[str, int] = field(
        default_factory=lambda: {
            "prompt_tokens": 0,
            "completion_tokens": 0,
            "total_tokens": 0,
        }
    )
    finish_reason: str = "stop"
    raw_response: Any = None
    latency_ms: float = 0.0


class LLMClient(ABC):
    """Abstract base class for LLM clients"""

    def __init__(self, config: LLMConfig):
        self.config = config
        self._cache: Dict[str, LLMResponse] = {}
        self._request_count = 0
        self._error_count = 0

    @abstractmethod
    async def generate(
        self,
        prompt: str,
        system_prompt: Optional[str] = None,
        temperature: Optional[float] = None,
        max_tokens: Optional[int] = None,
        **kwargs,
    ) -> LLMResponse:
        """Generate text from prompt"""
        pass

    @abstractmethod
    async def generate_stream(
        self,
        prompt: str,
        system_prompt: Optional[str] = None,
        temperature: Optional[float] = None,
        **kwargs,
    ):
        """Generate streaming response"""
        pass

    async def generate_with_cache(
        self, prompt: str, system_prompt: Optional[str] = None, **kwargs
    ) -> LLMResponse:
        """Generate with caching"""
        if not self.config.cache_enabled:
            return await self.generate(prompt, system_prompt, **kwargs)

        cache_key = self._create_cache_key(prompt, system_prompt, kwargs)

        if cache_key in self._cache:
            logger.debug(f"Cache hit for key: {cache_key[:50]}...")
            return self._cache[cache_key]

        response = await self.generate(prompt, system_prompt, **kwargs)
        self._cache[cache_key] = response

        # Limit cache size
        if len(self._cache) > 1000:
            self._cache.pop(next(iter(self._cache)))

        return response

    def _create_cache_key(
        self, prompt: str, system_prompt: Optional[str], kwargs: Dict
    ) -> str:
        """Create cache key from prompt and parameters"""
        key_parts = [
            prompt,
            system_prompt or "",
            str(kwargs.get("temperature", self.config.temperature)),
            str(kwargs.get("max_tokens", self.config.max_tokens)),
        ]
        return hash("|".join(key_parts))

    def get_stats(self) -> Dict[str, Any]:
        """Get client statistics"""
        return {
            "request_count": self._request_count,
            "error_count": self._error_count,
            "cache_size": len(self._cache),
            "cache_hit_rate": self._calculate_cache_hit_rate(),
        }

    def _calculate_cache_hit_rate(self) -> float:
        """Calculate cache hit rate"""
        total = self._request_count + len(self._cache)
        if total == 0:
            return 0.0
        return len(self._cache) / total


class OpenAIClient(LLMClient):
    """OpenAI client implementation"""

    def __init__(self, config: LLMConfig, api_key: Optional[str] = None):
        super().__init__(config)
        self.client = AsyncOpenAI(api_key=api_key)

    @async_retry_with_backoff(RetryConfig(max_retries=3, base_delay=1.0))
    async def generate(
        self,
        prompt: str,
        system_prompt: Optional[str] = None,
        temperature: Optional[float] = None,
        max_tokens: Optional[int] = None,
        **kwargs,
    ) -> LLMResponse:
        """Generate using OpenAI API"""
        start_time = datetime.now()

        try:
            messages = []
            if system_prompt:
                messages.append({"role": "system", "content": system_prompt})
            messages.append({"role": "user", "content": prompt})

            response = await self.client.chat.completions.create(
                model=self.config.model,
                messages=messages,
                temperature=temperature or self.config.temperature,
                max_tokens=max_tokens or self.config.max_tokens,
                top_p=self.config.top_p,
                frequency_penalty=self.config.frequency_penalty,
                presence_penalty=self.config.presence_penalty,
                timeout=self.config.timeout,
                **kwargs,
            )

            end_time = datetime.now()
            latency_ms = (end_time - start_time).total_seconds() * 1000

            self._request_count += 1

            return LLMResponse(
                content=response.choices[0].message.content,
                model=response.model,
                usage={
                    "prompt_tokens": response.usage.prompt_tokens,
                    "completion_tokens": response.usage.completion_tokens,
                    "total_tokens": response.usage.total_tokens,
                },
                finish_reason=response.choices[0].finish_reason,
                raw_response=response,
                latency_ms=latency_ms,
            )

        except Exception as e:
            self._error_count += 1
            logger.error(f"OpenAI API error: {e}")

            if "rate limit" in str(e).lower():
                raise RateLimitError(f"OpenAI rate limit exceeded: {e}")
            elif "timeout" in str(e).lower():
                raise TimeoutError(f"OpenAI request timeout: {e}")
            else:
                raise LLMError(f"OpenAI API error: {e}")

    async def generate_stream(
        self,
        prompt: str,
        system_prompt: Optional[str] = None,
        temperature: Optional[float] = None,
        **kwargs,
    ):
        """Generate streaming response"""
        messages = []
        if system_prompt:
            messages.append({"role": "system", "content": system_prompt})
        messages.append({"role": "user", "content": prompt})

        stream = await self.client.chat.completions.create(
            model=self.config.model,
            messages=messages,
            temperature=temperature or self.config.temperature,
            stream=True,
            **kwargs,
        )

        async for chunk in stream:
            if chunk.choices[0].delta.content is not None:
                yield chunk.choices[0].delta.content


class AnthropicClient(LLMClient):
    """Anthropic Claude client implementation"""

    def __init__(self, config: LLMConfig, api_key: Optional[str] = None):
        super().__init__(config)
        self.client = anthropic.AsyncAnthropic(api_key=api_key)

    @async_retry_with_backoff(RetryConfig(max_retries=3, base_delay=1.0))
    async def generate(
        self,
        prompt: str,
        system_prompt: Optional[str] = None,
        temperature: Optional[float] = None,
        max_tokens: Optional[int] = None,
        **kwargs,
    ) -> LLMResponse:
        """Generate using Anthropic Claude API"""
        start_time = datetime.now()

        try:
            response = await self.client.messages.create(
                model=self.config.model,
                system=system_prompt or "",
                messages=[{"role": "user", "content": prompt}],
                temperature=temperature or self.config.temperature,
                max_tokens=max_tokens or self.config.max_tokens,
                **kwargs,
            )

            end_time = datetime.now()
            latency_ms = (end_time - start_time).total_seconds() * 1000

            self._request_count += 1

            return LLMResponse(
                content=response.content[0].text,
                model=response.model,
                usage={
                    "input_tokens": response.usage.input_tokens,
                    "output_tokens": response.usage.output_tokens,
                },
                finish_reason=response.stop_reason,
                raw_response=response,
                latency_ms=latency_ms,
            )

        except Exception as e:
            self._error_count += 1
            logger.error(f"Anthropic API error: {e}")

            if "rate limit" in str(e).lower():
                raise RateLimitError(f"Anthropic rate limit exceeded: {e}")
            else:
                raise LLMError(f"Anthropic API error: {e}")

    async def generate_stream(
        self,
        prompt: str,
        system_prompt: Optional[str] = None,
        temperature: Optional[float] = None,
        **kwargs,
    ):
        """Generate streaming response"""
        with self.client.messages.stream(
            model=self.config.model,
            system=system_prompt or "",
            messages=[{"role": "user", "content": prompt}],
            temperature=temperature or self.config.temperature,
            max_tokens=self.config.max_tokens,
            **kwargs,
        ) as stream:
            async for text in stream.text_stream:
                yield text


class MockLLMClient(LLMClient):
    """Mock LLM client for testing"""

    def __init__(self, config: LLMConfig):
        super().__init__(config)
        self._responses: List[str] = []
        self._response_index = 0

    def set_responses(self, responses: List[str]):
        """Set mock responses"""
        self._responses = responses
        self._response_index = 0

    async def generate(
        self,
        prompt: str,
        system_prompt: Optional[str] = None,
        temperature: Optional[float] = None,
        max_tokens: Optional[int] = None,
        **kwargs,
    ) -> LLMResponse:
        """Generate mock response"""
        await asyncio.sleep(0.1)  # Simulate latency

        if self._responses:
            response = self._responses[self._response_index % len(self._responses)]
            self._response_index += 1
        else:
            response = f"Mock response to: {prompt[:50]}..."

        self._request_count += 1

        return LLMResponse(
            content=response,
            model="mock-model",
            usage={
                "prompt_tokens": len(prompt),
                "completion_tokens": len(response),
                "total_tokens": len(prompt) + len(response),
            },
            finish_reason="stop",
            latency_ms=100.0,
        )

    async def generate_stream(
        self,
        prompt: str,
        system_prompt: Optional[str] = None,
        temperature: Optional[float] = None,
        **kwargs,
    ):
        """Generate mock streaming response"""
        response = f"Mock streaming response to: {prompt[:50]}..."
        for char in response:
            yield char
            await asyncio.sleep(0.01)


class LLMClientFactory:
    """Factory for creating LLM clients"""

    @staticmethod
    def create_client(
        provider: str = "openai",
        model: str = None,
        api_key: Optional[str] = None,
        **kwargs,
    ) -> LLMClient:
        """Create LLM client based on provider"""
        config = LLMConfig(provider=provider, **kwargs)

        if model:
            config.model = model

        if provider.lower() == "openai":
            return OpenAIClient(config, api_key)
        elif provider.lower() == "anthropic":
            return AnthropicClient(config, api_key)
        elif provider.lower() == "mock":
            return MockLLMClient(config)
        else:
            raise ValueError(f"Unsupported LLM provider: {provider}")
