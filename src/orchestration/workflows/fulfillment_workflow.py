# src/orchestration/workflows/fulfillment_workflow.py
from typing import Any, Dict, List
from uuid import uuid4

from src.utils.llm.prompt_templates import AgentRole

from ..core.schemas import TaskDefinition, TaskType, WorkflowDefinition


class FulfillmentWorkflow:
    """
    Order fulfillment workflow from order confirmation to delivery.
    """

    @staticmethod
    def create_standard_fulfillment_workflow() -> WorkflowDefinition:
        """Create standard order fulfillment workflow"""
        tasks = [
            TaskDefinition(
                task_id="validate_order",
                name="Validate Order",
                description="Validate order details and requirements",
                task_type=TaskType.AGENT_TASK,
                agent_role=AgentRole.INVENTORY,
                parameters={
                    "instruction": "Validate order details including products, "
                    "quantities, and special requirements.",
                    "validation_checks": [
                        "product_availability",
                        "quantity",
                        "special_instructions",
                    ],
                },
                timeout=120,
            ),
            TaskDefinition(
                task_id="allocate_inventory",
                name="Allocate Inventory",
                description="Allocate inventory for the order",
                task_type=TaskType.AGENT_TASK,
                agent_role=AgentRole.INVENTORY,
                parameters={
                    "instruction": "Allocate inventory from warehouse for "
                    "the order. Check multiple locations if needed.",
                    "allocation_strategy": "nearest_first",
                    "reserve_inventory": True,
                },
                dependencies=["validate_order"],
                timeout=180,
            ),
            TaskDefinition(
                task_id="prepare_picking_list",
                name="Prepare Picking List",
                description="Prepare picking list for warehouse",
                task_type=TaskType.AGENT_TASK,
                agent_role=AgentRole.LOGISTICS,
                parameters={
                    "instruction": "Prepare picking list with optimal warehouse "
                    "route and packaging instructions.",
                    "optimize_route": True,
                    "include_packaging": True,
                },
                dependencies=["allocate_inventory"],
                timeout=150,
            ),
            TaskDefinition(
                task_id="pick_and_pack",
                name="Pick and Pack",
                description="Pick items and pack for shipment",
                task_type=TaskType.AGENT_TASK,
                agent_role=AgentRole.LOGISTICS,
                parameters={
                    "instruction": "Execute picking and packing according to "
                    "the picking list.",
                    "quality_check": True,
                    "packaging_standard": "company_standard",
                },
                dependencies=["prepare_picking_list"],
                timeout=300,
                retry_count=2,
            ),
            TaskDefinition(
                task_id="arrange_shipping",
                name="Arrange Shipping",
                description="Arrange shipping with carrier",
                task_type=TaskType.AGENT_TASK,
                agent_role=AgentRole.LOGISTICS,
                parameters={
                    "instruction": "Arrange shipping with preferred carrier. "
                    "Get shipping label and tracking number.",
                    "carrier_selection": "optimal",
                    "insurance_required": True,
                    "tracking_required": True,
                },
                dependencies=["pick_and_pack"],
                timeout=180,
            ),
            TaskDefinition(
                task_id="update_order_status",
                name="Update Order Status",
                description="Update order status and notify customer",
                task_type=TaskType.AGENT_TASK,
                agent_role=AgentRole.CUSTOMER,
                parameters={
                    "instruction": "Update order status to shipped and notify "
                    "customer with tracking information.",
                    "notification_methods": ["email", "sms"],
                    "include_tracking": True,
                },
                dependencies=["arrange_shipping"],
                timeout=120,
            ),
            TaskDefinition(
                task_id="confirm_delivery",
                name="Confirm Delivery",
                description="Confirm delivery with customer",
                task_type=TaskType.AGENT_TASK,
                agent_role=AgentRole.CUSTOMER,
                parameters={
                    "instruction": "Confirm delivery with customer after "
                    "estimated delivery date.",
                    "followup_timing": "1_day_after_estimated_delivery",
                    "require_confirmation": True,
                },
                dependencies=["update_order_status"],
                timeout=90,
            ),
            TaskDefinition(
                task_id="process_returns_if_needed",
                name="Process Returns if Needed",
                description="Process returns if customer requests",
                task_type=TaskType.CONDITIONAL_TASK,
                agent_role=AgentRole.CUSTOMER,
                parameters={
                    "instruction": "Process returns if customer requests "
                    "return or reports issues."
                },
                dependencies=["confirm_delivery"],
                conditions=[
                    {
                        "field": "return_requested",
                        "operator": "equals",
                        "value": True,
                        "comparison_type": "context",
                    }
                ],
                timeout=240,
            ),
        ]

        return WorkflowDefinition(
            workflow_id=str(uuid4()),
            name="Standard Order Fulfillment",
            version="1.0.0",
            description="Standard order fulfillment workflow from validation to delivery",
            tasks=tasks,
            entry_points=["validate_order"],
            max_execution_time=3600,  # 1 hour
            tags=["fulfillment", "logistics", "shipping"],
            metadata={
                "business_unit": "operations",
                "priority": "high",
                "sla_hours": 24,
                "shipping_partners": ["fedex", "ups", "dhl"],
            },
        )

    @staticmethod
    def create_rush_order_workflow() -> WorkflowDefinition:
        """Create rush order fulfillment workflow"""
        tasks = [
            TaskDefinition(
                task_id="rush_order_validation",
                name="Rush Order Validation",
                description="Validate rush order with priority checks",
                task_type=TaskType.AGENT_TASK,
                agent_role=AgentRole.INVENTORY,
                parameters={
                    "instruction": "Validate rush order with priority. Check "
                    "immediate availability and constraints.",
                    "priority_level": "highest",
                    "expedite_checks": True,
                },
                timeout=60,
            ),
            TaskDefinition(
                task_id="expedite_inventory_allocation",
                name="Expedite Inventory Allocation",
                description="Expedite inventory allocation for rush order",
                task_type=TaskType.AGENT_TASK,
                agent_role=AgentRole.INVENTORY,
                parameters={
                    "instruction": "Expedite inventory allocation, checking "
                    "all warehouses and potential substitutions.",
                    "check_alternatives": True,
                    "override_restrictions": True,
                },
                dependencies=["rush_order_validation"],
                timeout=90,
            ),
            TaskDefinition(
                task_id="immediate_picking",
                name="Immediate Picking",
                description="Immediate picking with priority",
                task_type=TaskType.AGENT_TASK,
                agent_role=AgentRole.LOGISTICS,
                parameters={
                    "instruction": "Immediate picking with highest priority. "
                    "Skip regular queue.",
                    "priority": "immediate",
                    "quality_check": "quick",
                },
                dependencies=["expedite_inventory_allocation"],
                timeout=120,
            ),
            TaskDefinition(
                task_id="express_shipping_arrangement",
                name="Express Shipping Arrangement",
                description="Arrange express shipping",
                task_type=TaskType.AGENT_TASK,
                agent_role=AgentRole.LOGISTICS,
                parameters={
                    "instruction": "Arrange express shipping with guaranteed "
                    "delivery times.",
                    "shipping_type": "express",
                    "guaranteed_delivery": True,
                },
                dependencies=["immediate_picking"],
                timeout=90,
            ),
            TaskDefinition(
                task_id="real_time_tracking_setup",
                name="Real-time Tracking Setup",
                description="Setup real-time tracking for rush order",
                task_type=TaskType.AGENT_TASK,
                agent_role=AgentRole.LOGISTICS,
                parameters={
                    "instruction": "Setup real-time tracking and notifications "
                    "for rush order.",
                    "tracking_level": "real_time",
                    "notification_frequency": "hourly",
                },
                dependencies=["express_shipping_arrangement"],
                timeout=60,
            ),
            TaskDefinition(
                task_id="priority_customer_notification",
                name="Priority Customer Notification",
                description="Priority notification to customer",
                task_type=TaskType.AGENT_TASK,
                agent_role=AgentRole.CUSTOMER,
                parameters={
                    "instruction": "Send priority notifications to customer "
                    "with all rush order details.",
                    "notification_channels": ["phone", "email", "sms"],
                    "confirm_receipt": True,
                },
                dependencies=["real_time_tracking_setup"],
                timeout=60,
            ),
        ]

        return WorkflowDefinition(
            workflow_id=str(uuid4()),
            name="Rush Order Fulfillment",
            version="1.0.0",
            description="Rush order fulfillment workflow for urgent orders",
            tasks=tasks,
            entry_points=["rush_order_validation"],
            max_execution_time=900,  # 15 minutes
            tags=["fulfillment", "rush", "priority"],
            metadata={
                "business_unit": "operations",
                "priority": "critical",
                "sla_minutes": 30,
                "requires_manager_approval": True,
                "additional_cost": True,
            },
        )
