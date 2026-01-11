# src/agents/operations/compliance_agent.py
import asyncio
import json
import logging
import re
from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional, Tuple

from src.agents.base.specialized_agent import SpecializedAgent
from src.agents.tools.database_tools import DatabaseTools
from src.config.logging import get_logger
from src.core.schemas import Message
from src.database.repositories.compliance_repository import ComplianceRepository
from src.utils.llm.client import LLMClient
from src.utils.llm.prompt_templates import AgentRole
from src.utils.validation.business_rules import (
    ComplianceViolation,
    DataProtectionCompliance,
    EnhancedBusinessRuleEngine,
    RegulatoryCompliance,
)

logger = get_logger(__name__)


class IntelligentComplianceAgent(SpecializedAgent):
    """Enhanced compliance agent with comprehensive regulatory intelligence"""

    def __init__(
        self,
        compliance_repo: ComplianceRepository = None,
        regulations: List[Dict[str, Any]] = None,
    ):
        super().__init__(
            role=AgentRole.COMPLIANCE,
            name="Intelligent Compliance Officer",
            description="Advanced regulatory compliance with AI-powered risk assessment and real-time monitoring",
            capabilities=[
                "regulatory_compliance_check",
                "environmental_compliance",
                "trade_compliance",
                "data_protection_compliance",
                "safety_compliance",
                "real_time_monitoring",
                "risk_assessment",
                "compliance_documentation",
                "audit_trail_management",
                "violation_remediation",
                "regulatory_intelligence",
                "predictive_compliance",
            ],
        )

        self.compliance_repo = compliance_repo or ComplianceRepository()
        self.db_tools = DatabaseTools()
        self.business_rule_engine = EnhancedBusinessRuleEngine()

        # Enhanced regulatory knowledge base
        self.regulations = regulations or self._build_comprehensive_regulations()

        # Compliance monitoring cache
        self.compliance_cache = {}
        self.violation_history = []

        # Risk scoring matrix
        self.risk_matrix = self._initialize_risk_matrix()

        logger.info(
            "Intelligent Compliance Agent initialized with enhanced capabilities"
        )

    async def process(
        self, message: Message, context: Dict[str, Any] = None
    ) -> Message:
        """Process compliance requests with comprehensive analysis"""
        try:
            # Extract compliance request details
            request_data = self._parse_compliance_request(message.content, context)

            # Perform comprehensive compliance check
            compliance_result = await self._comprehensive_compliance_check(request_data)

            # Generate intelligent response
            response = await self._generate_compliance_response(
                compliance_result, request_data
            )

            return Message(
                role="assistant",
                content=response["message"],
                metadata={
                    "compliance_status": response["status"],
                    "violations": response.get("violations", []),
                    "recommendations": response.get("recommendations", {}),
                    "risk_score": response.get("risk_score", 0),
                    "agent": self.name,
                },
            )

        except Exception as e:
            logger.error(f"Compliance processing error: {e}")
            return Message(
                role="assistant",
                content="I apologize, but I encountered an issue while checking compliance. Please provide more details about your compliance requirements.",
                metadata={"error": str(e), "agent": self.name},
            )

    def _parse_compliance_request(
        self, content: str, context: Dict = None
    ) -> Dict[str, Any]:
        """Parse and categorize compliance request using NLP"""

        # Enhanced compliance request patterns
        patterns = {
            "environmental": {
                "keywords": [
                    "environmental",
                    "fsc",
                    "recycled",
                    "sustainable",
                    "green",
                    "eco-friendly",
                ],
                "patterns": [
                    r"environmental\s+compliance",
                    r"fsc\s+certified",
                    r"recycled\s+content",
                    r"forest\s+stewardship",
                    r"carbon\s+footprint",
                ],
            },
            "trade": {
                "keywords": [
                    "export",
                    "import",
                    "international",
                    "customs",
                    "tariff",
                    "duty",
                ],
                "patterns": [
                    r"export\s+license",
                    r"trade\s+compliance",
                    r"customs\s+declaration",
                    r"international\s+shipping",
                    r"duty\s+rates",
                ],
            },
            "safety": {
                "keywords": ["safety", "hazard", "msds", "sds", "chemical", "osha"],
                "patterns": [
                    r"safety\s+data\s+sheet",
                    r"hazard\s+communication",
                    r"chemical\s+safety",
                    r"workplace\s+safety",
                    r"osha\s+compliance",
                ],
            },
            "data_protection": {
                "keywords": ["gdpr", "privacy", "data", "pci", "personal", "consent"],
                "patterns": [
                    r"data\s+protection",
                    r"gdpr\s+compliance",
                    r"privacy\s+policy",
                    r"personal\s+data",
                    r"consent\s+management",
                ],
            },
            "general": {
                "keywords": [
                    "compliance",
                    "regulation",
                    "audit",
                    "policy",
                    "requirement",
                ],
                "patterns": [
                    r"compliance\s+check",
                    r"regulatory\s+requirement",
                    r"audit\s+preparation",
                    r"policy\s+verification",
                ],
            },
        }

        content_lower = content.lower()
        detected_categories = []

        # Pattern matching for compliance categories
        for category, data in patterns.items():
            # Check keywords
            if any(keyword in content_lower for keyword in data["keywords"]):
                detected_categories.append(category)

            # Check regex patterns
            if any(re.search(pattern, content_lower) for pattern in data["patterns"]):
                if category not in detected_categories:
                    detected_categories.append(category)

        # Extract specific entities
        entities = self._extract_compliance_entities(content)

        # Determine urgency
        urgency = self._assess_urgency(content, context)

        return {
            "original_content": content,
            "categories": detected_categories or ["general"],
            "entities": entities,
            "urgency": urgency,
            "context": context or {},
            "timestamp": datetime.now(),
        }

    def _extract_compliance_entities(self, content: str) -> Dict[str, Any]:
        """Extract specific compliance-related entities"""
        entities = {}

        # Product codes
        product_pattern = r"\b[A-Z]{2,4}-\d{3,5}\b"
        entities["product_codes"] = re.findall(product_pattern, content)

        # Country codes
        country_pattern = r"\b[A-Z]{2}\b"
        entities["country_codes"] = re.findall(country_pattern, content)

        # Regulation references
        regulation_patterns = {
            "gdpr": r"gdpr|general data protection regulation",
            "osha": r"osha|occupational safety",
            "epa": r"epa|environmental protection",
            "fsc": r"fsc|forest stewardship",
            "iso": r"iso\s+\d{4,5}",
        }

        entities["regulations"] = []
        for reg_type, pattern in regulation_patterns.items():
            if re.search(pattern, content.lower()):
                entities["regulations"].append(reg_type)

        # Dates
        date_pattern = r"\b\d{1,2}[/-]\d{1,2}[/-]\d{2,4}\b"
        entities["dates"] = re.findall(date_pattern, content)

        # Percentages
        percentage_pattern = r"\b\d{1,3}\.?\d*%\b"
        entities["percentages"] = re.findall(percentage_pattern, content)

        return entities

    def _assess_urgency(self, content: str, context: Dict) -> str:
        """Assess urgency of compliance request"""
        content_lower = content.lower()

        # High urgency indicators
        high_urgency_terms = [
            "urgent",
            "immediate",
            "asap",
            "emergency",
            "critical",
            "violation",
            "audit tomorrow",
            "inspector",
            "fine",
            "lawsuit",
            "investigation",
        ]

        # Medium urgency indicators
        medium_urgency_terms = [
            "audit next week",
            "deadline",
            "due date",
            "inspection",
            "compliance review",
            "certification renewal",
        ]

        if any(term in content_lower for term in high_urgency_terms):
            return "high"
        elif any(term in content_lower for term in medium_urgency_terms):
            return "medium"
        else:
            return "low"

    async def _comprehensive_compliance_check(
        self, request_data: Dict[str, Any]
    ) -> Dict[str, Any]:
        """Perform comprehensive multi-dimensional compliance check"""

        # Build compliance context from request
        compliance_context = {
            "product_data": self._extract_product_context(request_data),
            "order_data": self._extract_order_context(request_data),
            "facility_data": self._extract_facility_context(request_data),
            "data_request": self._extract_data_context(request_data),
            "payment_data": self._extract_payment_context(request_data),
        }

        # Run comprehensive compliance validation
        (
            is_compliant,
            violations,
            recommendations,
        ) = await self.business_rule_engine.validate_comprehensive_compliance(
            compliance_context
        )

        # Calculate risk score
        risk_score = self._calculate_risk_score(violations)

        # Generate compliance summary
        summary = self._generate_compliance_summary(
            violations, recommendations, risk_score
        )

        # Store for audit trail
        await self._store_compliance_check(request_data, violations, risk_score)

        return {
            "is_compliant": is_compliant,
            "violations": [v.to_dict() for v in violations],
            "recommendations": recommendations,
            "risk_score": risk_score,
            "summary": summary,
            "compliance_context": compliance_context,
        }

    def _extract_product_context(self, request_data: Dict) -> Dict[str, Any]:
        """Extract product-related compliance context"""
        entities = request_data.get("entities", {})
        content = request_data.get("original_content", "")

        # Default product data
        product_data = {
            "product_type": "paper",
            "fsc_certified_percentage": 50.0,  # Default assumption
            "recycled_content_percentage": 25.0,
            "voc_emissions": 10.0,
            "product_codes": entities.get("product_codes", []),
        }

        # Extract specific values from content if present
        content_lower = content.lower()

        # FSC percentage
        fsc_match = re.search(r"fsc.*?(\d{1,3}\.?\d*)%", content_lower)
        if fsc_match:
            product_data["fsc_certified_percentage"] = float(fsc_match.group(1))

        # Recycled content
        recycled_match = re.search(r"recycled.*?(\d{1,3}\.?\d*)%", content_lower)
        if recycled_match:
            product_data["recycled_content_percentage"] = float(recycled_match.group(1))

        return product_data

    def _extract_order_context(self, request_data: Dict) -> Dict[str, Any]:
        """Extract order-related compliance context"""
        entities = request_data.get("entities", {})

        order_data = {
            "destination_country": "",
            "product_category": "paper_products",
            "order_value": 1000.0,
            "customer_type": "standard",
        }

        # Extract country from entities
        if entities.get("country_codes"):
            order_data["destination_country"] = entities["country_codes"][0]

        return order_data

    def _extract_facility_context(self, request_data: Dict) -> Dict[str, Any]:
        """Extract facility safety context"""
        return {
            "chemicals_used": ["chlorine", "sodium_hydroxide"],
            "sds_sheets_available": ["chlorine"],  # Missing sodium_hydroxide SDS
            "fire_safety_systems": ["sprinkler", "alarm"],
            "storage_areas": ["chemical_storage", "paper_warehouse"],
        }

    def _extract_data_context(self, request_data: Dict) -> Dict[str, Any]:
        """Extract data protection context"""
        content = request_data.get("original_content", "").lower()

        data_context = {
            "data_type": "customer_data",
            "retention_days": 365 * 7,  # Default 7 years
            "processing_purpose": "transaction_processing",
            "consent_obtained": True,
        }

        # Detect data protection specific contexts
        if any(term in content for term in ["marketing", "newsletter", "promotion"]):
            data_context["processing_purpose"] = "marketing_emails"
            data_context["consent_obtained"] = False  # Trigger compliance check

        return data_context

    def _extract_payment_context(self, request_data: Dict) -> Dict[str, Any]:
        """Extract payment data context"""
        return {
            "stored_fields": ["card_number", "expiry_date"],  # No CVV stored
            "encryption_status": {
                "card_number": "encrypted",
                "expiry_date": "encrypted",
            },
            "access_control": {"two_factor_auth": True, "session_timeout": 15},
        }

    def _calculate_risk_score(self, violations: List[ComplianceViolation]) -> float:
        """Calculate overall compliance risk score (0-100)"""
        if not violations:
            return 0.0

        severity_weights = {"critical": 25.0, "high": 15.0, "medium": 8.0, "low": 3.0}

        total_score = sum(severity_weights.get(v.severity, 5.0) for v in violations)

        # Cap at 100
        return min(100.0, total_score)

    def _generate_compliance_summary(
        self,
        violations: List[ComplianceViolation],
        recommendations: Dict[str, Any],
        risk_score: float,
    ) -> Dict[str, Any]:
        """Generate executive summary of compliance status"""

        total_violations = len(violations)
        critical_violations = len([v for v in violations if v.severity == "critical"])
        high_violations = len([v for v in violations if v.severity == "high"])

        # Determine overall status
        if critical_violations > 0:
            status = "NON_COMPLIANT"
            status_message = f"CRITICAL: {critical_violations} critical violations require immediate attention"
        elif high_violations > 0:
            status = "AT_RISK"
            status_message = (
                f"WARNING: {high_violations} high-priority violations need resolution"
            )
        elif total_violations > 0:
            status = "MINOR_ISSUES"
            status_message = (
                f"CAUTION: {total_violations} minor issues identified for improvement"
            )
        else:
            status = "COMPLIANT"
            status_message = "All compliance checks passed successfully"

        return {
            "status": status,
            "status_message": status_message,
            "risk_score": risk_score,
            "total_violations": total_violations,
            "breakdown": {
                "critical": critical_violations,
                "high": high_violations,
                "medium": len([v for v in violations if v.severity == "medium"]),
                "low": len([v for v in violations if v.severity == "low"]),
            },
            "immediate_actions_required": len(
                recommendations.get("immediate_actions", [])
            ),
            "monitoring_items": len(recommendations.get("monitoring_required", [])),
            "process_improvements": len(
                recommendations.get("process_improvements", [])
            ),
        }
        self._initialize_compliance_tools()

        # System prompt for compliance
        self.system_prompt = self._compliance_system_prompt()

        # Monitoring for compliance violations
        self._monitoring_task: Optional[asyncio.Task] = None

    def _compliance_system_prompt(self) -> str:
        """Compliance-specific system prompt"""
        return f"""{super()._default_system_prompt()}

You are the Compliance Officer for Beaver's Choice Paper Company.
Your responsibilities:
1. Ensure regulatory compliance with industry standards
2. Verify certifications and licenses
3. Conduct compliance audits
4. Assess risks and provide mitigation strategies
5. Validate documentation and contracts
6. Monitor for compliance violations

Key Regulations:
{self._format_regulations_for_prompt()}

Always prioritize safety, legality, and ethical business practices.
        """

    def _default_regulations(self) -> List[Dict[str, Any]]:
        """Default regulations for paper industry"""
        return [
            {
                "regulation_id": "FSC_STD",
                "name": "Forest Stewardship Council",
                "type": "certification",
                "applicability": ["sustainable_sourcing", "environmental"],
                "requirements": [
                    "Chain of custody certification",
                    "Sustainable forest management",
                    "Traceability documentation",
                ],
                "validity_period": 365,  # days
                "authority": "FSC International",
            },
            {
                "regulation_id": "SFI_STD",
                "name": "Sustainable Forestry Initiative",
                "type": "certification",
                "applicability": ["sustainable_sourcing", "environmental"],
                "requirements": [
                    "SFI chain of custody",
                    "Annual audit reports",
                    "Continuous improvement plans",
                ],
                "validity_period": 365,
                "authority": "SFI Inc.",
            },
            {
                "regulation_id": "REACH_EU",
                "name": "REACH Regulation",
                "type": "chemical",
                "applicability": ["chemical_safety", "eu_market"],
                "requirements": [
                    "Chemical substance registration",
                    "Safety data sheets",
                    "Restricted substances compliance",
                ],
                "validity_period": 0,  # Ongoing
                "authority": "European Chemicals Agency",
            },
            {
                "regulation_id": "ROHS_DIR",
                "name": "RoHS Directive",
                "type": "material",
                "applicability": ["material_safety", "electronics"],
                "requirements": [
                    "Restricted substances testing",
                    "Technical documentation",
                    "CE marking compliance",
                ],
                "validity_period": 0,
                "authority": "European Union",
            },
            {
                "regulation_id": "CPSC_STD",
                "name": "Consumer Product Safety",
                "type": "safety",
                "applicability": ["product_safety", "us_market"],
                "requirements": [
                    "Product testing",
                    "Warning labels",
                    "Incident reporting",
                ],
                "validity_period": 0,
                "authority": "US CPSC",
            },
        ]

    def _load_compliance_policies(self) -> Dict[str, Any]:
        """Load compliance policies"""
        return {
            "sourcing_policy": {
                "name": "Sustainable Sourcing Policy",
                "requirements": [
                    "All wood fiber must be from certified sustainable sources",
                    "Minimum 30% recycled content in all products",
                    "No sourcing from protected or high-conservation-value forests",
                ],
                "verification_methods": ["certificate_validation", "supplier_audit"],
                "compliance_threshold": 100,  # Percentage
            },
            "quality_policy": {
                "name": "Quality Assurance Policy",
                "requirements": [
                    "All products must meet ASTM D standards",
                    "Regular quality testing required",
                    "Batch traceability maintained",
                ],
                "verification_methods": ["test_reports", "inspection_records"],
                "compliance_threshold": 95,
            },
            "safety_policy": {
                "name": "Product Safety Policy",
                "requirements": [
                    "No harmful chemicals above regulatory limits",
                    "Proper warning labels on all products",
                    "Safety data sheets available",
                ],
                "verification_methods": ["safety_tests", "label_review"],
                "compliance_threshold": 100,
            },
            "ethics_policy": {
                "name": "Business Ethics Policy",
                "requirements": [
                    "No child or forced labor in supply chain",
                    "Fair labor practices",
                    "Anti-corruption compliance",
                ],
                "verification_methods": ["supplier_declaration", "third_party_audit"],
                "compliance_threshold": 100,
            },
        }

    def _format_regulations_for_prompt(self) -> str:
        """Format regulations for system prompt"""
        regulation_info = []
        for reg in self.regulations:
            info = f"- {reg['name']} ({reg['regulation_id']}): {reg['type']} regulation"
            info += f"\n  Applicability: {', '.join(reg['applicability'])}"
            info += f"\n  Requirements: {', '.join(reg['requirements'][:2])}"
            regulation_info.append(info)
        return "\n".join(regulation_info)

    def _initialize_compliance_tools(self):
        """Initialize compliance-specific tools"""
        self.add_tool(
            name="check_regulatory_compliance",
            tool_func=self._check_regulatory_compliance,
            description="Check compliance with specific regulations or standards",
        )

        self.add_tool(
            name="validate_certification",
            tool_func=self._validate_certification,
            description="Validate certifications and their expiration status",
        )

        self.add_tool(
            name="conduct_compliance_audit",
            tool_func=self._conduct_compliance_audit,
            description="Conduct a compliance audit for products, suppliers, or processes",
        )

        self.add_tool(
            name="assess_risk",
            tool_func=self._assess_risk,
            description="Assess compliance risks and provide mitigation strategies",
        )

        self.add_tool(
            name="verify_documentation",
            tool_func=self._verify_documentation,
            description="Verify compliance documentation and records",
        )

        self.add_tool(
            name="generate_compliance_report",
            tool_func=self._generate_compliance_report,
            description="Generate compliance reports and certificates",
        )

        self.add_tool(
            name="check_policy_compliance",
            tool_func=self._check_policy_compliance,
            description="Check compliance with internal policies",
        )

        self.add_tool(
            name="monitor_compliance_violations",
            tool_func=self._monitor_compliance_violations,
            description="Monitor for compliance violations and alerts",
        )

        self.add_tool(
            name="provide_compliance_guidance",
            tool_func=self._provide_compliance_guidance,
            description="Provide guidance on compliance requirements",
        )

    async def _generate_compliance_report(
        self,
        report_type: str,
        target_id: str,
        **kwargs,
    ) -> Dict[str, Any]:
        """Generate compliance report"""
        try:
            report = await self.compliance_repo.create_compliance_report(
                report_type, target_id
            )

            if not report:
                return {
                    "success": False,
                    "error": "Failed to generate compliance report",
                }

            return {"success": True, "report": report}

        except Exception as e:
            logger.error(f"Failed to generate compliance report: {e}")
            return {"success": False, "error": str(e)}

    async def _check_policy_compliance(
        self,
        policy_name: str,
        entity_data: Dict[str, Any],
        **kwargs,
    ) -> Dict[str, Any]:
        """Check compliance with internal policies"""
        try:
            policy = self.policies.get(policy_name)
            if not policy:
                return {"success": False, "error": f"Policy {policy_name} not found"}

            requirements = policy["requirements"]
            verification_methods = policy["verification_methods"]
            compliance_threshold = policy["compliance_threshold"]

            # Simple compliance check logic (to be expanded)
            met_requirements = [
                req
                for req in requirements
                if req in entity_data.get("compliance_evidence", [])
            ]
            compliance_percentage = (len(met_requirements) / len(requirements)) * 100

            is_compliant = compliance_percentage >= compliance_threshold

            return {
                "success": True,
                "policy_name": policy_name,
                "is_compliant": is_compliant,
                "compliance_percentage": compliance_percentage,
                "requirements_met": met_requirements,
                "requirements_missing": [
                    req for req in requirements if req not in met_requirements
                ],
            }

        except Exception as e:
            logger.error(f"Failed to check policy compliance: {e}")
            return {"success": False, "error": str(e)}

    async def _monitor_compliance_violations(
        self, monitoring_interval: int = 3600, **kwargs
    ) -> Dict[str, Any]:
        """Monitor compliance violations"""
        try:
            violations = await self.compliance_repo.get_compliance_violations(
                monitoring_interval
            )

            if not violations:
                return {
                    "success": False,
                    "error": "No compliance violations found in the specified interval",
                }

            return {"success": True, "violations": violations}

        except Exception as e:
            logger.error(f"Failed to monitor compliance violations: {e}")
            return {"success": False, "error": str(e)}

    async def _provide_compliance_guidance(
        self,
        product_id: str = None,
        regulation_ids: List[str] = None,
        market: str = None,
        **kwargs,
    ) -> Dict[str, Any]:
        """Provide compliance guidance"""
        try:
            guidance = await self.compliance_repo.get_compliance_guidance(
                product_id, regulation_ids, market
            )

            if not guidance:
                return {
                    "success": False,
                    "error": "No guidance found for the specified parameters",
                }

            return {"success": True, "guidance": guidance}

        except Exception as e:
            logger.error(f"Failed to provide compliance guidance: {e}")
            return {"success": False, "error": str(e)}

    async def _check_regulatory_compliance(
        self,
        product_id: str = None,
        regulation_ids: List[str] = None,
        market: str = None,
        **kwargs,
    ) -> Dict[str, Any]:
        """Check regulatory compliance"""
        try:
            # Get product information
            product_info = await self._get_product_compliance_data(product_id)

            if not product_info and product_id:
                return {"success": False, "error": f"Product {product_id} not found"}

            # Determine applicable regulations
            applicable_regulations = self._get_applicable_regulations(
                product_info, regulation_ids, market
            )

            # Check compliance for each regulation
            compliance_results = []
            all_compliant = True

            for regulation in applicable_regulations:
                is_compliant, details = await self._check_single_regulation(
                    regulation, product_info
                )

                compliance_results.append(
                    {
                        "regulation_id": regulation["regulation_id"],
                        "regulation_name": regulation["name"],
                        "compliant": is_compliant,
                        "requirements_met": details.get("requirements_met", []),
                        "requirements_missing": details.get("requirements_missing", []),
                        "evidence": details.get("evidence", []),
                        "expiry_date": details.get("expiry_date"),
                        "days_until_expiry": details.get("days_until_expiry"),
                        "severity": self._get_compliance_severity(
                            is_compliant, details
                        ),
                    }
                )

                if not is_compliant:
                    all_compliant = False

            # Calculate overall compliance score
            compliance_score = self._calculate_compliance_score(compliance_results)

            return {
                "success": True,
                "product_id": product_id,
                "market": market,
                "all_compliant": all_compliant,
                "compliance_score": compliance_score,
                "applicable_regulations": len(applicable_regulations),
                "compliance_results": compliance_results,
                "recommendations": await self._generate_compliance_recommendations(
                    compliance_results
                ),
                "certificates_needed": self._identify_missing_certificates(
                    compliance_results
                ),
            }

        except Exception as e:
            logger.error(f"Failed to check regulatory compliance: {e}")
            return {"success": False, "error": str(e)}

    async def _get_compliance_severity(
        self, is_compliant: bool, details: Dict[str, Any]
    ) -> str:
        """Get compliance severity"""
        if not is_compliant:
            missing_reqs = details.get("requirements_missing", [])
            if len(missing_reqs) > 3:
                return "high"
            elif len(missing_reqs) == 2 or len(missing_reqs) == 3:
                return "medium"
            else:
                return "low"
        return "compliant"

    async def _calculate_compliance_score(
        self, compliance_results: List[Dict[str, Any]]
    ) -> float:
        """Calculate compliance score"""
        if not compliance_results:
            return 100.0

        total_regs = len(compliance_results)
        compliant_regs = sum(1 for result in compliance_results if result["compliant"])

        score = (compliant_regs / total_regs) * 100
        return round(score, 2)

    async def _identify_missing_certificates(
        self, compliance_results: List[Dict[str, Any]]
    ) -> List[Dict[str, Any]]:
        """Identify missing certificates based on compliance results"""
        missing_certificates = []

        for result in compliance_results:
            if not result["compliant"]:
                for req in result.get("requirements_missing", []):
                    if "certification" in req.lower():
                        missing_certificates.append(
                            {
                                "regulation_id": result["regulation_id"],
                                "regulation_name": result["regulation_name"],
                                "requirement": req,
                            }
                        )

        return missing_certificates

    async def _generate_compliance_recommendations(
        self, compliance_results: List[Dict[str, Any]]
    ) -> List[str]:
        """Generate compliance recommendations"""
        recommendations = []

        for result in compliance_results:
            if not result["compliant"]:
                missing_reqs = result.get("requirements_missing", [])
                for req in missing_reqs:
                    recommendations.append(
                        f"To comply with {result['regulation_name']}, address requirement: {req}"
                    )

                if result.get("days_until_expiry") is not None:
                    if result["days_until_expiry"] <= 0:
                        recommendations.append(
                            f"Renew expired certification for {result['regulation_name']}"
                        )
                    elif result["days_until_expiry"] < 30:
                        recommendations.append(
                            f"Prepare to renew certification for {result['regulation_name']} (expires in {result['days_until_expiry']} days)"
                        )

        return recommendations

    async def _get_product_compliance_data(self, product_id: str) -> Dict[str, Any]:
        """Get product compliance data"""
        try:
            # Query database for product compliance info
            query = """
            SELECT p.*, 
                   pc.certifications,
                   pc.test_reports,
                   pc.safety_data,
                   pc.compliance_notes
            FROM products p
            LEFT JOIN product_compliance pc ON p.product_id = pc.product_id
            WHERE p.product_id = :product_id
            """

            results = await self.db_tools.execute_query(
                query, {"product_id": product_id}
            )

            if results:
                return results[0]
            else:
                # Return default structure
                return {
                    "product_id": product_id,
                    "product_type": "unknown",
                    "materials": [],
                    "market_coverage": ["global"],
                    "certifications": [],
                    "test_reports": [],
                }

        except Exception as e:
            logger.error(f"Failed to get product compliance data: {e}")
            return {}

    def _get_applicable_regulations(
        self,
        product_info: Dict[str, Any],
        regulation_ids: List[str] = None,
        market: str = None,
    ) -> List[Dict[str, Any]]:
        """Get applicable regulations for product"""
        applicable = []

        for regulation in self.regulations:
            # Filter by regulation IDs if specified
            if regulation_ids and regulation["regulation_id"] not in regulation_ids:
                continue

            # Filter by market if specified
            if market and "applicability" in regulation:
                market_related = any(
                    market.lower() in app.lower() for app in regulation["applicability"]
                )
                if not market_related:
                    continue

            # Check if regulation applies to product type
            if self._regulation_applies_to_product(regulation, product_info):
                applicable.append(regulation)

        return applicable

    def _regulation_applies_to_product(
        self, regulation: Dict[str, Any], product_info: Dict[str, Any]
    ) -> bool:
        """Check if regulation applies to product"""
        product_type = product_info.get("product_type", "").lower()
        materials = product_info.get("materials", [])

        # Check applicability based on regulation type
        reg_type = regulation.get("type", "")
        applicability = regulation.get("applicability", [])

        # Simple matching logic - in production would be more sophisticated
        if "sustainable_sourcing" in applicability and "paper" in product_type:
            return True

        if "chemical" in reg_type and any("chemical" in m.lower() for m in materials):
            return True

        if "safety" in reg_type and product_info.get("requires_safety_cert", True):
            return True

        # Default: apply if no specific exclusions
        return True

    async def _check_single_regulation(
        self, regulation: Dict[str, Any], product_info: Dict[str, Any]
    ) -> Tuple[bool, Dict[str, Any]]:
        """Check compliance with a single regulation"""
        requirements = regulation.get("requirements", [])
        product_certs = product_info.get("certifications", [])
        test_reports = product_info.get("test_reports", [])

        requirements_met = []
        requirements_missing = []
        evidence = []

        for requirement in requirements:
            # Check if requirement is met
            is_met, req_evidence = await self._check_requirement(
                requirement, product_certs, test_reports, product_info
            )

            if is_met:
                requirements_met.append(requirement)
                evidence.extend(req_evidence)
            else:
                requirements_missing.append(requirement)

        # Check certification expiry if applicable
        expiry_date = None
        days_until_expiry = None

        if regulation.get("validity_period", 0) > 0:
            cert_expiry = await self._get_certification_expiry(
                regulation["regulation_id"], product_info
            )
            if cert_expiry:
                expiry_date = cert_expiry["expiry_date"]
                days_until_expiry = cert_expiry["days_until_expiry"]

                if days_until_expiry <= 0:
                    requirements_missing.append(
                        f"Certification expired on {expiry_date}"
                    )
                elif days_until_expiry < 30:
                    requirements_missing.append(
                        f"Certification expiring soon ({days_until_expiry} days)"
                    )

        is_compliant = len(requirements_missing) == 0

        return is_compliant, {
            "requirements_met": requirements_met,
            "requirements_missing": requirements_missing,
            "evidence": evidence,
            "expiry_date": expiry_date,
            "days_until_expiry": days_until_expiry,
        }

    async def _get_certification_expiry(
        self, regulation_id: str, product_info: Dict[str, Any]
    ) -> Dict[str, Any]:
        """Get certification expiry date for a regulation"""
        # Query database for certification expiry
        query = """
        SELECT expiry_date
        FROM product_certifications
        WHERE product_id = :product_id
        AND regulation_id = :regulation_id
        ORDER BY expiry_date DESC
        LIMIT 1
        """

        results = await self.db_tools.execute_query(
            query,
            {
                "product_id": product_info["product_id"],
                "regulation_id": regulation_id,
            },
        )

        if results:
            expiry_date = results[0]["expiry_date"]
            days_until_expiry = (expiry_date - datetime.now().date()).days

            return {
                "expiry_date": expiry_date.isoformat(),
                "days_until_expiry": days_until_expiry,
            }

        return {}

    async def _check_requirement(
        self,
        requirement: str,
        product_certs: List[str],
        test_reports: List[str],
        product_info: Dict[str, Any],
    ) -> Tuple[bool, List[str]]:
        """Check if a specific requirement is met"""
        requirement_lower = requirement.lower()
        evidence = []

        # Check for certification requirements
        if any(
            cert_term in requirement_lower
            for cert_term in ["certification", "certificate", "certified"]
        ):
            # Look for matching certification
            for cert in product_certs:
                if self._certification_matches_requirement(cert, requirement):
                    evidence.append(f"Certification: {cert}")
                    return True, evidence

        # Check for test report requirements
        if any(
            test_term in requirement_lower
            for test_term in ["test", "report", "analysis"]
        ):
            for report in test_reports:
                if self._report_matches_requirement(report, requirement):
                    evidence.append(f"Test report: {report}")
                    return True, evidence

        # Check for documentation requirements
        if any(
            doc_term in requirement_lower
            for doc_term in ["documentation", "record", "data sheet"]
        ):
            docs_available = product_info.get("documentation_available", False)
            if docs_available:
                evidence.append("Documentation available")
                return True, evidence

        # Default: requirement not met
        return False, []

    async def _certification_matches_requirement(
        self, cert: str, requirement: str
    ) -> bool:
        """Check if a certification matches a requirement"""
        # Simple matching logic - in production would be more sophisticated
        cert_lower = cert.lower()
        requirement_keywords = re.findall(r"\b\w+\b", requirement.lower())

        for keyword in requirement_keywords:
            if keyword in cert_lower:
                return True

        return False

    async def _report_matches_requirement(self, report: str, requirement: str) -> bool:
        """Check if a test report matches a requirement"""
        # Simple matching logic - in production would be more sophisticated
        requirement_keywords = re.findall(r"\b\w+\b", requirement.lower())
        report_lower = report.lower()

        for keyword in requirement_keywords:
            if keyword in report_lower:
                return True

        return False

    async def _validate_certification(
        self,
        certificate_id: str = None,
        certificate_type: str = None,
        supplier_id: str = None,
        **kwargs,
    ) -> Dict[str, Any]:
        """Validate certification"""
        try:
            # Get certificate data
            certificate_data = await self.compliance_repo.get_certificate(
                certificate_id, certificate_type, supplier_id
            )

            if not certificate_data:
                return {
                    "success": False,
                    "error": "Certificate not found",
                    "valid": False,
                }

            # Check validity
            is_valid, validation_details = await self._validate_certificate_data(
                certificate_data
            )

            return {
                "success": True,
                "certificate_id": certificate_data.get("certificate_id"),
                "certificate_type": certificate_data.get("type"),
                "issuing_authority": certificate_data.get("issuing_authority"),
                "issue_date": certificate_data.get("issue_date"),
                "expiry_date": certificate_data.get("expiry_date"),
                "valid": is_valid,
                "validation_details": validation_details,
                "days_until_expiry": validation_details.get("days_until_expiry"),
                "recommendations": validation_details.get("recommendations", []),
            }

        except Exception as e:
            logger.error(f"Failed to validate certification: {e}")
            return {"success": False, "error": str(e), "valid": False}

    async def _validate_certificate_data(
        self, certificate_data: Dict[str, Any]
    ) -> Tuple[bool, Dict[str, Any]]:
        """Validate certificate data"""
        validation_details = {
            "checks_passed": [],
            "checks_failed": [],
            "warnings": [],
            "recommendations": [],
        }

        # Check expiry
        expiry_date = certificate_data.get("expiry_date")
        if expiry_date:
            expiry_datetime = datetime.fromisoformat(expiry_date)
            days_until_expiry = (expiry_datetime - datetime.now()).days

            if days_until_expiry <= 0:
                validation_details["checks_failed"].append("Certificate has expired")
                validation_details["days_until_expiry"] = days_until_expiry
                return False, validation_details
            elif days_until_expiry < 30:
                validation_details["warnings"].append(
                    f"Certificate expiring soon ({days_until_expiry} days)"
                )
                validation_details["recommendations"].append(
                    "Renew certificate before expiration"
                )
            else:
                validation_details["checks_passed"].append(
                    f"Certificate valid for {days_until_expiry} more days"
                )

            validation_details["days_until_expiry"] = days_until_expiry

        # Check issuing authority
        issuing_authority = certificate_data.get("issuing_authority", "").lower()
        recognized_authorities = ["fsc", "sfi", "iso", "ul", "tuv"]

        if not any(auth in issuing_authority for auth in recognized_authorities):
            validation_details["warnings"].append(
                f"Issuing authority '{certificate_data.get('issuing_authority')}' not recognized"
            )
        else:
            validation_details["checks_passed"].append("Issuing authority recognized")

        # Check certificate number format
        cert_id = certificate_data.get("certificate_id", "")
        if not re.match(r"^[A-Z]{2,4}-\d{4,10}$", cert_id):
            validation_details["warnings"].append(
                "Certificate ID format may be invalid"
            )
        else:
            validation_details["checks_passed"].append("Certificate ID format valid")

        # Verify with issuing authority (simulated)
        verification_result = await self._verify_with_authority(certificate_data)
        if verification_result.get("verified"):
            validation_details["checks_passed"].append(
                "Verified with issuing authority"
            )
        else:
            validation_details["checks_failed"].append(
                "Could not verify with issuing authority"
            )

        is_valid = len(
            validation_details["checks_failed"]
        ) == 0 and verification_result.get("verified", False)

        return is_valid, validation_details

    async def _conduct_compliance_audit(
        self,
        audit_target: str,  # product, supplier, process
        target_id: str,
        audit_scope: List[str] = None,
        **kwargs,
    ) -> Dict[str, Any]:
        """Conduct compliance audit"""
        try:
            audit_id = f"AUDIT{datetime.now().strftime('%Y%m%d%H%M%S')}"

            # Get audit criteria based on target
            audit_criteria = await self._get_audit_criteria(audit_target, audit_scope)

            # Gather evidence and conduct checks
            audit_results = []
            for criterion in audit_criteria:
                result = await self._check_audit_criterion(
                    criterion, audit_target, target_id
                )
                audit_results.append(result)

            # Calculate audit score
            passed_criteria = [r for r in audit_results if r.get("passed", False)]
            audit_score = (len(passed_criteria) / len(audit_results)) * 100

            # Determine audit outcome
            outcome = self._determine_audit_outcome(audit_score)

            # Generate findings
            findings = self._generate_audit_findings(audit_results)

            # Create audit report
            audit_report = await self._generate_audit_report(
                audit_id, audit_target, target_id, audit_results, findings, outcome
            )

            return {
                "success": True,
                "audit_id": audit_id,
                "audit_target": audit_target,
                "target_id": target_id,
                "audit_score": audit_score,
                "outcome": outcome,
                "criteria_checked": len(audit_results),
                "criteria_passed": len(passed_criteria),
                "criteria_failed": len(audit_results) - len(passed_criteria),
                "findings": findings,
                "recommendations": self._generate_audit_recommendations(findings),
                "next_audit_due": self._calculate_next_audit_date(outcome),
                "report": audit_report,
            }

        except Exception as e:
            logger.error(f"Failed to conduct compliance audit: {e}")
            return {"success": False, "error": str(e)}

    async def _check_audit_criterion(
        self, criterion: Dict[str, Any], audit_target: str, target_id: str
    ) -> Dict[str, Any]:
        """Check a single audit criterion"""
        # Simulated check logic
        passed = random.choice([True, False])
        description = criterion.get("description", "No description provided")
        severity = criterion.get("severity", "medium")

        return {
            "criterion": criterion.get("name", "Unnamed Criterion"),
            "description": description,
            "passed": passed,
            "severity": severity,
        }

    async def _determine_audit_outcome(self, audit_score: float) -> str:
        """Determine audit outcome based on score"""
        if audit_score >= 90:
            return "pass"
        elif audit_score >= 75:
            return "conditional pass"
        else:
            return "fail"

    async def _verify_with_authority(
        self, certificate_data: Dict[str, Any]
    ) -> Dict[str, Any]:
        """Simulate verification with issuing authority"""
        # TODO: In production, implement actual verification logic (API calls, etc.)
        await asyncio.sleep(1)  # Simulate network delay
        # Randomly simulate verification
        verified = random.choice([True, False])
        return {"verified": verified}

    async def _generate_audit_report(
        self,
        audit_id: str,
        audit_target: str,
        target_id: str,
        audit_results: List[Dict[str, Any]],
        findings: List[Dict[str, Any]],
        outcome: str,
    ) -> Dict[str, Any]:
        """Generate audit report"""
        report = {
            "audit_id": audit_id,
            "audit_target": audit_target,
            "target_id": target_id,
            "date": datetime.now().isoformat(),
            "results": audit_results,
            "findings": findings,
            "outcome": outcome,
        }
        return report

    async def _generate_audit_findings(
        self, audit_results: List[Dict[str, Any]]
    ) -> List[Dict[str, Any]]:
        """Generate audit findings"""
        findings = []
        for result in audit_results:
            if not result.get("passed", False):
                findings.append(
                    {
                        "criterion": result.get("criterion"),
                        "description": result.get("description"),
                        "severity": result.get("severity", "medium"),
                    }
                )
        return findings

    async def _assess_risk(
        self, risk_area: str, context: Dict[str, Any] = None, **kwargs
    ) -> Dict[str, Any]:
        """Assess compliance risks"""
        try:
            # Get risk factors for the area
            risk_factors = await self._get_risk_factors(risk_area, context)

            # Assess each risk factor
            risk_assessments = []
            total_risk_score = 0

            for factor in risk_factors:
                assessment = await self._assess_risk_factor(factor, context)
                risk_assessments.append(assessment)
                total_risk_score += assessment.get("risk_score", 0)

            # Calculate overall risk
            avg_risk_score = total_risk_score / len(risk_factors) if risk_factors else 0
            risk_level = self._determine_risk_level(avg_risk_score)

            # Generate mitigation strategies
            mitigation_strategies = await self._generate_mitigation_strategies(
                risk_assessments, risk_level
            )

            return {
                "success": True,
                "risk_area": risk_area,
                "risk_level": risk_level,
                "overall_risk_score": avg_risk_score,
                "risk_factors_assessed": len(risk_factors),
                "risk_assessments": risk_assessments,
                "high_risk_factors": [
                    r for r in risk_assessments if r.get("risk_level") == "high"
                ],
                "mitigation_strategies": mitigation_strategies,
                "monitoring_recommendations": self._get_risk_monitoring_recommendations(
                    risk_level
                ),
            }

        except Exception as e:
            logger.error(f"Failed to assess risk: {e}")
            return {"success": False, "error": str(e)}

    async def _generate_documentation_recommendations(
        self,
        structure_issues: List[str],
        missing_fields: List[str],
        content_issues: List[str],
        signature_issues: List[str],
    ) -> List[str]:
        """Generate recommendations for documentation"""
        recommendations = []
        if structure_issues:
            recommendations.append("Fix structure issues")
        if missing_fields:
            recommendations.append("Add missing fields")
        if content_issues:
            recommendations.append("Fix content issues")
        if signature_issues:
            recommendations.append("Fix signature issues")
        return recommendations

    async def _generate_audit_recommendations(
        self, findings: List[Dict[str, Any]]
    ) -> List[str]:
        """Generate recommendations for audit findings"""
        recommendations = []
        for finding in findings:
            if not finding.get("passed", False):
                recommendations.append(f"Address: {finding.get('description', '')}")
        return recommendations

    async def _calculate_next_audit_date(self, outcome: str) -> str:
        """Calculate next audit date based on outcome"""
        if outcome == "pass":
            next_audit = datetime.now() + timedelta(days=365)
        elif outcome == "conditional pass":
            next_audit = datetime.now() + timedelta(days=180)
        else:
            next_audit = datetime.now() + timedelta(days=90)
        return next_audit.date().isoformat()

    async def _get_risk_monitoring_recommendations(self, risk_level: str) -> List[str]:
        """Get risk monitoring recommendations based on risk level"""
        recommendations = []
        if risk_level == "high":
            recommendations.append("Increase monitoring frequency to monthly")
        elif risk_level == "medium":
            recommendations.append("Monitor quarterly")
        else:
            recommendations.append("Monitor bi-annually")
        return recommendations

    async def _determine_risk_level(self, risk_score: float) -> str:
        """Determine risk level based on risk score"""
        if risk_score >= 75:
            return "high"
        elif risk_score >= 40:
            return "medium"
        else:
            return "low"

    async def _get_risk_factors(
        self, risk_area: str, context: Dict[str, Any]
    ) -> List[Dict[str, Any]]:
        """Get risk factors for a given risk area"""
        # Simulated risk factors - in production, fetch from database or config
        risk_factors = {
            "supply_chain": [
                {"id": "RF1", "description": "Supplier reliability"},
                {"id": "RF2", "description": "Geopolitical risks"},
                {"id": "RF3", "description": "Logistics disruptions"},
            ],
            "regulatory": [
                {"id": "RF4", "description": "Changing regulations"},
                {"id": "RF5", "description": "Compliance history"},
            ],
        }
        return risk_factors.get(risk_area, [])

    async def _generate_mitigation_strategies(
        self, risk_assessments: List[Dict[str, Any]], risk_level: str
    ) -> List[str]:
        """Generate mitigation strategies based on risk assessments and risk level"""
        strategies = []
        for assessment in risk_assessments:
            if assessment.get("risk_level") == risk_level:
                strategies.append(
                    f"Mitigate risk in {assessment.get('description', '')}"
                )
        return strategies

    async def _assess_risk_factor(
        self, risk_factor: Dict[str, Any], context: Dict[str, Any]
    ) -> Dict[str, Any]:
        """Assess a risk factor"""
        # TODO: Simulated assessment - in production, use AI or other methods
        risk_score = random.randint(1, 100)
        risk_level = self._determine_risk_level(risk_score)
        return {
            "id": risk_factor.get("id"),
            "description": risk_factor.get("description"),
            "risk_score": risk_score,
            "risk_level": risk_level,
        }

    async def _get_audit_criteria(
        self, audit_target: str, audit_scope: List[str] = None
    ) -> List[Dict[str, Any]]:
        """Get audit criteria for a given target"""
        # Simulated audit criteria - in production, fetch from database or config
        criteria = {
            "product": [
                {"id": "AC1", "description": "Product meets safety standards"},
                {"id": "AC2", "description": "Product has valid certifications"},
            ],
            "supplier": [
                {"id": "AC3", "description": "Supplier compliance with labor laws"},
                {"id": "AC4", "description": "Supplier environmental practices"},
            ],
            "process": [
                {
                    "id": "AC5",
                    "description": "Process follows quality control procedures",
                },
                {"id": "AC6", "description": "Process documentation is complete"},
            ],
        }
        return criteria.get(audit_target, [])

    async def _verify_documentation(
        self,
        document_type: str,
        document_data: Dict[str, Any],
        requirements: List[str] = None,
        **kwargs,
    ) -> Dict[str, Any]:
        """Verify compliance documentation"""
        try:
            # Validate document structure
            structure_valid, structure_issues = await self._validate_document_structure(
                document_type, document_data
            )

            # Check required fields
            fields_valid, missing_fields = await self._check_required_fields(
                document_type, document_data, requirements
            )

            # Validate content
            content_valid, content_issues = await self._validate_document_content(
                document_type, document_data
            )

            # Check signatures and dates
            signatures_valid, signature_issues = await self._validate_signatures_dates(
                document_data
            )

            # Overall validation
            is_valid = all(
                [structure_valid, fields_valid, content_valid, signatures_valid]
            )

            return {
                "success": True,
                "document_type": document_type,
                "valid": is_valid,
                "validation_details": {
                    "structure_valid": structure_valid,
                    "structure_issues": structure_issues,
                    "fields_valid": fields_valid,
                    "missing_fields": missing_fields,
                    "content_valid": content_valid,
                    "content_issues": content_issues,
                    "signatures_valid": signatures_valid,
                    "signature_issues": signature_issues,
                },
                "recommendations": await self._generate_documentation_recommendations(
                    structure_issues, missing_fields, content_issues, signature_issues
                ),
            }

        except Exception as e:
            logger.error(f"Failed to verify documentation: {e}")
            return {"success": False, "error": str(e)}

    async def _validate_document_structure(
        self, document_type: str, document_data: Dict[str, Any]
    ) -> Tuple[bool, List[str]]:
        """Validate document structure"""
        valid = True
        issues = []

        # Check for required fields
        required_fields = self._get_document_required_fields(document_type)
        for field in required_fields:
            if field not in document_data:
                valid = False
                issues.append(f"Missing required field: {field}")

        # Check for unknown fields
        all_fields = self._get_all_document_fields()
        for field in document_data:
            if field not in all_fields:
                valid = False
                issues.append(f"Unknown field: {field}")

        return valid, issues

    async def _get_all_document_fields(self) -> List[str]:
        """Get all possible document fields"""
        return [
            "certificate_id",
            "issuing_authority",
            "issue_date",
            "expiry_date",
            "signature",
            "report_id",
            "test_type",
            "date",
            "results",
            "declaration_id",
            "declarant_name",
            "details",
        ]

    async def _check_required_fields(
        self,
        document_type: str,
        document_data: Dict[str, Any],
        requirements: List[str] = None,
    ) -> Tuple[bool, List[str]]:
        """Check required fields in document"""
        valid = True
        missing_fields = []

        required_fields = requirements or self._get_document_required_fields(
            document_type
        )

        for field in required_fields:
            if field not in document_data or not document_data[field]:
                valid = False
                missing_fields.append(field)

        return valid, missing_fields

    async def _get_document_required_fields(self, document_type: str) -> List[str]:
        """Get required fields for a given document type"""
        document_requirements = {
            "safety_certificate": [
                "certificate_id",
                "issuing_authority",
                "issue_date",
                "expiry_date",
                "signature",
            ],
            "test_report": ["report_id", "test_type", "date", "results", "signature"],
            "compliance_declaration": [
                "declaration_id",
                "declarant_name",
                "date",
                "details",
                "signature",
            ],
        }
        return document_requirements.get(document_type, [])

    async def _validate_document_content(
        self, document_type: str, document_data: Dict[str, Any]
    ) -> Tuple[bool, List[str]]:
        """Validate document content"""
        valid = True
        issues = []

        # Simple content checks (to be expanded)
        if "date" in document_data:
            try:
                datetime.fromisoformat(document_data["date"])
            except ValueError:
                valid = False
                issues.append("Invalid date format")

        if "amount" in document_data:
            if not isinstance(document_data["amount"], (int, float)):
                valid = False
                issues.append("Amount must be a number")

        return valid, issues

    async def _validate_signatures_dates(
        self, document_data: Dict[str, Any]
    ) -> Tuple[bool, List[str]]:
        """Validate signatures and dates in document"""
        valid = True
        issues = []

        # Check for signature
        if "signature" not in document_data or not document_data["signature"]:
            valid = False
            issues.append("Missing signature")

        # Check for date
        if "date" not in document_data or not document_data["date"]:
            valid = False
            issues.append("Missing date")

        return valid, issues

    async def _generate_documentation_recommendations(
        self,
        structure_issues: List[str],
        missing_fields: List[str],
        content_issues: List[str],
        signature_issues: List[str],
    ) -> List[str]:
        """Generate documentation recommendations"""
        recommendations = []

        if structure_issues:
            recommendations.append("Revise document structure to meet required format.")

        if missing_fields:
            recommendations.append(
                f"Include missing fields: {', '.join(missing_fields)}."
            )

        if content_issues:
            recommendations.append(
                "Correct content issues to ensure accuracy and completeness."
            )

        if signature_issues:
            recommendations.append(
                "Ensure all required signatures and dates are present and valid."
            )

        if not recommendations:
            recommendations.append("Documentation meets all compliance requirements.")

        return recommendations

    async def _generate_compliance_response(
        self, compliance_result: Dict[str, Any], request_data: Dict[str, Any]
    ) -> Dict[str, Any]:
        """Generate intelligent, context-aware compliance response using LLM"""

        prompt = f"""
        As a senior compliance officer, analyze this compliance check and provide a professional response.

        Request Details:
        - Categories: {request_data.get('categories', [])}
        - Urgency: {request_data.get('urgency', 'medium')}
        - Original Content: "{request_data.get('original_content', '')}"

        Compliance Results:
        - Overall Status: {'COMPLIANT' if compliance_result['is_compliant'] else 'NON-COMPLIANT'}
        - Risk Score: {compliance_result['risk_score']}/100
        - Total Violations: {len(compliance_result['violations'])}
        - Summary: {compliance_result['summary']['status_message']}

        Violations Found:
        {json.dumps(compliance_result['violations'], indent=2) if compliance_result['violations'] else 'None'}

        Recommendations:
        {json.dumps(compliance_result['recommendations'], indent=2)}

        Provide a professional response that:
        1. Clearly states the compliance status
        2. Explains any critical issues requiring immediate attention
        3. Provides specific, actionable next steps
        4. Mentions relevant regulations when applicable
        5. Uses appropriate tone based on urgency level
        6. Offers to help with implementation

        Response format: Professional, clear, actionable guidance.
        """

        try:
            llm_response = await self.llm_client.generate_response(
                prompt=prompt, max_tokens=800, temperature=0.1
            )

            return {
                "message": llm_response,
                "status": compliance_result["summary"]["status"],
                "violations": compliance_result["violations"],
                "recommendations": compliance_result["recommendations"],
                "risk_score": compliance_result["risk_score"],
            }

        except Exception as e:
            logger.error(f"LLM response generation failed: {e}")
            return self._generate_fallback_response(compliance_result)

    def _generate_fallback_response(
        self, compliance_result: Dict[str, Any]
    ) -> Dict[str, Any]:
        """Generate fallback response without LLM"""

        summary = compliance_result["summary"]
        violations = compliance_result["violations"]
        recommendations = compliance_result["recommendations"]

        if compliance_result["is_compliant"]:
            message = "✅ **COMPLIANCE VERIFIED**\\n\\n"
            message += "All regulatory requirements are currently met. "
            message += f"Risk score: {compliance_result['risk_score']}/100.\\n\\n"

            if recommendations.get("process_improvements"):
                message += "**Recommendations for continuous improvement:**\\n"
                for rec in recommendations["process_improvements"][:3]:
                    message += f"• {rec['action']}\\n"
        else:
            message = "⚠️ **COMPLIANCE ISSUES DETECTED**\\n\\n"
            message += f"{summary['status_message']}\\n\\n"
            message += f"**Risk Score:** {compliance_result['risk_score']}/100\\n\\n"

            if recommendations.get("immediate_actions"):
                message += "**IMMEDIATE ACTIONS REQUIRED:**\\n"
                for action in recommendations["immediate_actions"][:3]:
                    message += (
                        f"• {action['action']} (Priority: {action['priority']})\\n"
                    )

            message += "\\nPlease address these issues promptly to ensure regulatory compliance."

        return {
            "message": message,
            "status": summary["status"],
            "violations": violations,
            "recommendations": recommendations,
            "risk_score": compliance_result["risk_score"],
        }

    async def _store_compliance_check(
        self,
        request_data: Dict[str, Any],
        violations: List[ComplianceViolation],
        risk_score: float,
    ) -> None:
        """Store compliance check for audit trail"""

        try:
            audit_record = {
                "timestamp": datetime.now().isoformat(),
                "request_categories": request_data.get("categories", []),
                "urgency": request_data.get("urgency", "medium"),
                "violations_count": len(violations),
                "risk_score": risk_score,
                "violations_summary": [
                    {
                        "rule_id": v.rule_id,
                        "severity": v.severity,
                        "regulation": v.regulation,
                    }
                    for v in violations
                ],
                "agent_id": self.agent_id,
            }

            # Store in compliance history
            self.violation_history.append(audit_record)

            # Keep only last 1000 records
            if len(self.violation_history) > 1000:
                self.violation_history = self.violation_history[-1000:]

            logger.info(
                f"Compliance check recorded: {len(violations)} violations, risk score {risk_score}"
            )

        except Exception as e:
            logger.error(f"Failed to store compliance check: {e}")

    async def process(
        self, message: Message, context: Dict[str, Any] = None
    ) -> Message:
        """Process compliance-related inquiries"""
        # Add compliance-specific context
        compliance_context = {
            **(context or {}),
            "agent_type": "compliance",
            "regulations_covered": [r["name"] for r in self.regulations],
        }

        return await super().process(message, compliance_context)


# Backward compatibility alias
ComplianceAgent = IntelligentComplianceAgent
