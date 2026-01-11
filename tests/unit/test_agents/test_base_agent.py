# tests/unit/test_agents/test_base_agent.py
from unittest.mock import AsyncMock, patch

import pytest

from src.agents.base.base_agent import BaseAgent
from src.core.domain.agent import AgentRole
from src.core.schemas import Message


class TestBaseAgent:
    """Test base agent functionality"""

    @pytest.fixture
    def base_agent(self):
        """Create a concrete test agent"""
        from src.core.constants import MessageType

        class TestConcreteAgent(BaseAgent):
            async def process(self, message, context=None):
                return Message(
                    content="Processed",
                    message_type=MessageType.AGENT_RESPONSE,
                    sender_role=self.role,
                )

            async def _perform_task(self, task):
                return {"result": "success"}

        return TestConcreteAgent(
            agent_id="test_agent_001", role=AgentRole.SALES, name="Test Agent"
        )

    @pytest.mark.asyncio
    async def test_agent_initialization(self, base_agent):
        """Test agent initialization"""
        from src.core.constants import AgentStatus

        assert base_agent.agent_id == "test_agent_001"
        assert base_agent.role == AgentRole.SALES
        assert base_agent.name == "Test Agent"
        assert base_agent.state.status == AgentStatus.IDLE

    @pytest.mark.asyncio
    async def test_process_message(self, base_agent, sample_message):
        """Test message processing"""
        from src.core.constants import MessageType

        response = await base_agent.process(sample_message)

        assert response.message_type == MessageType.AGENT_RESPONSE
        assert response.content == "Processed"
        assert response.sender_role == AgentRole.SALES

    @pytest.mark.asyncio
    async def test_execute_task(self, base_agent, sample_task):
        """Test task execution"""
        from src.core.constants import AgentStatus

        result = await base_agent.execute_task(sample_task)

        assert result == {"result": "success"}
        assert base_agent.state.status == AgentStatus.IDLE

    def test_add_tool(self, base_agent):
        """Test adding tools to agent"""

        def test_tool(x):
            return x * 2

        base_agent.add_tool("double", test_tool)

        assert "double" in base_agent.tools
        assert "double" in base_agent.capabilities
        assert base_agent.tools["double"]["function"](5) == 10

    @pytest.mark.asyncio
    async def test_get_status(self, base_agent):
        """Test agent status retrieval"""
        from src.core.constants import AgentStatus

        status = base_agent.get_status()

        assert status["agent_id"] == "test_agent_001"
        assert status["role"] == "sales_agent"
        assert status["status"] == AgentStatus.IDLE.value
        assert "capabilities" in status
