# tests/unit/test_orchestration/test_orchestrator.py
from unittest.mock import AsyncMock, MagicMock, Mock, patch

import pytest

from src.core.domain.agent import AgentRole
from src.core.schemas import Task, Workflow
from src.orchestration.manager.orchestrator import Orchestrator


class TestOrchestrator:
    """Test orchestrator functionality"""

    @pytest.fixture
    def orchestrator(self):
        """Create orchestrator with mocked dependencies"""
        with (
            patch("src.orchestration.manager.orchestrator.WorkflowManager") as mock_wf,
            patch("src.orchestration.manager.orchestrator.AgentRegistry") as mock_reg,
        ):
            mock_wf_instance = AsyncMock()
            mock_reg_instance = MagicMock()

            # Mock agent registry
            mock_reg_instance.get_agent.return_value = AsyncMock()

            orchestrator = Orchestrator(
                workflow_manager=mock_wf_instance, agent_registry=mock_reg_instance
            )

            return orchestrator

    @pytest.mark.asyncio
    async def test_execute_sequential_workflow(self, orchestrator):
        """Test sequential workflow execution"""
        # Mock workflow
        mock_workflow = MagicMock()
        mock_workflow.workflow_id = "wf_123"
        mock_workflow.tasks = [
            MagicMock(assigned_to=AgentRole.SALES, description="Sales task"),
            MagicMock(assigned_to=AgentRole.PRICING, description="Pricing task"),
        ]

        orchestrator.workflow_manager.get_workflow.return_value = mock_workflow
        orchestrator.workflow_manager.execute_workflow.return_value = {
            "results": ["result1", "result2"],
            "status": "completed",
        }

        result = await orchestrator.execute_workflow("wf_123")

        assert result["status"] == "completed"
        orchestrator.workflow_manager.execute_workflow.assert_called_once_with("wf_123")

    @pytest.mark.asyncio
    async def test_create_workflow(self, orchestrator):
        """Test workflow creation"""
        agents = [AgentRole.SALES, AgentRole.INVENTORY, AgentRole.PRICING]
        input_data = {"customer_id": "cust_123", "product": "A4 paper"}

        mock_workflow = MagicMock()
        orchestrator.workflow_manager.create_workflow.return_value = mock_workflow

        result = await orchestrator.create_workflow(
            name="Sales Process",
            agents=agents,
            input_data=input_data,
            pattern="sequential",
        )

        assert result == mock_workflow
        orchestrator.workflow_manager.create_workflow.assert_called_once_with(
            name="Sales Process",
            agents=agents,
            input_data=input_data,
            pattern="sequential",
        )

    @pytest.mark.asyncio
    async def test_parallel_execution(self, orchestrator):
        """Test parallel task execution"""
        tasks = [
            {"agent": AgentRole.SALES, "task": {"action": "quote"}},
            {"agent": AgentRole.INVENTORY, "task": {"action": "check"}},
            {"agent": AgentRole.PRICING, "task": {"action": "calculate"}},
        ]

        # Mock agent responses
        mock_responses = [
            {"result": "quote_generated"},
            {"result": "inventory_checked"},
            {"result": "price_calculated"},
        ]

        # Create mock agents for each role
        mock_sales = AsyncMock()
        mock_sales.execute_task = AsyncMock(return_value=mock_responses[0])

        mock_inventory = AsyncMock()
        mock_inventory.execute_task = AsyncMock(return_value=mock_responses[1])

        mock_pricing = AsyncMock()
        mock_pricing.execute_task = AsyncMock(return_value=mock_responses[2])

        # Mock get_agent to return different agents
        agent_map = {
            AgentRole.SALES: mock_sales,
            AgentRole.INVENTORY: mock_inventory,
            AgentRole.PRICING: mock_pricing,
        }
        orchestrator.agent_registry.get_agent = Mock(
            side_effect=lambda role: agent_map.get(role)
        )

        results = await orchestrator.execute_parallel(tasks)

        assert len(results) == 3
        assert results[0]["result"] == "quote_generated"
        assert results[1]["result"] == "inventory_checked"
        assert results[2]["result"] == "price_calculated"
