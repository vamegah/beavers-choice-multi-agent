import asyncio
from datetime import datetime, timedelta
from typing import Any, Dict
from unittest.mock import AsyncMock, MagicMock, patch
import pytest

# src/config/test_agent_registry.py
"""
Comprehensive tests for the agent registry system.
Tests cover registration, discovery, health monitoring, and task execution.
"""


from src.config.agent_registry import (
    AgentCapability,
    AgentHealth,
    AgentMetadata,
    AgentRegistration,
    AgentRegistry,
    AgentStatus,
)


# Mock agent for testing
class MockAgent:
    """Mock agent instance for testing"""

    def __init__(self, agent_id: str = "test_agent"):
        self.agent_id = agent_id
        self.initialized = False
        self.shutdown_called = False

    async def initialize(self):
        self.initialized = True

    async def shutdown(self):
        self.shutdown_called = True

    async def execute(self, task_data: Dict[str, Any]) -> Dict[str, Any]:
        return {"status": "success", "result": "Task completed"}

    async def clear_cache(self):
        pass

    def get_current_load(self) -> float:
        return 0.5


@pytest.fixture
async def agent_registry():
    """Create a fresh agent registry for each test"""
    registry = AgentRegistry()
    yield registry
    # Cleanup
    agents = list(registry.agents.keys())
    for agent_id in agents:
        await registry.unregister_agent(agent_id)


@pytest.fixture
def mock_agent():
    """Create a mock agent instance"""
    return MockAgent()


@pytest.fixture
async def registered_agent(agent_registry, mock_agent):
    """Register a test agent"""
    await agent_registry.register_agent(
        agent_id="test_agent_001",
        name="Test Agent",
        description="Test agent for unit tests",
        capabilities=[AgentCapability.PRODUCT_RECOMMENDATION],
        instance=mock_agent,
        priority=5,
        tags=["test", "mock"],
    )
    return "test_agent_001"


class TestAgentRegistration:
    """Tests for agent registration functionality"""

    @pytest.mark.asyncio
    async def test_register_new_agent(self, agent_registry, mock_agent):
        """Test registering a new agent"""
        result = await agent_registry.register_agent(
            agent_id="sales_001",
            name="Sales Agent",
            description="Handles sales inquiries",
            capabilities=[
                AgentCapability.PRODUCT_RECOMMENDATION,
                AgentCapability.PRICING_QUOTE,
            ],
            instance=mock_agent,
            priority=7,
            tags=["sales", "customer-facing"],
        )

        assert result is True
        assert "sales_001" in agent_registry.agents
        assert "Sales Agent" in agent_registry.name_index

        # Verify registration details
        agent = agent_registry.agents["sales_001"]
        assert agent.metadata.name == "Sales Agent"
        assert agent.priority == 7
        assert len(agent.capabilities) == 2
        assert AgentCapability.PRODUCT_RECOMMENDATION in agent.capabilities

    @pytest.mark.asyncio
    async def test_register_duplicate_agent_id(self, agent_registry, registered_agent):
        """Test that duplicate agent IDs are rejected"""
        result = await agent_registry.register_agent(
            agent_id=registered_agent,
            name="Duplicate Agent",
            description="Should fail",
            capabilities=[AgentCapability.CUSTOMER_SUPPORT],
        )

        assert result is False

    @pytest.mark.asyncio
    async def test_register_duplicate_name(self, agent_registry, registered_agent):
        """Test that duplicate agent names are rejected"""
        result = await agent_registry.register_agent(
            agent_id="different_id",
            name="Test Agent",  # Same name as registered_agent
            description="Should fail",
            capabilities=[AgentCapability.CUSTOMER_SUPPORT],
        )

        assert result is False

    @pytest.mark.asyncio
    async def test_unregister_agent(self, agent_registry, registered_agent):
        """Test unregistering an agent"""
        result = await agent_registry.unregister_agent(registered_agent)

        assert result is True
        assert registered_agent not in agent_registry.agents
        assert "Test Agent" not in agent_registry.name_index

    @pytest.mark.asyncio
    async def test_unregister_nonexistent_agent(self, agent_registry):
        """Test unregistering a non-existent agent"""
        result = await agent_registry.unregister_agent("nonexistent_agent")
        assert result is False


class TestAgentDiscovery:
    """Tests for agent discovery and search functionality"""

    @pytest.mark.asyncio
    async def test_find_agents_by_capability(self, agent_registry, mock_agent):
        """Test finding agents by capability"""
        # Register multiple agents with different capabilities
        await agent_registry.register_agent(
            agent_id="sales_001",
            name="Sales Agent 1",
            description="Sales agent",
            capabilities=[AgentCapability.PRODUCT_RECOMMENDATION],
            instance=mock_agent,
            priority=7,
        )

        await agent_registry.register_agent(
            agent_id="sales_002",
            name="Sales Agent 2",
            description="Sales agent",
            capabilities=[AgentCapability.PRODUCT_RECOMMENDATION],
            instance=mock_agent,
            priority=5,
        )

        await agent_registry.register_agent(
            agent_id="support_001",
            name="Support Agent",
            description="Support agent",
            capabilities=[AgentCapability.CUSTOMER_SUPPORT],
            instance=mock_agent,
            priority=6,
        )

        # Find agents with product recommendation capability
        agents = await agent_registry.find_agents_by_capability(
            AgentCapability.PRODUCT_RECOMMENDATION
        )

        assert len(agents) == 2
        assert agents[0].metadata.agent_id == "sales_001"  # Higher priority first

    @pytest.mark.asyncio
    async def test_find_agents_with_filters(self, agent_registry, mock_agent):
        """Test finding agents with priority and load filters"""
        await agent_registry.register_agent(
            agent_id="agent_high_priority",
            name="High Priority Agent",
            description="High priority",
            capabilities=[AgentCapability.PRICING_QUOTE],
            instance=mock_agent,
            priority=9,
        )

        await agent_registry.register_agent(
            agent_id="agent_low_priority",
            name="Low Priority Agent",
            description="Low priority",
            capabilities=[AgentCapability.PRICING_QUOTE],
            instance=mock_agent,
            priority=3,
        )

        # Find agents with minimum priority of 5
        agents = await agent_registry.find_agents_by_capability(
            AgentCapability.PRICING_QUOTE, min_priority=5
        )

        assert len(agents) == 1
        assert agents[0].metadata.agent_id == "agent_high_priority"

    @pytest.mark.asyncio
    async def test_find_agents_by_tags(self, agent_registry, mock_agent):
        """Test finding agents with required tags"""
        await agent_registry.register_agent(
            agent_id="agent_with_tags",
            name="Tagged Agent",
            description="Has tags",
            capabilities=[AgentCapability.DATA_ANALYSIS],
            instance=mock_agent,
            tags=["analytics", "reporting"],
        )

        await agent_registry.register_agent(
            agent_id="agent_without_tags",
            name="Untagged Agent",
            description="No tags",
            capabilities=[AgentCapability.DATA_ANALYSIS],
            instance=mock_agent,
        )

        # Find agents with required tags
        agents = await agent_registry.find_agents_by_capability(
            AgentCapability.DATA_ANALYSIS, required_tags=["analytics"]
        )

        assert len(agents) == 1
        assert agents[0].metadata.agent_id == "agent_with_tags"

    @pytest.mark.asyncio
    async def test_get_agent_by_id(self, agent_registry, registered_agent):
        """Test retrieving agent by ID"""
        agent = await agent_registry.get_agent_by_id(registered_agent)

        assert agent is not None
        assert agent.metadata.agent_id == registered_agent
        assert agent.metadata.name == "Test Agent"

    @pytest.mark.asyncio
    async def test_get_agent_by_name(self, agent_registry, registered_agent):
        """Test retrieving agent by name"""
        agent = await agent_registry.get_agent_by_name("Test Agent")

        assert agent is not None
        assert agent.metadata.agent_id == registered_agent


class TestAgentHealth:
    """Tests for agent health monitoring"""

    @pytest.mark.asyncio
    async def test_update_agent_health_success(self, agent_registry, registered_agent):
        """Test updating agent health with successful operation"""
        result = await agent_registry.update_agent_health(
            agent_id=registered_agent, success=True, response_time_ms=150.0
        )

        assert result is True

        agent = agent_registry.agents[registered_agent]
        assert agent.health.total_requests == 1
        assert agent.health.successful_requests == 1
        assert agent.health.failed_requests == 0

    @pytest.mark.asyncio
    async def test_update_agent_health_failure(self, agent_registry, registered_agent):
        """Test updating agent health with failed operation"""
        result = await agent_registry.update_agent_health(
            agent_id=registered_agent,
            success=False,
            error="Test error",
        )

        assert result is True

        agent = agent_registry.agents[registered_agent]
        assert agent.health.total_requests == 1
        assert agent.health.successful_requests == 0
        assert agent.health.failed_requests == 1
        assert agent.health.last_error == "Test error"

    @pytest.mark.asyncio
    async def test_update_agent_status(self, agent_registry, registered_agent):
        """Test updating agent status"""
        result = await agent_registry.update_agent_status(
            registered_agent, AgentStatus.BUSY
        )

        assert result is True

        agent = agent_registry.agents[registered_agent]
        assert agent.health.status == AgentStatus.BUSY

    @pytest.mark.asyncio
    async def test_check_agent_health(self, agent_registry, registered_agent):
        """Test checking if agent is healthy"""
        is_healthy = await agent_registry.check_agent_health(registered_agent)
        assert is_healthy is True

    @pytest.mark.asyncio
    async def test_check_unhealthy_agent(self, agent_registry, registered_agent):
        """Test checking unhealthy agent"""
        # Set agent to error status
        await agent_registry.update_agent_status(registered_agent, AgentStatus.ERROR)

        is_healthy = await agent_registry.check_agent_health(registered_agent)
        assert is_healthy is False


class TestAgentTaskExecution:
    """Tests for task execution through registry"""

    @pytest.mark.asyncio
    async def test_execute_task_success(self, agent_registry, mock_agent):
        """Test successful task execution"""
        await agent_registry.register_agent(
            agent_id="executor_001",
            name="Executor Agent",
            description="Executes tasks",
            capabilities=[AgentCapability.ORDER_PROCESSING],
            instance=mock_agent,
            priority=5,
        )

        result = await agent_registry.execute_task(
            capability=AgentCapability.ORDER_PROCESSING,
            task_data={"order_id": "ORD-123"},
            timeout=5.0,
        )

        assert result is not None
        assert result["status"] == "success"

    @pytest.mark.asyncio
    async def test_execute_task_no_suitable_agent(self, agent_registry):
        """Test task execution with no suitable agent"""
        result = await agent_registry.execute_task(
            capability=AgentCapability.NEGOTIATION,
            task_data={"test": "data"},
        )

        assert result is None

    @pytest.mark.asyncio
    async def test_execute_task_timeout(self, agent_registry):
        """Test task execution timeout"""

        class SlowAgent:
            async def execute(self, task_data):
                await asyncio.sleep(10)  # Simulate slow task
                return {"status": "success"}

        slow_agent = SlowAgent()

        await agent_registry.register_agent(
            agent_id="slow_agent",
            name="Slow Agent",
            description="Slow execution",
            capabilities=[AgentCapability.BILLING],
            instance=slow_agent,
        )

        result = await agent_registry.execute_task(
            capability=AgentCapability.BILLING,
            task_data={"test": "data"},
            timeout=0.5,  # Short timeout
        )

        assert result is None


class TestAgentDeployment:
    """Tests for agent deployment functionality"""

    @pytest.mark.asyncio
    async def test_deploy_agent(self, agent_registry, mock_agent):
        """Test deploying an agent to environment"""
        await agent_registry.register_agent(
            agent_id="deploy_test",
            name="Deploy Test Agent",
            description="Test deployment",
            capabilities=[AgentCapability.CUSTOMER_SUPPORT],
            instance=mock_agent,
        )

        result = await agent_registry.deploy_agent(
            agent_id="deploy_test", target_environment="staging"
        )

        assert result is True
        assert mock_agent.initialized is True

        agent = agent_registry.agents["deploy_test"]
        assert agent.metadata.config["environment"] == "staging"

    @pytest.mark.asyncio
    async def test_deploy_nonexistent_agent(self, agent_registry):
        """Test deploying a non-existent agent"""
        result = await agent_registry.deploy_agent("nonexistent", "production")
        assert result is False


class TestAgentCacheManagement:
    """Tests for cache management"""

    @pytest.mark.asyncio
    async def test_clear_agent_cache(self, agent_registry, mock_agent):
        """Test clearing cache for specific agent"""
        await agent_registry.register_agent(
            agent_id="cache_test",
            name="Cache Test Agent",
            description="Test cache",
            capabilities=[AgentCapability.DOCUMENT_RETRIEVAL],
            instance=mock_agent,
        )

        # Add some metrics
        agent_registry.response_times["cache_test"] = [100.0, 150.0, 200.0]
        agent_registry.request_counters["cache_test"] = 10

        result = await agent_registry.clear_agent_caches(agent_id="cache_test")

        assert result is True
        assert agent_registry.response_times["cache_test"] == []
        assert agent_registry.request_counters["cache_test"] == 0

    @pytest.mark.asyncio
    async def test_clear_all_agent_caches(self, agent_registry, mock_agent):
        """Test clearing all agent caches"""
        await agent_registry.register_agent(
            agent_id="cache_test_1",
            name="Cache Test 1",
            description="Test cache",
            capabilities=[AgentCapability.MARKET_RESEARCH],
            instance=mock_agent,
        )

        agent_registry.response_times["cache_test_1"] = [100.0]
        agent_registry.request_counters["cache_test_1"] = 5

        result = await agent_registry.clear_agent_caches()

        assert result is True
        assert len(agent_registry.response_times) == 0
        assert len(agent_registry.request_counters) == 0


class TestAgentRestart:
    """Tests for agent restart functionality"""

    @pytest.mark.asyncio
    async def test_restart_agent(self, agent_registry, mock_agent):
        """Test restarting an agent"""
        await agent_registry.register_agent(
            agent_id="restart_test",
            name="Restart Test Agent",
            description="Test restart",
            capabilities=[AgentCapability.QUALITY_ASSURANCE],
            instance=mock_agent,
        )

        result = await agent_registry.restart_agent("restart_test")

        assert result is True
        assert mock_agent.shutdown_called is True
        assert mock_agent.initialized is True

    @pytest.mark.asyncio
    async def test_restart_nonexistent_agent(self, agent_registry):
        """Test restarting a non-existent agent"""
        result = await agent_registry.restart_agent("nonexistent")
        assert result is False


class TestSystemHealth:
    """Tests for system-wide health monitoring"""

    @pytest.mark.asyncio
    async def test_get_system_health(self, agent_registry, mock_agent):
        """Test getting overall system health"""
        # Register healthy agents
        await agent_registry.register_agent(
            agent_id="healthy_1",
            name="Healthy Agent 1",
            description="Healthy",
            capabilities=[AgentCapability.LOGISTICS_PLANNING],
            instance=mock_agent,
        )

        await agent_registry.register_agent(
            agent_id="healthy_2",
            name="Healthy Agent 2",
            description="Healthy",
            capabilities=[AgentCapability.COMPLIANCE_CHECK],
            instance=mock_agent,
        )

        health = await agent_registry.get_system_health()

        assert health["total_agents"] == 2
        assert health["ready_agents"] == 2
        assert health["error_rate"] == 0.0
        assert health["health_status"] == "healthy"

    @pytest.mark.asyncio
    async def test_get_all_agents_status(self, agent_registry, mock_agent):
        """Test getting status for all agents"""
        await agent_registry.register_agent(
            agent_id="status_test",
            name="Status Test Agent",
            description="Test status",
            capabilities=[AgentCapability.INVOICE_GENERATION],
            instance=mock_agent,
        )

        statuses = await agent_registry.get_all_agents_status()

        assert len(statuses) == 1
        assert statuses[0]["agent_id"] == "status_test"
        assert statuses[0]["name"] == "Status Test Agent"
        assert "health" in statuses[0]
