# src/orchestration/workflows/support_workflow.py
from typing import Any, Dict, List
from uuid import uuid4

from src.utils.llm.prompt_templates import AgentRole

from ..core.schemas import TaskDefinition, TaskType, WorkflowDefinition


class SupportWorkflow:
    """
    Customer support workflow for handling inquiries and issues.
    """

    @staticmethod
    def create_tier1_support_workflow() -> WorkflowDefinition:
        """Create Tier 1 support workflow"""
        tasks = [
            TaskDefinition(
                task_id="categorize_issue",
                name="Categorize Issue",
                description="Categorize the support issue",
                task_type=TaskType.AGENT_TASK,
                agent_role=AgentRole.CUSTOMER,
                parameters={
                    "instruction": "Categorize the customer issue based on "
                    "description and keywords.",
                    "categories": [
                        "technical",
                        "billing",
                        "product",
                        "delivery",
                        "other",
                    ],
                },
                timeout=120,
            ),
            TaskDefinition(
                task_id="retrieve_customer_history",
                name="Retrieve Customer History",
                description="Retrieve customer's previous interactions",
                task_type=TaskType.AGENT_TASK,
                agent_role=AgentRole.RAG,
                parameters={
                    "instruction": "Retrieve customer's previous support "
                    "tickets and interactions.",
                    "lookback_period": "90_days",
                },
                dependencies=["categorize_issue"],
                timeout=90,
            ),
            TaskDefinition(
                task_id="provide_initial_solution",
                name="Provide Initial Solution",
                description="Provide initial solution based on issue category",
                task_type=TaskType.AGENT_TASK,
                agent_role=AgentRole.CUSTOMER,
                parameters={
                    "instruction": "Provide initial solution or troubleshooting "
                    "steps based on issue category.",
                    "knowledge_base": "support_solutions",
                },
                dependencies=["retrieve_customer_history"],
                timeout=180,
            ),
            TaskDefinition(
                task_id="check_solution_effectiveness",
                name="Check Solution Effectiveness",
                description="Check if initial solution resolved the issue",
                task_type=TaskType.CONDITIONAL_TASK,
                parameters={
                    "instruction": "Determine if the initial solution was "
                    "effective based on customer feedback."
                },
                dependencies=["provide_initial_solution"],
                timeout=60,
            ),
            TaskDefinition(
                task_id="escalate_to_tier2",
                name="Escalate to Tier 2",
                description="Escalate issue to Tier 2 support",
                task_type=TaskType.AGENT_TASK,
                agent_role=AgentRole.ESCALATION,
                parameters={
                    "instruction": "Escalate the issue to Tier 2 support with "
                    "all relevant information.",
                    "priority": "medium",
                    "require_acknowledgement": True,
                },
                dependencies=["check_solution_effectiveness"],
                conditions=[
                    {
                        "field": "solution_effective",
                        "operator": "equals",
                        "value": False,
                        "comparison_type": "context",
                    }
                ],
                timeout=120,
            ),
            TaskDefinition(
                task_id="close_ticket",
                name="Close Ticket",
                description="Close the support ticket",
                task_type=TaskType.AGENT_TASK,
                agent_role=AgentRole.CUSTOMER,
                parameters={
                    "instruction": "Close the support ticket and gather "
                    "customer feedback.",
                    "feedback_required": True,
                    "auto_followup": False,
                },
                dependencies=["check_solution_effectiveness"],
                conditions=[
                    {
                        "field": "solution_effective",
                        "operator": "equals",
                        "value": True,
                        "comparison_type": "context",
                    }
                ],
                timeout=90,
            ),
        ]

        return WorkflowDefinition(
            workflow_id=str(uuid4()),
            name="Tier 1 Customer Support",
            version="1.0.0",
            description="Tier 1 customer support workflow for Beaver's Choice Paper Company",
            tasks=tasks,
            entry_points=["categorize_issue"],
            max_execution_time=900,  # 15 minutes
            tags=["support", "tier1", "customer_service"],
            metadata={
                "business_unit": "support",
                "priority": "medium",
                "sla_minutes": 15,
                "auto_escalation": True,
            },
        )

    @staticmethod
    def create_technical_support_workflow() -> WorkflowDefinition:
        """Create technical support workflow"""
        tasks = [
            TaskDefinition(
                task_id="technical_diagnosis",
                name="Technical Diagnosis",
                description="Perform technical diagnosis of the issue",
                task_type=TaskType.AGENT_TASK,
                agent_role=AgentRole.TECHNICAL_SUPPORT,
                parameters={
                    "instruction": "Perform technical diagnosis of the reported issue.",
                    "diagnostic_tools": ["logs", "metrics", "system_checks"],
                },
                timeout=300,
            ),
            TaskDefinition(
                task_id="check_known_issues",
                name="Check Known Issues",
                description="Check database of known issues and solutions",
                task_type=TaskType.AGENT_TASK,
                agent_role=AgentRole.RAG,
                parameters={
                    "instruction": "Check database of known technical issues "
                    "and their solutions.",
                    "knowledge_base": "technical_knowledge_base",
                },
                dependencies=["technical_diagnosis"],
                timeout=120,
            ),
            TaskDefinition(
                task_id="develop_solution",
                name="Develop Solution",
                description="Develop technical solution",
                task_type=TaskType.AGENT_TASK,
                agent_role=AgentRole.TECHNICAL_SUPPORT,
                parameters={
                    "instruction": "Develop technical solution based on "
                    "diagnosis and known issues.",
                    "solution_type": "permanent_fix",
                },
                dependencies=["check_known_issues"],
                timeout=240,
            ),
            TaskDefinition(
                task_id="test_solution",
                name="Test Solution",
                description="Test the developed solution",
                task_type=TaskType.CONDITIONAL_TASK,
                parameters={
                    "instruction": "Test if the developed solution resolves "
                    "the technical issue."
                },
                dependencies=["develop_solution"],
                timeout=180,
            ),
            TaskDefinition(
                task_id="implement_solution",
                name="Implement Solution",
                description="Implement the tested solution",
                task_type=TaskType.AGENT_TASK,
                agent_role=AgentRole.TECHNICAL_SUPPORT,
                parameters={
                    "instruction": "Implement the tested solution for the customer.",
                    "implementation_method": "remote",
                    "backup_required": True,
                },
                dependencies=["test_solution"],
                conditions=[
                    {
                        "field": "solution_test_passed",
                        "operator": "equals",
                        "value": True,
                        "comparison_type": "context",
                    }
                ],
                timeout=300,
            ),
            TaskDefinition(
                task_id="document_solution",
                name="Document Solution",
                description="Document the solution for knowledge base",
                task_type=TaskType.AGENT_TASK,
                agent_role=AgentRole.RAG,
                parameters={
                    "instruction": "Document the solution for future reference "
                    "in knowledge base.",
                    "documentation_standard": "technical",
                },
                dependencies=["implement_solution"],
                timeout=120,
            ),
        ]

        return WorkflowDefinition(
            workflow_id=str(uuid4()),
            name="Technical Support Workflow",
            version="1.0.0",
            description="Technical support workflow for complex technical issues",
            tasks=tasks,
            entry_points=["technical_diagnosis"],
            max_execution_time=1800,  # 30 minutes
            tags=["support", "technical", "diagnosis"],
            metadata={
                "business_unit": "support",
                "priority": "high",
                "sla_hours": 4,
                "requires_technical_expertise": True,
            },
        )

    @staticmethod
    def create_billing_support_workflow() -> WorkflowDefinition:
        """Create billing support workflow"""
        tasks = [
            TaskDefinition(
                task_id="verify_billing_issue",
                name="Verify Billing Issue",
                description="Verify the reported billing issue",
                task_type=TaskType.AGENT_TASK,
                agent_role=AgentRole.BILLING,
                parameters={
                    "instruction": "Verify the reported billing issue with "
                    "system records.",
                    "check_types": ["invoice", "payment", "refund", "dispute"],
                },
                timeout=180,
            ),
            TaskDefinition(
                task_id="check_billing_history",
                name="Check Billing History",
                description="Check customer's billing history",
                task_type=TaskType.AGENT_TASK,
                agent_role=AgentRole.RAG,
                parameters={
                    "instruction": "Check customer's complete billing history "
                    "and patterns.",
                    "lookback_period": "12_months",
                },
                dependencies=["verify_billing_issue"],
                timeout=120,
            ),
            TaskDefinition(
                task_id="resolve_billing_discrepancy",
                name="Resolve Billing Discrepancy",
                description="Resolve identified billing discrepancy",
                task_type=TaskType.AGENT_TASK,
                agent_role=AgentRole.BILLING,
                parameters={
                    "instruction": "Resolve the identified billing discrepancy.",
                    "resolution_types": ["refund", "credit", "correction", "waiver"],
                },
                dependencies=["check_billing_history"],
                timeout=240,
            ),
            TaskDefinition(
                task_id="generate_correction_document",
                name="Generate Correction Document",
                description="Generate correction document for customer",
                task_type=TaskType.AGENT_TASK,
                agent_role=AgentRole.BILLING,
                parameters={
                    "instruction": "Generate correction document (credit note, "
                    "corrected invoice, etc.) for customer.",
                    "document_type": "correction",
                    "require_approval": True,
                },
                dependencies=["resolve_billing_discrepancy"],
                timeout=180,
            ),
            TaskDefinition(
                task_id="notify_customer",
                name="Notify Customer",
                description="Notify customer of resolution",
                task_type=TaskType.AGENT_TASK,
                agent_role=AgentRole.CUSTOMER,
                parameters={
                    "instruction": "Notify customer of billing issue resolution "
                    "and provide documents.",
                    "notification_methods": ["email", "sms"],
                    "require_confirmation": True,
                },
                dependencies=["generate_correction_document"],
                timeout=120,
            ),
        ]

        return WorkflowDefinition(
            workflow_id=str(uuid4()),
            name="Billing Support Workflow",
            version="1.0.0",
            description="Billing support workflow for handling billing issues",
            tasks=tasks,
            entry_points=["verify_billing_issue"],
            max_execution_time=1200,  # 20 minutes
            tags=["support", "billing", "financial"],
            metadata={
                "business_unit": "finance",
                "priority": "medium",
                "sla_hours": 24,
                "requires_finance_approval": True,
            },
        )
