# src/orchestration/workflows/sales_workflow.py
from datetime import datetime
from typing import Any, Dict, List
from uuid import uuid4

from src.utils.llm.prompt_templates import AgentRole

from ..core.schemas import TaskDefinition, TaskType, WorkflowDefinition


class SalesWorkflow:
    """
    Complete sales workflow from lead to order.
    Includes pricing, negotiation, and order processing.
    """

    @staticmethod
    def create_workflow() -> WorkflowDefinition:
        """Create sales workflow definition"""
        tasks = [
            # 1. Lead Qualification
            TaskDefinition(
                task_id="qualify_lead",
                name="Qualify Lead",
                description="Assess lead quality and potential",
                task_type=TaskType.AGENT_TASK,
                agent_role=AgentRole.SALES,
                parameters={
                    "instruction": "Qualify the lead based on provided information. "
                    "Assess budget, timeline, and decision-making process.",
                    "evaluation_criteria": ["budget", "timeline", "authority", "need"],
                },
                timeout=300,
                retry_count=2,
            ),
            # 2. Product Recommendation
            TaskDefinition(
                task_id="recommend_product",
                name="Recommend Products",
                description="Recommend appropriate products based on lead requirements",
                task_type=TaskType.AGENT_TASK,
                agent_role=AgentRole.RAG,
                parameters={
                    "instruction": "Analyze customer requirements and recommend "
                    "appropriate paper products. Consider quality, "
                    "quantity, and specifications.",
                    "knowledge_sources": ["product_catalog", "customer_history"],
                    "max_recommendations": 3,
                },
                dependencies=["qualify_lead"],
                timeout=240,
                retry_count=2,
            ),
            # 3. Pricing Check
            TaskDefinition(
                task_id="check_pricing",
                name="Check Pricing",
                description="Check current pricing and available discounts",
                task_type=TaskType.AGENT_TASK,
                agent_role=AgentRole.PRICING,
                parameters={
                    "instruction": "Calculate pricing for recommended products. "
                    "Check for applicable discounts, bulk pricing, "
                    "and special offers.",
                    "pricing_tiers": ["retail", "wholesale", "contract"],
                    "include_tax": True,
                    "currency": "USD",
                },
                dependencies=["recommend_product"],
                timeout=180,
                retry_count=2,
            ),
            # 4. Inventory Check
            TaskDefinition(
                task_id="check_inventory",
                name="Check Inventory",
                description="Check product availability and delivery timelines",
                task_type=TaskType.AGENT_TASK,
                agent_role=AgentRole.INVENTORY,
                parameters={
                    "instruction": "Check inventory levels for recommended products. "
                    "Verify availability and estimated delivery dates.",
                    "check_alternatives": True,
                    "max_delivery_days": 30,
                },
                dependencies=["check_pricing"],
                timeout=120,
                retry_count=3,
            ),
            # 5. Generate Quote
            TaskDefinition(
                task_id="generate_quote",
                name="Generate Quote",
                description="Generate formal quote for customer",
                task_type=TaskType.AGENT_TASK,
                agent_role=AgentRole.SALES,
                parameters={
                    "instruction": "Generate a formal quote including all products, "
                    "pricing, delivery terms, and validity period.",
                    "template": "standard_quote",
                    "validity_days": 30,
                    "include_terms": True,
                },
                dependencies=["check_inventory"],
                timeout=300,
                retry_count=2,
            ),
            # 6. Negotiation (Conditional)
            TaskDefinition(
                task_id="negotiate_terms",
                name="Negotiate Terms",
                description="Handle price or terms negotiation with customer",
                task_type=TaskType.CONDITIONAL_TASK,
                parameters={
                    "instruction": "Evaluate if negotiation is needed based on "
                    "customer feedback on the quote.",
                    "negotiation_limits": {
                        "max_discount": 0.15,  # 15%
                        "min_order_quantity": 100,
                    },
                },
                dependencies=["generate_quote"],
                conditions=[
                    {
                        "field": "customer_response",
                        "operator": "equals",
                        "value": "negotiate",
                        "comparison_type": "context",
                    }
                ],
                timeout=600,
                retry_count=1,
            ),
            # 7. Create Order
            TaskDefinition(
                task_id="create_order",
                name="Create Order",
                description="Create formal order from accepted quote",
                task_type=TaskType.AGENT_TASK,
                agent_role=AgentRole.SALES,
                parameters={
                    "instruction": "Convert the accepted quote into a formal order. "
                    "Include all details and confirm with customer.",
                    "order_type": "standard",
                    "require_confirmation": True,
                },
                dependencies=["generate_quote", "negotiate_terms"],
                conditions=[
                    {
                        "field": "quote_accepted",
                        "operator": "equals",
                        "value": True,
                        "comparison_type": "context",
                    }
                ],
                timeout=240,
                retry_count=2,
            ),
            # 8. Process Payment
            TaskDefinition(
                task_id="process_payment",
                name="Process Payment",
                description="Process payment for the order",
                task_type=TaskType.AGENT_TASK,
                agent_role=AgentRole.BILLING,
                parameters={
                    "instruction": "Process payment for the order. Accept multiple "
                    "payment methods and generate receipt.",
                    "payment_methods": ["credit_card", "bank_transfer", "invoice"],
                    "auto_generate_receipt": True,
                },
                dependencies=["create_order"],
                timeout=300,
                retry_count=3,
            ),
            # 9. Schedule Delivery
            TaskDefinition(
                task_id="schedule_delivery",
                name="Schedule Delivery",
                description="Schedule product delivery with logistics",
                task_type=TaskType.AGENT_TASK,
                agent_role=AgentRole.LOGISTICS,
                parameters={
                    "instruction": "Schedule delivery with logistics team. "
                    "Provide delivery address and contact details.",
                    "delivery_type": "standard",
                    "require_confirmation": True,
                    "tracking_required": True,
                },
                dependencies=["process_payment"],
                timeout=180,
                retry_count=2,
            ),
            # 10. Customer Follow-up
            TaskDefinition(
                task_id="customer_followup",
                name="Customer Follow-up",
                description="Follow up with customer after order completion",
                task_type=TaskType.AGENT_TASK,
                agent_role=AgentRole.CUSTOMER,
                parameters={
                    "instruction": "Follow up with customer to ensure satisfaction "
                    "and gather feedback.",
                    "followup_timing": "3_days_after_delivery",
                    "feedback_required": True,
                },
                dependencies=["schedule_delivery"],
                timeout=120,
                retry_count=1,
            ),
        ]

        return WorkflowDefinition(
            workflow_id=str(uuid4()),
            name="Complete Sales Pipeline",
            version="2.0.0",
            description="End-to-end sales workflow from lead qualification to "
            "customer follow-up for Beaver's Choice Paper Company",
            tasks=tasks,
            entry_points=["qualify_lead"],
            max_execution_time=7200,  # 2 hours
            tags=["sales", "pipeline", "automated"],
            metadata={
                "business_unit": "sales",
                "priority": "high",
                "sla_hours": 48,
                "requires_approval": False,
                "notifications": {
                    "on_start": ["sales_manager"],
                    "on_completion": ["sales_team", "customer"],
                    "on_failure": ["tech_support", "sales_manager"],
                },
            },
        )

    @staticmethod
    def create_quick_quote_workflow() -> WorkflowDefinition:
        """Create quick quote workflow for simple requests"""
        tasks = [
            TaskDefinition(
                task_id="quick_product_lookup",
                name="Quick Product Lookup",
                description="Quickly lookup product details",
                task_type=TaskType.AGENT_TASK,
                agent_role=AgentRole.RAG,
                parameters={
                    "instruction": "Quickly find product details based on "
                    "customer description or product code.",
                    "response_time": "fast",
                    "detailed_info": False,
                },
                timeout=60,
            ),
            TaskDefinition(
                task_id="quick_pricing",
                name="Quick Pricing",
                description="Get quick pricing estimate",
                task_type=TaskType.AGENT_TASK,
                agent_role=AgentRole.PRICING,
                parameters={
                    "instruction": "Provide quick pricing estimate for the product.",
                    "estimate_only": True,
                    "include_vat": False,
                },
                dependencies=["quick_product_lookup"],
                timeout=60,
            ),
            TaskDefinition(
                task_id="generate_quick_quote",
                name="Generate Quick Quote",
                description="Generate quick quote for customer",
                task_type=TaskType.AGENT_TASK,
                agent_role=AgentRole.SALES,
                parameters={
                    "instruction": "Generate a quick quote with basic details.",
                    "template": "quick_quote",
                    "validity_days": 7,
                },
                dependencies=["quick_pricing"],
                timeout=120,
            ),
        ]

        return WorkflowDefinition(
            workflow_id=str(uuid4()),
            name="Quick Quote Generator",
            version="1.0.0",
            description="Quick quote generation for simple product inquiries",
            tasks=tasks,
            entry_points=["quick_product_lookup"],
            max_execution_time=300,  # 5 minutes
            tags=["sales", "quick", "quote"],
            metadata={
                "business_unit": "sales",
                "priority": "medium",
                "sla_minutes": 10,
                "automated": True,
            },
        )

    @staticmethod
    def create_negotiation_workflow() -> WorkflowDefinition:
        """Create specialized negotiation workflow"""
        tasks = [
            TaskDefinition(
                task_id="analyze_negotiation_request",
                name="Analyze Negotiation Request",
                description="Analyze customer negotiation request",
                task_type=TaskType.AGENT_TASK,
                agent_role=AgentRole.SALES,
                parameters={
                    "instruction": "Analyze the customer's negotiation request "
                    "and identify key points.",
                    "analysis_depth": "detailed",
                },
                timeout=180,
            ),
            TaskDefinition(
                task_id="check_negotiation_limits",
                name="Check Negotiation Limits",
                description="Check company negotiation limits and policies",
                task_type=TaskType.AGENT_TASK,
                agent_role=AgentRole.RAG,
                parameters={
                    "instruction": "Check company policies and limits for negotiation.",
                    "knowledge_sources": ["policies", "previous_negotiations"],
                },
                dependencies=["analyze_negotiation_request"],
                timeout=120,
            ),
            TaskDefinition(
                task_id="prepare_counter_offer",
                name="Prepare Counter Offer",
                description="Prepare counter offer for negotiation",
                task_type=TaskType.AGENT_TASK,
                agent_role=AgentRole.SALES,
                parameters={
                    "instruction": "Prepare a counter offer based on analysis "
                    "and company limits.",
                    "strategy": "win_win",
                },
                dependencies=["check_negotiation_limits"],
                timeout=240,
            ),
            TaskDefinition(
                task_id="finalize_agreement",
                name="Finalize Agreement",
                description="Finalize negotiation agreement",
                task_type=TaskType.AGENT_TASK,
                agent_role=AgentRole.SALES,
                parameters={
                    "instruction": "Finalize the negotiation and prepare "
                    "agreement documentation.",
                    "require_approval": True,
                },
                dependencies=["prepare_counter_offer"],
                timeout=300,
            ),
        ]

        return WorkflowDefinition(
            workflow_id=str(uuid4()),
            name="Specialized Negotiation Workflow",
            version="1.1.0",
            description="Specialized workflow for handling complex negotiations",
            tasks=tasks,
            entry_points=["analyze_negotiation_request"],
            max_execution_time=1800,  # 30 minutes
            tags=["sales", "negotiation", "specialized"],
            metadata={
                "business_unit": "sales",
                "priority": "high",
                "requires_manager_approval": True,
                "max_iterations": 3,
            },
        )
