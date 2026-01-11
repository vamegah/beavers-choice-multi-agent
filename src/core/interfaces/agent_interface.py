# src/core/interfaces/agent_interface.py
"""
Interfaces for agents and agent factories
"""
from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Any, Callable, Dict, List, Optional

from src.utils.llm.prompt_templates import AgentRole

from ..constants import AgentStatus
from ..domain.agent import AgentCapability
from ..exceptions import AgentError


@dataclass
class AgentConfig:
    """Configuration for agent instantiation"""

    agent_id: str
    role: AgentRole
    name: str
    description: str
    capabilities: List[AgentCapability]
    config: Dict[str, Any]
    dependencies: List[str] = None


class AgentInterface(ABC):
    """Interface that all agents must implement"""

    @property
    @abstractmethod
    def agent_id(self) -> str:
        """Get agent ID"""
        pass

    @property
    @abstractmethod
    def role(self) -> AgentRole:
        """Get agent role"""
        pass

    @property
    @abstractmethod
    def status(self) -> AgentStatus:
        """Get agent status"""
        pass

    @abstractmethod
    async def initialize(self) -> None:
        """Initialize the agent"""
        pass

    @abstractmethod
    async def process(self, input_data: Dict[str, Any]) -> Dict[str, Any]:
        """Process input and return output"""
        pass

    @abstractmethod
    async def cleanup(self) -> None:
        """Cleanup agent resources"""
        pass

    @abstractmethod
    async def update_status(self, status: AgentStatus) -> None:
        """Update agent status"""
        pass

    @abstractmethod
    def has_capability(self, capability: AgentCapability) -> bool:
        """Check if agent has a specific capability"""
        pass

    @abstractmethod
    def get_metrics(self) -> Dict[str, Any]:
        """Get agent metrics"""
        pass

    @abstractmethod
    def to_dict(self) -> Dict[str, Any]:
        """Convert agent to dictionary representation"""
        pass


class AgentFactory(ABC):
    """Factory interface for creating agents"""

    @abstractmethod
    def create_agent(self, config: AgentConfig) -> AgentInterface:
        """Create an agent from configuration"""
        pass

    @abstractmethod
    def get_supported_roles(self) -> List[AgentRole]:
        """Get list of agent roles this factory can create"""
        pass

    @abstractmethod
    async def validate_config(self, config: AgentConfig) -> List[str]:
        """Validate agent configuration"""
        pass

    @abstractmethod
    async def cleanup_agent(self, agent: AgentInterface) -> None:
        """Cleanup agent resources"""
        pass
