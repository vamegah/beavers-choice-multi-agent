# src/utils/llm/__init__.py
"""
LLM Utilities for Beaver's Choice Paper Company Multi-Agent System
Provides abstraction over multiple LLM providers with retry, caching, and prompt management.
"""

from .client import AnthropicClient, LLMClient, MockLLMClient, OpenAIClient
from .prompt_templates import (
    PromptManager,
    PromptTemplate,
    SalesTemplates,
    SupportTemplates,
)
from .response_parser import JSONResponseParser, ResponseParser, StructuredOutputParser

__all__ = [
    "LLMClient",
    "OpenAIClient",
    "AnthropicClient",
    "MockLLMClient",
    "PromptTemplate",
    "PromptManager",
    "SalesTemplates",
    "SupportTemplates",
    "ResponseParser",
    "JSONResponseParser",
    "StructuredOutputParser",
]
