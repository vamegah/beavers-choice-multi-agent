# tests/integration/test_api/test_agent_api_simple.py
"""
Simplified Integration tests for Agent API endpoints using direct function calls
"""
import pytest
from unittest.mock import AsyncMock, MagicMock, patch
from datetime import datetime

from src.config.agent_registry import agent_registry, AgentCapability
from src.core.schemas import Message
from src.utils.llm.prompt_templates import AgentRole


@pytest.mark.integration
class TestAgentAPISimple:
    """Simplified integration tests for agent API routes"""

    @pytest.mark.asyncio
    async def test_agent_registry_functionality(self):
        """Test that agent_registry can register and retrieve agents"""
        from src.config.agent_registry import AgentStatus

        # Register a test agent
        test_agent = AsyncMock()
        test_agent.agent_id = "test_agent_123"
        test_agent.process = AsyncMock(
            return_value=Message(
                content="Test response",
                message_type="agent_response",
                sender_role=AgentRole.GENERAL,
            )
        )
        test_agent.execute = AsyncMock(
            return_value={"status": "success", "message": "Task completed"}
        )

        success = await agent_registry.register_agent(
            agent_id="test_agent_123",
            name="Test Agent",
            description="A test agent for integration testing",
            capabilities=[AgentCapability.CUSTOMER_SUPPORT],
            instance=test_agent,
            priority=5,
        )

        assert success, "Agent registration should succeed"

        # Retrieve the agent
        registered_agent = await agent_registry.get_agent_by_id("test_agent_123")
        assert registered_agent is not None
        assert registered_agent.metadata.name == "Test Agent"
        assert registered_agent.metadata.agent_id == "test_agent_123"
        assert AgentCapability.CUSTOMER_SUPPORT in registered_agent.capabilities

        # Clean up
        await agent_registry.unregister_agent("test_agent_123")

    @pytest.mark.asyncio
    async def test_agent_status_retrieval(self):
        """Test retrieving agent status from registry"""
        # Register a test agent
        test_agent = AsyncMock()
        test_agent.agent_id = "status_test_agent"

        await agent_registry.register_agent(
            agent_id="status_test_agent",
            name="Status Test Agent",
            description="Agent for testing status retrieval",
            capabilities=[AgentCapability.DATA_ANALYSIS],
            instance=test_agent,
            priority=5,
        )

        # Get status
        status = await agent_registry.get_agent_status("status_test_agent")
        assert status is not None
        assert status["name"] == "Status Test Agent"
        assert "status" in status
        assert "health" in status

        # Clean up
        await agent_registry.unregister_agent("status_test_agent")

    @pytest.mark.asyncio
    async def test_agent_capabilities_query(self):
        """Test querying agents by capability"""
        # Register multiple test agents
        for i in range(3):
            test_agent = AsyncMock()
            test_agent.agent_id = f"cap_test_agent_{i}"

            await agent_registry.register_agent(
                agent_id=f"cap_test_agent_{i}",
                name=f"Capability Test Agent {i}",
                description=f"Agent {i} for capability testing",
                capabilities=[AgentCapability.PRODUCT_RECOMMENDATION],
                instance=test_agent,
                priority=5,
            )

        # Query by capability
        agents = await agent_registry.find_agents_by_capability(
            capability=AgentCapability.PRODUCT_RECOMMENDATION,
            min_priority=1,
            max_load=1.0,
        )

        assert len(agents) >= 3, "Should find at least the 3 registered agents"

        # Clean up
        for i in range(3):
            await agent_registry.unregister_agent(f"cap_test_agent_{i}")

    @pytest.mark.asyncio
    async def test_agent_error_handling(self):
        """Test error handling in agent execution"""
        # Register an agent that will fail
        failing_agent = AsyncMock()
        failing_agent.agent_id = "failing_agent"
        failing_agent.execute = AsyncMock(side_effect=Exception("Simulated failure"))

        await agent_registry.register_agent(
            agent_id="failing_agent",
            name="Failing Agent",
            description="Agent that simulates failures",
            capabilities=[AgentCapability.TECHNICAL_SUPPORT],
            instance=failing_agent,
            priority=5,
        )

        # Attempt task execution - should handle error gracefully
        result = await agent_registry.execute_task(
            capability=AgentCapability.TECHNICAL_SUPPORT,
            task_data={"message": "This will fail"},
            timeout=5.0,
        )

        # Result should be None due to error
        assert result is None

        # Clean up
        await agent_registry.unregister_agent("failing_agent")

    @pytest.mark.asyncio
    async def test_agent_update_status(self):
        """Test updating agent status"""
        from src.config.agent_registry import AgentStatus

        # Register test agent
        test_agent = AsyncMock()
        test_agent.agent_id = "update_test_agent"

        await agent_registry.register_agent(
            agent_id="update_test_agent",
            name="Update Test Agent",
            description="Agent for status update testing",
            capabilities=[AgentCapability.REPORT_GENERATION],
            instance=test_agent,
            priority=5,
        )

        # Update status
        success = await agent_registry.update_agent_status(
            agent_id="update_test_agent", status=AgentStatus.MAINTENANCE
        )

        assert success, "Status update should succeed"

        # Verify status change
        status = await agent_registry.get_agent_status("update_test_agent")
        assert status["status"] == AgentStatus.MAINTENANCE.value

        # Clean up
        await agent_registry.unregister_agent("update_test_agent")

    @pytest.mark.asyncio
    async def test_all_agents_status(self):
        """Test getting status for all agents"""
        # Register a few test agents
        for i in range(2):
            test_agent = AsyncMock()
            test_agent.agent_id = f"all_status_agent_{i}"

            await agent_registry.register_agent(
                agent_id=f"all_status_agent_{i}",
                name=f"All Status Agent {i}",
                description=f"Agent {i} for all-status testing",
                capabilities=[AgentCapability.DECISION_SUPPORT],
                instance=test_agent,
                priority=5,
            )

        # Get all agents status
        all_statuses = await agent_registry.get_all_agents_status()
        assert isinstance(all_statuses, list)
        assert len(all_statuses) >= 2

        # Clean up
        for i in range(2):
            await agent_registry.unregister_agent(f"all_status_agent_{i}")
