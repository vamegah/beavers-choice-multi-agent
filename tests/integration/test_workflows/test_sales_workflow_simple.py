# tests/integration/test_workflows/test_sales_workflow_simple.py
"""
Simplified integration tests for sales workflow.
Tests actual workflow definition without complex agent coordination mocking.
"""
import pytest


@pytest.mark.asyncio
class TestSalesWorkflowSimple:
    """Simplified sales workflow integration tests"""

    async def test_workflow_definition_creation(self):
        """Test that sales workflow definition can be created"""
        from src.orchestration.workflows.sales_workflow import SalesWorkflow

        # Create workflow definition
        workflow_def = SalesWorkflow.create_workflow()

        # Verify workflow definition attributes
        assert workflow_def is not None
        assert hasattr(workflow_def, "tasks")
        assert len(workflow_def.tasks) > 0
        assert hasattr(workflow_def, "workflow_id")

    async def test_workflow_task_definitions(self):
        """Test that workflow contains expected task definitions"""
        from src.orchestration.workflows.sales_workflow import SalesWorkflow

        # Create workflow definition
        workflow_def = SalesWorkflow.create_workflow()

        # Verify tasks exist
        assert len(workflow_def.tasks) >= 5  # Should have multiple stages

        # Check task structure
        for task in workflow_def.tasks:
            assert hasattr(task, "task_id")
            assert hasattr(task, "name")
            assert hasattr(task, "description")

    async def test_workflow_task_types(self):
        """Test that workflow has appropriate task types"""
        from src.orchestration.workflows.sales_workflow import SalesWorkflow

        # Create workflow definition
        workflow_def = SalesWorkflow.create_workflow()

        # Check that tasks have task_type
        for task in workflow_def.tasks:
            assert hasattr(task, "task_type")

    async def test_workflow_task_parameters(self):
        """Test that workflow tasks have parameters"""
        from src.orchestration.workflows.sales_workflow import SalesWorkflow

        # Create workflow definition
        workflow_def = SalesWorkflow.create_workflow()

        # Check that tasks have parameters
        for task in workflow_def.tasks:
            assert hasattr(task, "parameters")
            assert isinstance(task.parameters, dict)

    async def test_workflow_sequential_dependencies(self):
        """Test that workflow has task dependencies"""
        from src.orchestration.workflows.sales_workflow import SalesWorkflow

        # Create workflow definition
        workflow_def = SalesWorkflow.create_workflow()

        # Verify some tasks have dependencies (sequential workflow)
        tasks_with_deps = [
            t for t in workflow_def.tasks
            if hasattr(t, "dependencies") and t.dependencies
        ]
        assert len(tasks_with_deps) > 0, "Workflow should have tasks with dependencies"

    async def test_workflow_agent_roles(self):
        """Test that workflow tasks are assigned to appropriate agent roles"""
        from src.orchestration.workflows.sales_workflow import SalesWorkflow

        # Create workflow definition
        workflow_def = SalesWorkflow.create_workflow()

        # Verify tasks have agent_role assignments
        tasks_with_roles = [
            t for t in workflow_def.tasks
            if hasattr(t, "agent_role") and t.agent_role
        ]
        assert len(tasks_with_roles) > 0, "Workflow should have tasks assigned to agent roles"

    async def test_workflow_conditional_tasks(self):
        """Test that workflow has conditional tasks"""
        from src.orchestration.workflows.sales_workflow import SalesWorkflow
        from src.orchestration.core.schemas import TaskType

        # Create workflow definition
        workflow_def = SalesWorkflow.create_workflow()

        # Check for conditional tasks (like negotiation)
        conditional_tasks = [
            t for t in workflow_def.tasks
            if hasattr(t, "task_type") and t.task_type == TaskType.CONDITIONAL_TASK
        ]
        # Negotiation should be conditional
        assert len(conditional_tasks) > 0, "Workflow should have conditional tasks"

    async def test_workflow_task_timeouts(self):
        """Test that workflow tasks have timeout settings"""
        from src.orchestration.workflows.sales_workflow import SalesWorkflow

        # Create workflow definition
        workflow_def = SalesWorkflow.create_workflow()

        # Verify tasks have timeout values
        for task in workflow_def.tasks:
            assert hasattr(task, "timeout")
            assert task.timeout > 0, f"Task {task.task_id} should have positive timeout"

    async def test_workflow_task_retry_settings(self):
        """Test that workflow tasks have retry settings"""
        from src.orchestration.workflows.sales_workflow import SalesWorkflow

        # Create workflow definition
        workflow_def = SalesWorkflow.create_workflow()

        # Verify tasks have retry_count
        for task in workflow_def.tasks:
            assert hasattr(task, "retry_count")
            assert task.retry_count >= 0, f"Task {task.task_id} should have non-negative retry count"

    async def test_workflow_name_and_description(self):
        """Test that workflow has proper name and description"""
        from src.orchestration.workflows.sales_workflow import SalesWorkflow

        # Create workflow definition
        workflow_def = SalesWorkflow.create_workflow()

        # Verify workflow metadata
        assert hasattr(workflow_def, "name")
        assert len(workflow_def.name) > 0
        assert hasattr(workflow_def, "description")
        assert len(workflow_def.description) > 0
