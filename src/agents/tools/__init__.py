# src/agents/tools/__init__.py
import logging
from typing import Any, Dict, Optional

from .api_tools import APITools
from .calculator_tools import CalculatorTools, Currency, Unit
from .database_tools import DatabaseTools
from .rag_tools import RAGTools, RetrievalMethod
from .validation_tools import ValidationTools

__all__ = [
    "DatabaseTools",
    "APITools",
    "RAGTools",
    "RetrievalMethod",
    "CalculatorTools",
    "Currency",
    "Unit",
    "ValidationTools",
]


# Create a tools registry for easy access
class ToolsRegistry:
    """Registry for managing tool instances"""

    def __init__(self):
        self._tools: Dict[str, Any] = {}

    def register_tool(self, name: str, tool_instance: Any):
        """Register a tool instance"""
        self._tools[name] = tool_instance

    def get_tool(self, name: str) -> Optional[Any]:
        """Get a tool instance by name"""
        return self._tools.get(name)

    def get_all_tools(self) -> Dict[str, Any]:
        """Get all registered tools"""
        return self._tools.copy()

    async def health_check_all(self) -> Dict[str, Any]:
        """Perform health check on all tools"""
        results = {}
        for name, tool in self._tools.items():
            if hasattr(tool, "health_check"):
                try:
                    results[name] = await tool.health_check()
                except Exception as e:
                    results[name] = {"status": "error", "error": str(e)}
        return results


# Set up module-level logger
logger = logging.getLogger(__name__)

# Global tools registry instance
tools_registry = ToolsRegistry()


def initialize_default_tools():
    """Initialize default tools and register them"""
    # Create tool instances
    db_tools = DatabaseTools()
    api_tools = APITools()
    rag_tools = RAGTools()
    calculator_tools = CalculatorTools()
    validation_tools = ValidationTools()

    # Register tools
    tools_registry.register_tool("database", db_tools)
    tools_registry.register_tool("api", api_tools)
    tools_registry.register_tool("rag", rag_tools)
    tools_registry.register_tool("calculator", calculator_tools)
    tools_registry.register_tool("validation", validation_tools)

    logger.info("Default tools initialized and registered")

    return tools_registry
