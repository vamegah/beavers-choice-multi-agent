# src/config/__init__.py
"""
Configuration package for the multi-agent system.
Contains settings, logging, and agent registry.
"""

from src.config.agent_registry import (
    AgentCapability,
    AgentRegistry,
    AgentStatus,
    agent_registry,
)
from src.config.logging import AgentLogger, ContextLogger, get_logger, setup_logging
from src.config.settings import settings

__all__ = [
    "settings",
    "get_logger",
    "AgentLogger",
    "ContextLogger",
    "setup_logging",
    "AgentRegistry",
    "agent_registry",
    "AgentStatus",
    "AgentCapability",
]
