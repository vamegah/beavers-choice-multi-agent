import asyncio
from datetime import datetime
from unittest.mock import AsyncMock, MagicMock, patch
import pytest
from src.core.constants import Priority, TaskStatus, WorkflowStatus
from src.core.exceptions import WorkflowError, WorkflowNotFoundError
from src.utils.llm.prompt_templates import AgentRole

# src/core/domain/test_workflow.py
"""
Tests for workflow domain models
"""


from src.core.domain.workflow import (
    Workflow,
    WorkflowExecutor,
    WorkflowStep,
    WorkflowStepType,
)


class TestWorkflowStep:
    """Test WorkflowStep class"""

    def test_workflow_step_creation(self):
        """Test creating a workflow step"""
        step = WorkflowStep(
            name="Test Step",
            step_type=WorkflowStepType.AGENT_TASK,
            description="Test description",
            agent_role=AgentRole.SALES,
            task_data={"key": "value"},
        )

        assert step.name == "Test Step"
        assert step.step_type == WorkflowStepType.AGENT_TASK
        assert step.agent_role == AgentRole.SALES
        assert step.status == TaskStatus.PENDING
        assert step.retry_count == 0

    def test_workflow_step_is_ready(self):
        """Test step readiness check"""
        step = WorkflowStep(name="Test Step", dependencies=["dep1", "dep2"])

        # Not ready - no dependencies completed
        assert not step.is_ready(set())

        # Not ready - only one dependency completed
        assert not step.is_ready({"dep1"})

        # Ready - all dependencies completed
        assert step.is_ready({"dep1", "dep2"})

    def test_workflow_step_is_completed(self):
        """Test step completion check"""
        step = WorkflowStep(name="Test Step")

        assert not step.is_completed()

        step.mark_completed({"result": "success"})
        assert step.is_completed()
        assert step.status == TaskStatus.COMPLETED
        assert step.result == {"result": "success"}

    def test_workflow_step_is_failed(self):
        """Test step failure check"""
        step = WorkflowStep(name="Test Step")

        assert not step.is_failed()

        step.mark_failed("Test error")
        assert step.is_failed()
        assert step.status == TaskStatus.FAILED
        assert step.error == "Test error"

    def test_workflow_step_can_retry(self):
        """Test step retry capability"""
        step = WorkflowStep(name="Test Step", max_retries=3)

        assert step.can_retry()

        step.retry_count = 2
        assert step.can_retry()

        step.retry_count = 3
        assert not step.can_retry()

    def test_workflow_step_mark_started(self):
        """Test marking step as started"""
        step = WorkflowStep(name="Test Step")

        step.mark_started()
        assert step.status == TaskStatus.IN_PROGRESS
        assert step.started_at is not None

    def test_workflow_step_to_dict(self):
        """Test converting step to dictionary"""
        step = WorkflowStep(
            name="Test Step",
            step_type=WorkflowStepType.AGENT_TASK,
            agent_role=AgentRole.SALES,
            task_data={"key": "value"},
            dependencies=["dep1"],
        )

        step_dict = step.to_dict()

        assert step_dict["name"] == "Test Step"
        assert step_dict["step_type"] == WorkflowStepType.AGENT_TASK.value
        assert step_dict["agent_role"] == AgentRole.SALES.value
        assert step_dict["task_data"] == {"key": "value"}
        assert step_dict["dependencies"] == ["dep1"]


class TestWorkflow:
    """Test Workflow class"""

    def test_workflow_creation(self):
        """Test creating a workflow"""
        workflow = Workflow(
            workflow_id="wf_123",
            name="Test Workflow",
            description="Test description",
            input_data={"input": "value"},
        )

        assert workflow.workflow_id == "wf_123"
        assert workflow.name == "Test Workflow"
        assert workflow.status == WorkflowStatus.CREATED
        assert workflow.input_data == {"input": "value"}

    def test_workflow_add_step(self):
        """Test adding steps to workflow"""
        workflow = Workflow(workflow_id="wf_123", name="Test Workflow")

        step1 = WorkflowStep(name="Step 1")
        step2 = WorkflowStep(name="Step 2")

        workflow.add_step(step1)
        workflow.add_step(step2)

        assert len(workflow.steps) == 2
        assert workflow.get_step(step1.step_id) == step1
        assert workflow.get_step(step2.step_id) == step2

    def test_workflow_remove_step(self):
        """Test removing steps from workflow"""
        workflow = Workflow(workflow_id="wf_123", name="Test Workflow")

        step1 = WorkflowStep(name="Step 1")
        step2 = WorkflowStep(name="Step 2", dependencies=[step1.step_id])

        workflow.add_step(step1)
        workflow.add_step(step2)

        # Remove step1
        assert workflow.remove_step(step1.step_id)
        assert len(workflow.steps) == 1
        assert step1.step_id not in step2.dependencies

    def test_workflow_get_next_ready_steps(self):
        """Test getting ready steps"""
        workflow = Workflow(workflow_id="wf_123", name="Test Workflow")

        step1 = WorkflowStep(name="Step 1")
        step2 = WorkflowStep(name="Step 2", dependencies=[step1.step_id])
        step3 = WorkflowStep(name="Step 3")

        workflow.add_step(step1)
        workflow.add_step(step2)
        workflow.add_step(step3)

        # Initially, step1 and step3 should be ready (no dependencies)
        ready_steps = workflow.get_next_ready_steps()
        assert len(ready_steps) == 2
        assert step1 in ready_steps
        assert step3 in ready_steps

        # Mark step1 as completed
        step1.mark_completed()

        # Now step2 should also be ready
        ready_steps = workflow.get_next_ready_steps()
        assert step2 in ready_steps

    def test_workflow_get_progress(self):
        """Test workflow progress calculation"""
        workflow = Workflow(workflow_id="wf_123", name="Test Workflow")

        step1 = WorkflowStep(name="Step 1")
        step2 = WorkflowStep(name="Step 2")
        step3 = WorkflowStep(name="Step 3")

        workflow.add_step(step1)
        workflow.add_step(step2)
        workflow.add_step(step3)

        # No steps completed
        assert workflow.get_progress() == 0.0

        # One step completed
        step1.mark_completed()
        assert workflow.get_progress() == pytest.approx(0.333, rel=0.01)

        # Two steps completed
        step2.mark_completed()
        assert workflow.get_progress() == pytest.approx(0.666, rel=0.01)

        # All steps completed
        step3.mark_completed()
        assert workflow.get_progress() == 1.0

    def test_workflow_mark_started(self):
        """Test marking workflow as started"""
        workflow = Workflow(workflow_id="wf_123", name="Test Workflow")

        workflow.mark_started()
        assert workflow.status == WorkflowStatus.RUNNING
        assert workflow.started_at is not None

    def test_workflow_mark_completed(self):
        """Test marking workflow as completed"""
        workflow = Workflow(workflow_id="wf_123", name="Test Workflow")

        output_data = {"result": "success"}
        workflow.mark_completed(output_data)

        assert workflow.is_completed()
        assert workflow.status == WorkflowStatus.COMPLETED
        assert workflow.output_data == output_data
        assert workflow.completed_at is not None

    def test_workflow_mark_failed(self):
        """Test marking workflow as failed"""
        workflow = Workflow(workflow_id="wf_123", name="Test Workflow")

        workflow.mark_failed("Test error")

        assert workflow.is_failed()
        assert workflow.status == WorkflowStatus.FAILED
        assert workflow.error == "Test error"
        assert workflow.completed_at is not None

    def test_workflow_to_dict(self):
        """Test converting workflow to dictionary"""
        workflow = Workflow(
            workflow_id="wf_123",
            name="Test Workflow",
            description="Test description",
            input_data={"input": "value"},
        )

        step = WorkflowStep(name="Test Step")
        workflow.add_step(step)

        workflow_dict = workflow.to_dict()

        assert workflow_dict["workflow_id"] == "wf_123"
        assert workflow_dict["name"] == "Test Workflow"
        assert workflow_dict["description"] == "Test description"
        assert workflow_dict["input_data"] == {"input": "value"}
        assert workflow_dict["status"] == WorkflowStatus.CREATED.value
        assert len(workflow_dict["steps"]) == 1

    def test_workflow_validate_missing_dependency(self):
        """Test workflow validation with missing dependency"""
        workflow = Workflow(workflow_id="wf_123", name="Test Workflow")

        step = WorkflowStep(name="Step 1", dependencies=["nonexistent"])
        workflow.add_step(step)

        errors = workflow.validate()
        assert len(errors) > 0
        assert "non-existent" in errors[0].lower()

    def test_workflow_validate_cycle(self):
        """Test workflow validation with cycle detection"""
        workflow = Workflow(workflow_id="wf_123", name="Test Workflow")

        step1 = WorkflowStep(name="Step 1")
        step2 = WorkflowStep(name="Step 2", dependencies=[step1.step_id])
        step3 = WorkflowStep(name="Step 3", dependencies=[step2.step_id])

        workflow.add_step(step1)
        workflow.add_step(step2)
        workflow.add_step(step3)

        # Create a cycle: step1 depends on step3
        step1.dependencies.append(step3.step_id)

        errors = workflow.validate()
        assert len(errors) > 0
        assert "cycle" in errors[0].lower()

    def test_workflow_validate_valid(self):
        """Test workflow validation with valid workflow"""
        workflow = Workflow(workflow_id="wf_123", name="Test Workflow")

        step1 = WorkflowStep(name="Step 1")
        step2 = WorkflowStep(name="Step 2", dependencies=[step1.step_id])
        step3 = WorkflowStep(name="Step 3", dependencies=[step2.step_id])

        workflow.add_step(step1)
        workflow.add_step(step2)
        workflow.add_step(step3)

        errors = workflow.validate()
        assert len(errors) == 0


class TestWorkflowStepTypes:
    """Test different workflow step types"""

    def test_agent_task_step(self):
        """Test agent task step"""
        step = WorkflowStep(
            name="Agent Task",
            step_type=WorkflowStepType.AGENT_TASK,
            agent_role=AgentRole.SALES,
        )

        assert step.step_type == WorkflowStepType.AGENT_TASK
        assert step.agent_role == AgentRole.SALES

    def test_conditional_step(self):
        """Test conditional step"""
        step = WorkflowStep(
            name="Conditional",
            step_type=WorkflowStepType.CONDITIONAL,
        )

        assert step.step_type == WorkflowStepType.CONDITIONAL

    def test_parallel_step(self):
        """Test parallel step"""
        step = WorkflowStep(
            name="Parallel",
            step_type=WorkflowStepType.PARALLEL,
        )

        assert step.step_type == WorkflowStepType.PARALLEL

    def test_sequential_step(self):
        """Test sequential step"""
        step = WorkflowStep(
            name="Sequential",
            step_type=WorkflowStepType.SEQUENTIAL,
        )

        assert step.step_type == WorkflowStepType.SEQUENTIAL


class TestWorkflowExecutor:
    """Test WorkflowExecutor abstract class"""

    def test_executor_is_abstract(self):
        """Test that WorkflowExecutor cannot be instantiated"""
        with pytest.raises(TypeError):
            WorkflowExecutor()

    @pytest.mark.asyncio
    async def test_executor_implementation(self):
        """Test implementing WorkflowExecutor"""

        class TestExecutor(WorkflowExecutor):
            async def execute(self, workflow: Workflow) -> dict:
                return {"status": "completed"}

            async def cancel(self, workflow_id: str) -> bool:
                return True

            async def get_status(self, workflow_id: str) -> Workflow:
                return None

        executor = TestExecutor()
        workflow = Workflow(workflow_id="wf_123", name="Test")

        result = await executor.execute(workflow)
        assert result["status"] == "completed"

        cancelled = await executor.cancel("wf_123")
        assert cancelled is True


class TestWorkflowIntegration:
    """Integration tests for workflow components"""

    def test_complete_workflow_lifecycle(self):
        """Test complete workflow lifecycle"""
        workflow = Workflow(
            workflow_id="wf_123",
            name="Sales Pipeline",
            description="Complete sales workflow",
            input_data={"customer_id": "cust_456"},
        )

        # Add steps
        step1 = WorkflowStep(
            name="Qualification",
            agent_role=AgentRole.SALES,
            task_data={"action": "qualify_lead"},
        )
        step2 = WorkflowStep(
            name="Quote Generation",
            agent_role=AgentRole.SALES,
            dependencies=[step1.step_id],
            task_data={"action": "generate_quote"},
        )
        step3 = WorkflowStep(
            name="Order Processing",
            agent_role=AgentRole.SALES,
            dependencies=[step2.step_id],
            task_data={"action": "process_order"},
        )

        workflow.add_step(step1)
        workflow.add_step(step2)
        workflow.add_step(step3)

        # Validate workflow
        errors = workflow.validate()
        assert len(errors) == 0

        # Start workflow
        workflow.mark_started()
        assert workflow.status == WorkflowStatus.RUNNING

        # Execute steps
        ready_steps = workflow.get_next_ready_steps()
        assert len(ready_steps) == 1
        assert ready_steps[0] == step1

        step1.mark_started()
        step1.mark_completed({"qualified": True})

        ready_steps = workflow.get_next_ready_steps()
        assert step2 in ready_steps

        step2.mark_started()
        step2.mark_completed({"quote_id": "QT-001"})

        ready_steps = workflow.get_next_ready_steps()
        assert step3 in ready_steps

        step3.mark_started()
        step3.mark_completed({"order_id": "ORD-001"})

        # Complete workflow
        assert workflow.get_progress() == 1.0
        workflow.mark_completed({"order_id": "ORD-001"})
        assert workflow.is_completed()
