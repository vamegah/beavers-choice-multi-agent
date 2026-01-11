import asyncio
from datetime import datetime
from unittest.mock import AsyncMock, MagicMock, patch
import pytest
from src.agents.management.orchestration_agent import OrchestrationAgent
from src.core.schemas import Message, Task, Workflow
from src.utils.llm.prompt_templates import AgentRole

# src/agents/management/test_orchestration_agent.py


@pytest.fixture
def orchestration_agent():
    """Create an orchestration agent instance for testing"""
    agent = OrchestrationAgent()
    agent.llm_client = AsyncMock()
    agent.orchestrator = AsyncMock()
    return agent


@pytest.fixture
def sample_workflow():
    """Create a sample workflow for testing"""
    import uuid

    return Workflow(
        id=uuid.uuid4(),
        name="Test Workflow",
        description="Test workflow description",
        tasks=[
            Task(
                description="Task 1",
                assigned_to=AgentRole.SALES,
            ),
            Task(
                description="Task 2",
                assigned_to=AgentRole.PRICING,
            ),
        ],
        status="created",
    )


class TestOrchestrationAgentInitialization:
    """Test orchestration agent initialization"""

    def test_agent_initialization(self, orchestration_agent):
        """Test that agent initializes with correct properties"""
        assert orchestration_agent.role == AgentRole.ORCHESTRATION
        assert orchestration_agent.name == "Workflow Orchestrator"
        assert "workflow_management" in orchestration_agent.capabilities
        assert "agent_coordination" in orchestration_agent.capabilities

    def test_workflow_templates_loaded(self, orchestration_agent):
        """Test that workflow templates are properly loaded"""
        assert "sales_process" in orchestration_agent.workflow_templates
        assert "customer_support" in orchestration_agent.workflow_templates
        assert "order_fulfillment" in orchestration_agent.workflow_templates

    def test_patterns_initialized(self, orchestration_agent):
        """Test that workflow patterns are initialized"""
        assert "sequential" in orchestration_agent.patterns
        assert "parallel" in orchestration_agent.patterns
        assert "conditional" in orchestration_agent.patterns


class TestOrchestrationCommandParsing:
    """Test orchestration command parsing"""

    @pytest.mark.asyncio
    async def test_parse_create_workflow_command(self, orchestration_agent):
        """Test parsing create workflow command"""
        orchestration_agent.llm_client.generate.return_value = """{
            "action": "create_workflow",
            "template": "sales_process",
            "parameters": {"input_data": {"customer_id": "123"}}
        }"""

        command = await orchestration_agent._parse_orchestration_command(
            "Create a sales workflow for customer 123"
        )

        assert command["action"] == "create_workflow"
        assert command["template"] == "sales_process"

    @pytest.mark.asyncio
    async def test_parse_execute_workflow_command(self, orchestration_agent):
        """Test parsing execute workflow command"""
        orchestration_agent.llm_client.generate.return_value = """{
            "action": "execute_workflow",
            "workflow_id": "wf_123"
        }"""

        command = await orchestration_agent._parse_orchestration_command(
            "Execute workflow wf_123"
        )

        assert command["action"] == "execute_workflow"
        assert command["workflow_id"] == "wf_123"

    @pytest.mark.asyncio
    async def test_parse_get_status_command(self, orchestration_agent):
        """Test parsing get status command"""
        orchestration_agent.llm_client.generate.return_value = """{
            "action": "get_status",
            "workflow_id": "wf_123"
        }"""

        command = await orchestration_agent._parse_orchestration_command(
            "Get status of workflow wf_123"
        )

        assert command["action"] == "get_status"

    @pytest.mark.asyncio
    async def test_parse_fallback_for_invalid_json(self, orchestration_agent):
        """Test fallback parsing when JSON parsing fails"""
        orchestration_agent.llm_client.generate.return_value = "Invalid JSON"

        command = await orchestration_agent._parse_orchestration_command(
            "Create a new workflow"
        )

        assert command["action"] == "create_workflow"
        assert command["workflow_id"] is None


class TestWorkflowCreation:
    """Test workflow creation functionality"""

    @pytest.mark.asyncio
    async def test_create_workflow_from_template(
        self, orchestration_agent, sample_workflow
    ):
        """Test creating workflow from template"""
        orchestration_agent.orchestrator._create_workflow_execution = AsyncMock(
            return_value=sample_workflow
        )

        command = {
            "action": "create_workflow",
            "template": "sales_process",
            "parameters": {"input_data": {"customer_id": "123"}},
        }

        response = await orchestration_agent._create_workflow(command, {})

        assert isinstance(response, Message)
        assert "Created workflow" in response.content
        assert response.metadata["workflow_id"] == str(sample_workflow.id)
        assert str(sample_workflow.id) in orchestration_agent.active_workflows

    @pytest.mark.asyncio
    async def test_create_custom_workflow(self, orchestration_agent, sample_workflow):
        """Test creating custom workflow with agent list"""
        orchestration_agent.orchestrator.create_workflow = AsyncMock(
            return_value=sample_workflow
        )

        command = {
            "action": "create_workflow",
            "parameters": {
                "agents": [
                    {"role": AgentRole.SALES, "task": "Handle customer inquiry"},
                    {"role": AgentRole.PRICING, "task": "Calculate price"},
                ],
                "name": "Custom Sales Flow",
                "input_data": {"customer_id": "456"},
            },
        }

        response = await orchestration_agent._create_workflow(command, {})

        assert isinstance(response, Message)
        assert "Created workflow" in response.content
        assert orchestration_agent.orchestrator.create_workflow.called

    @pytest.mark.asyncio
    async def test_create_workflow_without_template_or_agents(
        self, orchestration_agent
    ):
        """Test error when creating workflow without template or agents"""
        command = {"action": "create_workflow", "parameters": {}}

        response = await orchestration_agent._create_workflow(command, {})

        assert "specify a workflow template" in response.content
        assert "error" in response.metadata


class TestWorkflowExecution:
    """Test workflow execution functionality"""

    @pytest.mark.asyncio
    async def test_execute_workflow_success(self, orchestration_agent, sample_workflow):
        """Test successful workflow execution"""
        workflow_id = "wf_123"
        orchestration_agent.active_workflows[workflow_id] = {
            "workflow": sample_workflow,
            "created_at": datetime.now().isoformat(),
            "status": "created",
        }

        orchestration_agent.orchestrator.execute_workflow = AsyncMock(
            return_value={"status": "completed", "results": []}
        )

        command = {"action": "execute_workflow", "workflow_id": workflow_id}

        response = await orchestration_agent._execute_workflow(command, {})

        assert "completed successfully" in response.content
        assert response.metadata["status"] == "completed"
        assert (
            orchestration_agent.active_workflows[workflow_id]["status"] == "completed"
        )

    @pytest.mark.asyncio
    async def test_execute_workflow_not_found(self, orchestration_agent):
        """Test executing non-existent workflow"""
        command = {"action": "execute_workflow", "workflow_id": "wf_nonexistent"}

        response = await orchestration_agent._execute_workflow(command, {})

        assert "not found" in response.content
        assert "error" in response.metadata

    @pytest.mark.asyncio
    async def test_execute_workflow_failure(self, orchestration_agent, sample_workflow):
        """Test workflow execution failure"""
        workflow_id = "wf_123"
        orchestration_agent.active_workflows[workflow_id] = {
            "workflow": sample_workflow,
            "created_at": datetime.now().isoformat(),
            "status": "created",
        }

        orchestration_agent.orchestrator.execute_workflow = AsyncMock(
            side_effect=Exception("Execution failed")
        )

        command = {"action": "execute_workflow", "workflow_id": workflow_id}

        response = await orchestration_agent._execute_workflow(command, {})

        assert "failed" in response.content
        assert response.metadata["status"] == "failed"
        assert orchestration_agent.active_workflows[workflow_id]["status"] == "failed"

    @pytest.mark.asyncio
    async def test_execute_workflow_without_id(self, orchestration_agent):
        """Test executing workflow without providing ID"""
        command = {"action": "execute_workflow"}

        response = await orchestration_agent._execute_workflow(command, {})

        assert "provide a workflow ID" in response.content


class TestWorkflowStatus:
    """Test workflow status retrieval"""

    @pytest.mark.asyncio
    async def test_get_specific_workflow_status(
        self, orchestration_agent, sample_workflow
    ):
        """Test getting status of specific workflow"""
        workflow_id = "wf_123"
        orchestration_agent.active_workflows[workflow_id] = {
            "workflow": sample_workflow,
            "created_at": datetime.now().isoformat(),
            "status": "completed",
        }

        command = {"action": "get_status", "workflow_id": workflow_id}

        response = await orchestration_agent._get_workflow_status(command, {})

        assert workflow_id in response.content
        assert response.metadata["workflow_id"] == workflow_id
        assert response.metadata["status"] == "completed"

    @pytest.mark.asyncio
    async def test_get_all_workflows_status(self, orchestration_agent, sample_workflow):
        """Test getting status of all workflows"""
        orchestration_agent.active_workflows["wf_1"] = {
            "workflow": sample_workflow,
            "status": "completed",
        }
        orchestration_agent.active_workflows["wf_2"] = {
            "workflow": sample_workflow,
            "status": "failed",
        }
        orchestration_agent.active_workflows["wf_3"] = {
            "workflow": sample_workflow,
            "status": "created",
        }

        command = {"action": "get_status"}

        response = await orchestration_agent._get_workflow_status(command, {})

        assert "Active workflows: 3" in response.content
        assert response.metadata["completed"] == 1
        assert response.metadata["failed"] == 1

    @pytest.mark.asyncio
    async def test_get_status_workflow_not_found(self, orchestration_agent):
        """Test getting status of non-existent workflow"""
        command = {"action": "get_status", "workflow_id": "wf_nonexistent"}

        response = await orchestration_agent._get_workflow_status(command, {})

        assert "not found" in response.content


class TestWorkflowCancellation:
    """Test workflow cancellation functionality"""

    @pytest.mark.asyncio
    async def test_cancel_workflow_success(self, orchestration_agent, sample_workflow):
        """Test successful workflow cancellation"""
        workflow_id = "wf_123"
        orchestration_agent.active_workflows[workflow_id] = {
            "workflow": sample_workflow,
            "created_at": datetime.now().isoformat(),
            "status": "created",
        }

        orchestration_agent.orchestrator.cancel_workflow = AsyncMock(return_value=True)

        command = {"action": "cancel_workflow", "workflow_id": workflow_id}

        response = await orchestration_agent._cancel_workflow(command, {})

        assert "cancelled successfully" in response.content
        assert response.metadata["status"] == "cancelled"
        assert (
            orchestration_agent.active_workflows[workflow_id]["status"] == "cancelled"
        )

    @pytest.mark.asyncio
    async def test_cancel_workflow_failure(self, orchestration_agent, sample_workflow):
        """Test workflow cancellation failure"""
        workflow_id = "wf_123"
        orchestration_agent.active_workflows[workflow_id] = {
            "workflow": sample_workflow,
            "created_at": datetime.now().isoformat(),
            "status": "created",
        }

        orchestration_agent.orchestrator.cancel_workflow = AsyncMock(return_value=False)

        command = {"action": "cancel_workflow", "workflow_id": workflow_id}

        response = await orchestration_agent._cancel_workflow(command, {})

        assert "Failed to cancel" in response.content
        assert response.metadata["status"] == "cancel_failed"

    @pytest.mark.asyncio
    async def test_cancel_workflow_not_found(self, orchestration_agent):
        """Test cancelling non-existent workflow"""
        command = {"action": "cancel_workflow", "workflow_id": "wf_nonexistent"}

        response = await orchestration_agent._cancel_workflow(command, {})

        assert "not found" in response.content

    @pytest.mark.asyncio
    async def test_cancel_workflow_without_id(self, orchestration_agent):
        """Test cancelling workflow without providing ID"""
        command = {"action": "cancel_workflow"}

        response = await orchestration_agent._cancel_workflow(command, {})

        assert "provide a workflow ID" in response.content


class TestWorkflowTemplates:
    """Test workflow template functionality"""

    @pytest.mark.asyncio
    async def test_list_workflow_templates(self, orchestration_agent):
        """Test listing available workflow templates"""
        command = {"action": "list_templates"}

        response = await orchestration_agent._list_workflow_templates(command, {})

        assert "Available Workflow Templates" in response.content
        assert "sales_process" in response.content
        assert "customer_support" in response.content
        assert response.metadata["count"] == 3

    def test_sales_process_template_structure(self, orchestration_agent):
        """Test sales process template has correct structure"""
        template = orchestration_agent.workflow_templates["sales_process"]

        assert template["name"] == "Standard Sales Process"
        assert template["pattern"] == "sequential"
        assert len(template["agents"]) == 4
        assert template["timeout"] == 300

    def test_customer_support_template_structure(self, orchestration_agent):
        """Test customer support template has correct structure"""
        template = orchestration_agent.workflow_templates["customer_support"]

        assert template["name"] == "Customer Support Escalation"
        assert template["pattern"] == "conditional"
        assert any("condition" in agent for agent in template["agents"])

    def test_order_fulfillment_template_structure(self, orchestration_agent):
        """Test order fulfillment template has correct structure"""
        template = orchestration_agent.workflow_templates["order_fulfillment"]

        assert template["name"] == "Order Fulfillment Pipeline"
        assert template["pattern"] == "parallel"
        assert len(template["agents"]) == 3


class TestWorkflowMetrics:
    """Test workflow metrics functionality"""

    def test_get_workflow_metrics_empty(self, orchestration_agent):
        """Test getting metrics when no workflows exist"""
        metrics = orchestration_agent.get_workflow_metrics()

        assert metrics["total_workflows"] == 0

    def test_get_workflow_metrics_with_workflows(
        self, orchestration_agent, sample_workflow
    ):
        """Test getting metrics with active workflows"""
        now = datetime.now()

        orchestration_agent.active_workflows["wf_1"] = {
            "workflow": sample_workflow,
            "status": "completed",
            "created_at": now,
            "completed_at": now,
        }
        orchestration_agent.active_workflows["wf_2"] = {
            "workflow": sample_workflow,
            "status": "failed",
            "created_at": now,
        }
        orchestration_agent.active_workflows["wf_3"] = {
            "workflow": sample_workflow,
            "status": "created",
            "created_at": now,
        }

        metrics = orchestration_agent.get_workflow_metrics()

        assert metrics["total_workflows"] == 3
        assert metrics["status_distribution"]["completed"] == 1
        assert metrics["status_distribution"]["failed"] == 1
        assert metrics["success_rate"] == pytest.approx(1 / 3)


class TestOrchestrationAgentProcess:
    """Test main process method"""

    @pytest.mark.asyncio
    async def test_process_create_workflow(self, orchestration_agent, sample_workflow):
        """Test processing create workflow message"""
        orchestration_agent.llm_client.generate.return_value = """{
            "action": "create_workflow",
            "template": "sales_process"
        }"""

        orchestration_agent.orchestrator._create_workflow_execution = AsyncMock(
            return_value=sample_workflow
        )

        message = Message(
            content="Create a sales workflow",
            message_type="command",
            sender_role=AgentRole.ROUTING,
        )

        response = await orchestration_agent.process(message)

        assert isinstance(response, Message)
        assert "Created workflow" in response.content

    @pytest.mark.asyncio
    async def test_process_execute_workflow(self, orchestration_agent, sample_workflow):
        """Test processing execute workflow message"""
        workflow_id = "wf_123"
        orchestration_agent.active_workflows[workflow_id] = {
            "workflow": sample_workflow,
            "status": "created",
        }

        orchestration_agent.llm_client.generate.return_value = """{
            "action": "execute_workflow",
            "workflow_id": "wf_123"
        }"""

        orchestration_agent.orchestrator.execute_workflow = AsyncMock(
            return_value={"status": "completed"}
        )

        message = Message(
            content="Execute workflow wf_123",
            message_type="command",
            sender_role=AgentRole.ROUTING,
        )

        response = await orchestration_agent.process(message)

        assert "completed successfully" in response.content

    @pytest.mark.asyncio
    async def test_process_unknown_command(self, orchestration_agent):
        """Test processing unknown orchestration command"""
        orchestration_agent.llm_client.generate.side_effect = [
            """{"action": "unknown"}""",
            "I can help with workflow orchestration tasks.",
        ]

        message = Message(
            content="Do something unclear",
            message_type="command",
            sender_role=AgentRole.ROUTING,
        )

        response = await orchestration_agent.process(message)

        assert isinstance(response, Message)
        assert orchestration_agent.llm_client.generate.call_count == 2

    @pytest.mark.asyncio
    async def test_process_handles_exceptions(self, orchestration_agent):
        """Test that process method handles exceptions gracefully"""
        orchestration_agent.llm_client.generate.side_effect = Exception("LLM error")

        message = Message(
            content="Create workflow",
            message_type="command",
            sender_role=AgentRole.ROUTING,
        )

        response = await orchestration_agent.process(message)

        assert "Orchestration error" in response.content
        assert "error" in response.metadata
