# src/routing/core/route.py
"""
Route definition for the routing system.
Separated to avoid circular imports.
"""
from dataclasses import dataclass
from typing import List

from src.core.domain.agent import AgentRole


@dataclass
class Route:
    """Route definition for directing requests to appropriate agents"""

    agent_role: AgentRole
    confidence: float
    reason: str
    required_capabilities: List[str]
    estimated_processing_time: float = 0.0
