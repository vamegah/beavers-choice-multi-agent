import asyncio
from datetime import datetime, timedelta
from unittest.mock import AsyncMock, MagicMock, Mock, patch
import pytest
from src.agents.management.supervisor_agent import SimpleHealthChecker, SupervisorAgent
from src.core.schemas import Message
from src.utils.llm.prompt_templates import AgentRole

# src/agents/management/test_supervisor_agent.py


@pytest.fixture
def supervisor_agent():
    """Create a supervisor agent instance for testing"""
    agent = SupervisorAgent()
    return agent


@pytest.fixture
def mock_specialized_agent():
    """Create a mock specialized agent"""
    mock_agent = MagicMock()
    mock_agent.agent_id = "test_agent_001"
    mock_agent.name = "Test Agent"
    mock_agent.role = AgentRole.SALES
    mock_agent.capabilities = ["test_capability"]
    mock_agent.get_status = MagicMock(
        return_value={
            "agent_id": "test_agent_001",
            "name": "Test Agent",
            "role": "sales",
            "status": "idle",
            "capabilities": ["test_capability"],
            "active_tasks": 0,
            "metrics": {"tasks_completed": 10, "tasks_failed": 1},
        }
    )
    mock_agent.cleanup = AsyncMock()
    mock_agent.state = MagicMock()
    mock_agent.state.status = "idle"
    mock_agent.state.last_activity = datetime.now()
    return mock_agent


class TestSimpleHealthChecker:
    """Test cases for SimpleHealthChecker"""

    @pytest.mark.asyncio
    async def test_check_system_health_returns_healthy_status(self):
        """Test that health check returns healthy status"""
        checker = SimpleHealthChecker()
        result = await checker.check_system_health()

        assert result["status"] == "healthy"
        assert "timestamp" in result
        assert result["uptime"] == "healthy"
        assert "services" in result
        assert result["services"]["agents"] == "operational"

    @pytest.mark.asyncio
    async def test_check_system_health_updates_last_check(self):
        """Test that health check updates last_check timestamp"""
        checker = SimpleHealthChecker()
        initial_check = checker.last_check

        await asyncio.sleep(0.1)
        await checker.check_system_health()

        assert checker.last_check > initial_check


class TestSupervisorAgent:
    """Test cases for SupervisorAgent"""

    def test_initialization(self, supervisor_agent):
        """Test supervisor agent initialization"""
        assert supervisor_agent.role == AgentRole.SUPERVISOR
        assert supervisor_agent.name == "System Supervisor"
        assert "system_monitoring" in supervisor_agent.capabilities
        assert supervisor_agent.agent_registry == {}
        assert len(supervisor_agent.alerts) == 0
        assert supervisor_agent.thresholds["response_time"] == 10.0

    def test_register_agent(self, supervisor_agent, mock_specialized_agent):
        """Test registering an agent for supervision"""
        supervisor_agent.register_agent(mock_specialized_agent)

        assert "test_agent_001" in supervisor_agent.agent_registry
        agent_info = supervisor_agent.agent_registry["test_agent_001"]
        assert agent_info["agent"] == mock_specialized_agent
        assert "metrics" in agent_info
        assert agent_info["metrics"]["total_requests"] == 0

    @pytest.mark.asyncio
    async def test_start_monitoring_creates_tasks(self, supervisor_agent):
        """Test that start_monitoring creates background tasks"""
        await supervisor_agent.start_monitoring()

        assert len(supervisor_agent._monitoring_tasks) == 3
        assert all(
            isinstance(task, asyncio.Task)
            for task in supervisor_agent._monitoring_tasks
        )

        # Cleanup
        await supervisor_agent.stop_monitoring()

    @pytest.mark.asyncio
    async def test_stop_monitoring_cancels_tasks(self, supervisor_agent):
        """Test that stop_monitoring cancels all tasks"""
        await supervisor_agent.start_monitoring()
        initial_task_count = len(supervisor_agent._monitoring_tasks)

        await supervisor_agent.stop_monitoring()

        assert len(supervisor_agent._monitoring_tasks) == 0
        assert initial_task_count == 3

    @pytest.mark.asyncio
    async def test_process_system_status_command(
        self, supervisor_agent, mock_specialized_agent
    ):
        """Test processing system status command"""
        supervisor_agent.register_agent(mock_specialized_agent)
        supervisor_agent.llm_client = AsyncMock()
        supervisor_agent.llm_client.generate = AsyncMock(
            return_value='{"action": "system_status", "agent_id": null, "parameters": {}}'
        )

        message = Message(
            sender_role=AgentRole.GENERAL, content="Show me system status", metadata={}
        )

        response = await supervisor_agent.process(message)

        assert response.role == AgentRole.SUPERVISOR
        assert "System Status" in response.content
        assert "system_status" in response.metadata

    @pytest.mark.asyncio
    async def test_process_agent_status_command_no_agent_id(
        self, supervisor_agent, mock_specialized_agent
    ):
        """Test processing agent status command without specific agent ID"""
        supervisor_agent.register_agent(mock_specialized_agent)
        supervisor_agent.llm_client = AsyncMock()
        supervisor_agent.llm_client.generate = AsyncMock(
            return_value='{"action": "agent_status", "agent_id": null, "parameters": {}}'
        )

        message = Message(
            sender_role=AgentRole.GENERAL, content="List all agents", metadata={}
        )

        response = await supervisor_agent.process(message)

        assert "Registered Agents" in response.content
        assert "Test Agent" in response.content

    @pytest.mark.asyncio
    async def test_process_agent_status_command_with_agent_id(
        self, supervisor_agent, mock_specialized_agent
    ):
        """Test processing agent status command with specific agent ID"""
        supervisor_agent.register_agent(mock_specialized_agent)
        supervisor_agent.llm_client = AsyncMock()
        supervisor_agent.llm_client.generate = AsyncMock(
            return_value='{"action": "agent_status", "agent_id": "test_agent_001", "parameters": {}}'
        )

        message = Message(
            sender_role=AgentRole.GENERAL,
            content="Show status for agent test_agent_001",
            metadata={},
        )

        response = await supervisor_agent.process(message)

        assert "Agent: Test Agent" in response.content
        assert "test_agent_001" in response.content
        assert "Performance Metrics" in response.content

    @pytest.mark.asyncio
    async def test_process_restart_agent_command_success(
        self, supervisor_agent, mock_specialized_agent
    ):
        """Test restarting an agent successfully"""
        supervisor_agent.register_agent(mock_specialized_agent)
        supervisor_agent.llm_client = AsyncMock()
        supervisor_agent.llm_client.generate = AsyncMock(
            return_value='{"action": "restart_agent", "agent_id": "test_agent_001", "parameters": {}}'
        )

        message = Message(
            sender_role=AgentRole.GENERAL,
            content="Restart agent test_agent_001",
            metadata={},
        )

        response = await supervisor_agent.process(message)

        assert "restarted successfully" in response.content
        assert response.metadata["restart_successful"] is True
        mock_specialized_agent.cleanup.assert_called_once()

    @pytest.mark.asyncio
    async def test_process_restart_agent_command_not_found(self, supervisor_agent):
        """Test restarting a non-existent agent"""
        supervisor_agent.llm_client = AsyncMock()
        supervisor_agent.llm_client.generate = AsyncMock(
            return_value='{"action": "restart_agent", "agent_id": "nonexistent", "parameters": {}}'
        )

        message = Message(
            sender_role=AgentRole.GENERAL,
            content="Restart agent nonexistent",
            metadata={},
        )

        response = await supervisor_agent.process(message)

        assert "not found" in response.content
        assert "error" in response.metadata

    @pytest.mark.asyncio
    async def test_process_get_alerts_command_no_alerts(self, supervisor_agent):
        """Test getting alerts when none exist"""
        supervisor_agent.llm_client = AsyncMock()
        supervisor_agent.llm_client.generate = AsyncMock(
            return_value='{"action": "get_alerts", "agent_id": null, "parameters": {}}'
        )

        message = Message(
            sender_role=AgentRole.GENERAL, content="Show me alerts", metadata={}
        )

        response = await supervisor_agent.process(message)

        assert "No active alerts" in response.content
        assert response.metadata["alert_count"] == 0

    @pytest.mark.asyncio
    async def test_process_get_alerts_command_with_alerts(self, supervisor_agent):
        """Test getting alerts when alerts exist"""
        # Create some test alerts
        supervisor_agent._create_alert(
            agent_id="test_agent",
            alert_type="performance",
            message="High response time",
            severity="medium",
        )
        supervisor_agent._create_alert(
            agent_id="system",
            alert_type="system_cpu",
            message="High CPU usage",
            severity="high",
        )

        supervisor_agent.llm_client = AsyncMock()
        supervisor_agent.llm_client.generate = AsyncMock(
            return_value='{"action": "get_alerts", "agent_id": null, "parameters": {}}'
        )

        message = Message(
            sender_role=AgentRole.GENERAL, content="Show me alerts", metadata={}
        )

        response = await supervisor_agent.process(message)

        assert "Active Alerts" in response.content
        assert response.metadata["alert_count"] == 2
        assert response.metadata["unresolved_alerts"] == 2

    @pytest.mark.asyncio
    async def test_process_clear_alerts_resolved_only(self, supervisor_agent):
        """Test clearing only resolved alerts"""
        # Create resolved and unresolved alerts
        supervisor_agent._create_alert("agent1", "test", "Resolved", "low")
        supervisor_agent.alerts[0]["resolved"] = True
        supervisor_agent._create_alert("agent2", "test", "Unresolved", "medium")

        supervisor_agent.llm_client = AsyncMock()
        supervisor_agent.llm_client.generate = AsyncMock(
            return_value='{"action": "clear_alerts", "agent_id": null, "parameters": {"resolved_only": true}}'
        )

        message = Message(
            sender_role=AgentRole.GENERAL, content="Clear resolved alerts", metadata={}
        )

        response = await supervisor_agent.process(message)

        assert response.metadata["cleared_count"] == 1
        assert response.metadata["remaining_alerts"] == 1
        assert len(supervisor_agent.alerts) == 1

    @pytest.mark.asyncio
    async def test_process_clear_alerts_all(self, supervisor_agent):
        """Test clearing all alerts"""
        supervisor_agent._create_alert("agent1", "test", "Alert 1", "low")
        supervisor_agent._create_alert("agent2", "test", "Alert 2", "medium")

        supervisor_agent.llm_client = AsyncMock()
        supervisor_agent.llm_client.generate = AsyncMock(
            return_value='{"action": "clear_alerts", "agent_id": null, "parameters": {"resolved_only": false}}'
        )

        message = Message(
            sender_role=AgentRole.GENERAL, content="Clear all alerts", metadata={}
        )

        response = await supervisor_agent.process(message)

        assert response.metadata["cleared_count"] == 2
        assert response.metadata["remaining_alerts"] == 0
        assert len(supervisor_agent.alerts) == 0

    @pytest.mark.asyncio
    async def test_process_set_threshold_command_success(self, supervisor_agent):
        """Test setting a threshold successfully"""
        supervisor_agent.llm_client = AsyncMock()
        supervisor_agent.llm_client.generate = AsyncMock(
            return_value='{"action": "set_threshold", "agent_id": null, "parameters": {"type": "response_time", "value": 15.0}}'
        )

        message = Message(
            sender_role=AgentRole.GENERAL,
            content="Set response time threshold to 15 seconds",
            metadata={},
        )

        response = await supervisor_agent.process(message)

        assert "updated" in response.content
        assert supervisor_agent.thresholds["response_time"] == 15.0
        assert response.metadata["new_value"] == 15.0

    @pytest.mark.asyncio
    async def test_process_set_threshold_command_invalid_type(self, supervisor_agent):
        """Test setting an invalid threshold type"""
        supervisor_agent.llm_client = AsyncMock()
        supervisor_agent.llm_client.generate = AsyncMock(
            return_value='{"action": "set_threshold", "agent_id": null, "parameters": {"type": "invalid", "value": 10}}'
        )

        message = Message(
            sender_role=AgentRole.GENERAL, content="Set invalid threshold", metadata={}
        )

        response = await supervisor_agent.process(message)

        assert "Unknown threshold type" in response.content
        assert "error" in response.metadata

    @pytest.mark.asyncio
    async def test_process_unknown_command(self, supervisor_agent):
        """Test handling unknown command"""
        supervisor_agent.llm_client = AsyncMock()
        supervisor_agent.llm_client.generate = AsyncMock(
            return_value='{"action": "unknown_action", "agent_id": null, "parameters": {}}'
        )

        message = Message(
            sender_role=AgentRole.GENERAL, content="Do something unknown", metadata={}
        )

        response = await supervisor_agent.process(message)

        assert "Unknown supervisor command" in response.content

    def test_create_alert(self, supervisor_agent):
        """Test creating an alert"""
        supervisor_agent._create_alert(
            agent_id="test_agent",
            alert_type="performance",
            message="High response time",
            severity="high",
        )

        assert len(supervisor_agent.alerts) == 1
        alert = supervisor_agent.alerts[0]
        assert alert["agent_id"] == "test_agent"
        assert alert["type"] == "performance"
        assert alert["message"] == "High response time"
        assert alert["severity"] == "high"
        assert alert["resolved"] is False

    def test_create_alert_trims_old_alerts(self, supervisor_agent):
        """Test that creating alerts trims old ones when max is reached"""
        supervisor_agent.max_alerts = 5

        # Create more alerts than max
        for i in range(10):
            supervisor_agent._create_alert(
                agent_id=f"agent_{i}",
                alert_type="test",
                message=f"Alert {i}",
                severity="low",
            )

        assert len(supervisor_agent.alerts) == 5

    def test_check_agent_health_healthy(self, supervisor_agent, mock_specialized_agent):
        """Test checking health of a healthy agent"""
        supervisor_agent.register_agent(mock_specialized_agent)
        agent_info = supervisor_agent.agent_registry["test_agent_001"]

        # Set healthy metrics
        agent_info["metrics"]["total_requests"] = 100
        agent_info["metrics"]["failed_requests"] = 5
        agent_info["metrics"]["avg_response_time"] = 2.0

        is_healthy = supervisor_agent._check_agent_health(agent_info)
        assert is_healthy is True

    def test_check_agent_health_high_error_rate(
        self, supervisor_agent, mock_specialized_agent
    ):
        """Test checking health of agent with high error rate"""
        supervisor_agent.register_agent(mock_specialized_agent)
        agent_info = supervisor_agent.agent_registry["test_agent_001"]

        # Set unhealthy metrics - high error rate
        agent_info["metrics"]["total_requests"] = 100
        agent_info["metrics"]["failed_requests"] = 20  # 20% error rate
        agent_info["metrics"]["avg_response_time"] = 2.0

        is_healthy = supervisor_agent._check_agent_health(agent_info)
        assert is_healthy is False

    def test_check_agent_health_high_response_time(
        self, supervisor_agent, mock_specialized_agent
    ):
        """Test checking health of agent with high response time"""
        supervisor_agent.register_agent(mock_specialized_agent)
        agent_info = supervisor_agent.agent_registry["test_agent_001"]

        # Set unhealthy metrics - high response time
        agent_info["metrics"]["total_requests"] = 100
        agent_info["metrics"]["failed_requests"] = 5
        agent_info["metrics"]["avg_response_time"] = 25.0  # > 2x threshold of 10s

        is_healthy = supervisor_agent._check_agent_health(agent_info)
        assert is_healthy is False

    @pytest.mark.asyncio
    async def test_get_system_status_calculates_health_percentage(
        self, supervisor_agent, mock_specialized_agent
    ):
        """Test that system status calculates health percentage correctly"""
        # Register multiple agents with different health states
        for i in range(5):
            agent = MagicMock()
            agent.agent_id = f"agent_{i}"
            agent.name = f"Agent {i}"
            agent.role = AgentRole.SALES
            agent.capabilities = ["test"]
            agent.get_status = MagicMock(return_value={"status": "idle"})
            supervisor_agent.register_agent(agent)

        # Make some agents unhealthy
        supervisor_agent.agent_registry["agent_3"]["metrics"]["total_requests"] = 100
        supervisor_agent.agent_registry["agent_3"]["metrics"]["failed_requests"] = 30
        supervisor_agent.agent_registry["agent_4"]["metrics"]["total_requests"] = 100
        supervisor_agent.agent_registry["agent_4"]["metrics"][
            "avg_response_time"
        ] = 50.0

        response = await supervisor_agent._get_system_status({})

        assert response.metadata["agent_count"] == 5
        assert response.metadata["healthy_count"] == 3
        assert response.metadata["health_percentage"] == 60.0

    @pytest.mark.asyncio
    async def test_parse_supervisor_command_handles_json_parse_error(
        self, supervisor_agent
    ):
        """Test that parse command handles JSON parse errors gracefully"""
        supervisor_agent.llm_client = AsyncMock()
        supervisor_agent.llm_client.generate = AsyncMock(return_value="invalid json")

        result = await supervisor_agent._parse_supervisor_command("test command")

        # Should return default system_status action
        assert result["action"] == "system_status"
        assert result["agent_id"] is None

    @pytest.mark.asyncio
    async def test_process_handles_exceptions(self, supervisor_agent):
        """Test that process method handles exceptions gracefully"""
        supervisor_agent.llm_client = AsyncMock()
        supervisor_agent.llm_client.generate = AsyncMock(
            side_effect=Exception("Test error")
        )

        message = Message(
            sender_role=AgentRole.GENERAL, content="Cause an error", metadata={}
        )

        response = await supervisor_agent.process(message)

        assert "Supervisor error" in response.content
        assert "error" in response.metadata
