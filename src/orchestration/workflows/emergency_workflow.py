# src/orchestration/workflows/emergency_workflow.py
from typing import Any, Dict, List
from uuid import uuid4

from src.utils.llm.prompt_templates import AgentRole

from ..core.schemas import TaskDefinition, TaskType, WorkflowDefinition


class EmergencyWorkflow:
    """
    Emergency workflows for critical situations.
    Includes system failures, security incidents, and urgent escalations.
    """

    @staticmethod
    def create_system_failure_workflow() -> WorkflowDefinition:
        """Create system failure emergency workflow"""
        tasks = [
            TaskDefinition(
                task_id="detect_failure",
                name="Detect System Failure",
                description="Detect and categorize system failure",
                task_type=TaskType.AGENT_TASK,
                agent_role=AgentRole.TECHNICAL_SUPPORT,
                parameters={
                    "instruction": "Detect and categorize system failure "
                    "based on alerts and metrics.",
                    "failure_types": ["database", "api", "infrastructure", "network"],
                },
                timeout=60,
            ),
            TaskDefinition(
                task_id="assess_impact",
                name="Assess Impact",
                description="Assess impact of system failure",
                task_type=TaskType.AGENT_TASK,
                agent_role=AgentRole.TECHNICAL_SUPPORT,
                parameters={
                    "instruction": "Assess impact of system failure on "
                    "operations and customers.",
                    "impact_areas": ["sales", "support", "fulfillment", "all"],
                },
                dependencies=["detect_failure"],
                timeout=90,
            ),
            TaskDefinition(
                task_id="initiate_emergency_protocol",
                name="Initiate Emergency Protocol",
                description="Initiate emergency response protocol",
                task_type=TaskType.AGENT_TASK,
                agent_role=AgentRole.ESCALATION,
                parameters={
                    "instruction": "Initiate emergency response protocol "
                    "based on failure severity.",
                    "protocol_level": "emergency",
                    "notify_stakeholders": True,
                },
                dependencies=["assess_impact"],
                timeout=120,
            ),
            TaskDefinition(
                task_id="implement_workaround",
                name="Implement Workaround",
                description="Implement temporary workaround",
                task_type=TaskType.AGENT_TASK,
                agent_role=AgentRole.TECHNICAL_SUPPORT,
                parameters={
                    "instruction": "Implement temporary workaround to restore "
                    "critical functionality.",
                    "workaround_type": "temporary",
                    "restore_critical_services": True,
                },
                dependencies=["initiate_emergency_protocol"],
                timeout=300,
            ),
            TaskDefinition(
                task_id="notify_customers",
                name="Notify Customers",
                description="Notify affected customers",
                task_type=TaskType.AGENT_TASK,
                agent_role=AgentRole.CUSTOMER,
                parameters={
                    "instruction": "Notify affected customers about system "
                    "issues and expected resolution.",
                    "notification_scope": "affected_customers",
                    "transparency_level": "high",
                },
                dependencies=["implement_workaround"],
                timeout=180,
            ),
            TaskDefinition(
                task_id="root_cause_analysis",
                name="Root Cause Analysis",
                description="Perform root cause analysis",
                task_type=TaskType.AGENT_TASK,
                agent_role=AgentRole.TECHNICAL_SUPPORT,
                parameters={
                    "instruction": "Perform root cause analysis of the "
                    "system failure.",
                    "analysis_depth": "comprehensive",
                    "timeline_reconstruction": True,
                },
                dependencies=["implement_workaround"],
                timeout=600,
            ),
            TaskDefinition(
                task_id="implement_permanent_fix",
                name="Implement Permanent Fix",
                description="Implement permanent fix for root cause",
                task_type=TaskType.AGENT_TASK,
                agent_role=AgentRole.TECHNICAL_SUPPORT,
                parameters={
                    "instruction": "Implement permanent fix for the "
                    "identified root cause.",
                    "testing_required": True,
                    "rollback_plan": True,
                },
                dependencies=["root_cause_analysis"],
                timeout=900,
            ),
            TaskDefinition(
                task_id="post_mortem_documentation",
                name="Post-mortem Documentation",
                description="Document incident and lessons learned",
                task_type=TaskType.AGENT_TASK,
                agent_role=AgentRole.RAG,
                parameters={
                    "instruction": "Document incident details, response, "
                    "and lessons learned.",
                    "documentation_template": "post_mortem",
                    "share_learnings": True,
                },
                dependencies=["implement_permanent_fix"],
                timeout=240,
            ),
        ]

        return WorkflowDefinition(
            workflow_id=str(uuid4()),
            name="System Failure Emergency Response",
            version="1.0.0",
            description="Emergency workflow for responding to system failures",
            tasks=tasks,
            entry_points=["detect_failure"],
            max_execution_time=3600,  # 1 hour
            tags=["emergency", "system", "failure", "response"],
            metadata={
                "business_unit": "operations",
                "priority": "critical",
                "sla_minutes": 5,
                "requires_management_escalation": True,
                "automated_response": True,
            },
        )

    @staticmethod
    def create_security_incident_workflow() -> WorkflowDefinition:
        """Create security incident emergency workflow"""
        tasks = [
            TaskDefinition(
                task_id="detect_security_incident",
                name="Detect Security Incident",
                description="Detect potential security incident",
                task_type=TaskType.AGENT_TASK,
                agent_role=AgentRole.COMPLIANCE,
                parameters={
                    "instruction": "Detect and classify potential security "
                    "incident based on alerts.",
                    "incident_types": [
                        "breach",
                        "attack",
                        "unauthorized_access",
                        "data_leak",
                    ],
                },
                timeout=60,
            ),
            TaskDefinition(
                task_id="isolate_affected_systems",
                name="Isolate Affected Systems",
                description="Isolate affected systems to prevent spread",
                task_type=TaskType.AGENT_TASK,
                agent_role=AgentRole.TECHNICAL_SUPPORT,
                parameters={
                    "instruction": "Isolate affected systems to prevent "
                    "further damage or data loss.",
                    "isolation_method": "network_segmentation",
                    "preserve_evidence": True,
                },
                dependencies=["detect_security_incident"],
                timeout=120,
            ),
            TaskDefinition(
                task_id="assess_data_breach",
                name="Assess Data Breach",
                description="Assess potential data breach impact",
                task_type=TaskType.AGENT_TASK,
                agent_role=AgentRole.COMPLIANCE,
                parameters={
                    "instruction": "Assess potential data breach impact and "
                    "affected data types.",
                    "data_types": [
                        "pii",
                        "financial",
                        "intellectual_property",
                        "credentials",
                    ],
                },
                dependencies=["isolate_affected_systems"],
                timeout=180,
            ),
            TaskDefinition(
                task_id="notify_authorities",
                name="Notify Authorities",
                description="Notify relevant authorities if required",
                task_type=TaskType.CONDITIONAL_TASK,
                agent_role=AgentRole.COMPLIANCE,
                parameters={
                    "instruction": "Determine if notification to authorities "
                    "is required based on breach severity."
                },
                dependencies=["assess_data_breach"],
                conditions=[
                    {
                        "field": "breach_severity",
                        "operator": "greater_than",
                        "value": "high",
                        "comparison_type": "context",
                    }
                ],
                timeout=240,
            ),
            TaskDefinition(
                task_id="notify_affected_parties",
                name="Notify Affected Parties",
                description="Notify affected customers and partners",
                task_type=TaskType.AGENT_TASK,
                agent_role=AgentRole.CUSTOMER,
                parameters={
                    "instruction": "Notify affected customers and partners "
                    "about the security incident.",
                    "notification_requirements": "regulatory",
                    "provide_guidance": True,
                },
                dependencies=["assess_data_breach"],
                timeout=300,
            ),
            TaskDefinition(
                task_id="remediate_vulnerability",
                name="Remediate Vulnerability",
                description="Remediate identified vulnerability",
                task_type=TaskType.AGENT_TASK,
                agent_role=AgentRole.TECHNICAL_SUPPORT,
                parameters={
                    "instruction": "Remediate the identified vulnerability "
                    "that caused the incident.",
                    "remediation_priority": "highest",
                    "system_wide_patch": True,
                },
                dependencies=["isolate_affected_systems"],
                timeout=600,
            ),
            TaskDefinition(
                task_id="enhance_security_measures",
                name="Enhance Security Measures",
                description="Enhance security measures post-incident",
                task_type=TaskType.AGENT_TASK,
                agent_role=AgentRole.COMPLIANCE,
                parameters={
                    "instruction": "Enhance security measures based on "
                    "lessons learned from incident.",
                    "security_enhancements": [
                        "monitoring",
                        "access_controls",
                        "encryption",
                    ],
                },
                dependencies=["remediate_vulnerability"],
                timeout=240,
            ),
        ]

        return WorkflowDefinition(
            workflow_id=str(uuid4()),
            name="Security Incident Emergency Response",
            version="1.0.0",
            description="Emergency workflow for responding to security incidents",
            tasks=tasks,
            entry_points=["detect_security_incident"],
            max_execution_time=7200,  # 2 hours
            tags=["emergency", "security", "incident", "compliance"],
            metadata={
                "business_unit": "security",
                "priority": "critical",
                "sla_minutes": 15,
                "legal_requirements": True,
                "regulatory_reporting": True,
            },
        )

    @staticmethod
    def create_supply_chain_disruption_workflow() -> WorkflowDefinition:
        """Create supply chain disruption emergency workflow"""
        tasks = [
            TaskDefinition(
                task_id="detect_supply_disruption",
                name="Detect Supply Chain Disruption",
                description="Detect supply chain disruption",
                task_type=TaskType.AGENT_TASK,
                agent_role=AgentRole.INVENTORY,
                parameters={
                    "instruction": "Detect and assess supply chain disruption "
                    "based on supplier notifications and inventory levels.",
                    "disruption_types": [
                        "supplier_failure",
                        "transport_issue",
                        "quality_problem",
                    ],
                },
                timeout=120,
            ),
            TaskDefinition(
                task_id="assess_inventory_impact",
                name="Assess Inventory Impact",
                description="Assess impact on inventory and orders",
                task_type=TaskType.AGENT_TASK,
                agent_role=AgentRole.INVENTORY,
                parameters={
                    "instruction": "Assess impact on current inventory and "
                    "pending orders.",
                    "impact_scope": ["current_orders", "future_orders", "safety_stock"],
                },
                dependencies=["detect_supply_disruption"],
                timeout=180,
            ),
            TaskDefinition(
                task_id="identify_alternative_suppliers",
                name="Identify Alternative Suppliers",
                description="Identify alternative suppliers",
                task_type=TaskType.AGENT_TASK,
                agent_role=AgentRole.RAG,
                parameters={
                    "instruction": "Identify alternative suppliers for "
                    "affected products.",
                    "supplier_criteria": [
                        "availability",
                        "quality",
                        "price",
                        "delivery_time",
                    ],
                },
                dependencies=["assess_inventory_impact"],
                timeout=240,
            ),
            TaskDefinition(
                task_id="prioritize_critical_orders",
                name="Prioritize Critical Orders",
                description="Prioritize critical customer orders",
                task_type=TaskType.AGENT_TASK,
                agent_role=AgentRole.SALES,
                parameters={
                    "instruction": "Prioritize critical customer orders "
                    "based on importance and contracts.",
                    "prioritization_criteria": ["contractual", "strategic", "revenue"],
                },
                dependencies=["assess_inventory_impact"],
                timeout=180,
            ),
            TaskDefinition(
                task_id="notify_affected_customers",
                name="Notify Affected Customers",
                description="Notify customers about delivery delays",
                task_type=TaskType.AGENT_TASK,
                agent_role=AgentRole.CUSTOMER,
                parameters={
                    "instruction": "Notify affected customers about "
                    "potential delivery delays.",
                    "notification_timing": "immediate",
                    "offer_alternatives": True,
                },
                dependencies=["prioritize_critical_orders"],
                timeout=300,
            ),
            TaskDefinition(
                task_id="implement_contingency_plan",
                name="Implement Contingency Plan",
                description="Implement supply chain contingency plan",
                task_type=TaskType.AGENT_TASK,
                agent_role=AgentRole.LOGISTICS,
                parameters={
                    "instruction": "Implement supply chain contingency plan "
                    "to minimize disruption.",
                    "contingency_options": [
                        "alternative_suppliers",
                        "inventory_redistribution",
                        "product_substitution",
                    ],
                },
                dependencies=["identify_alternative_suppliers"],
                timeout=360,
            ),
            TaskDefinition(
                task_id="monitor_recovery",
                name="Monitor Recovery",
                description="Monitor supply chain recovery",
                task_type=TaskType.AGENT_TASK,
                agent_role=AgentRole.INVENTORY,
                parameters={
                    "instruction": "Monitor supply chain recovery and "
                    "update stakeholders.",
                    "monitoring_frequency": "daily",
                    "recovery_metrics": [
                        "inventory_levels",
                        "order_fulfillment",
                        "supplier_performance",
                    ],
                },
                dependencies=["implement_contingency_plan"],
                timeout=180,
            ),
        ]

        return WorkflowDefinition(
            workflow_id=str(uuid4()),
            name="Supply Chain Disruption Response",
            version="1.0.0",
            description="Emergency workflow for responding to supply chain disruptions",
            tasks=tasks,
            entry_points=["detect_supply_disruption"],
            max_execution_time=5400,  # 1.5 hours
            tags=["emergency", "supply_chain", "disruption", "logistics"],
            metadata={
                "business_unit": "operations",
                "priority": "high",
                "sla_hours": 2,
                "requires_executive_approval": True,
                "financial_impact": True,
            },
        )
