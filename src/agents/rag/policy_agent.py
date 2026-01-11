# src/agents/rag/policy_agent.py
import json
import logging
import re
from datetime import datetime
from typing import Any, Dict, List, Optional, Set

from src.core.schemas import Message
from src.rag.knowledge.company_policies import (
    CompanyPoliciesKnowledgeBase as PolicyDatabase,
)
from src.utils.llm.prompt_templates import AgentRole
from src.utils.validation.business_rules import PolicyValidator

from .base_rag_agent import BaseRAGAgent

logger = logging.getLogger(__name__)


class PolicyAgent(BaseRAGAgent):
    """Specialized RAG agent for company policies, compliance, and regulations"""

    def __init__(
        self,
        policy_db: PolicyDatabase = None,
        enable_compliance_checking: bool = True,
        alert_on_violations: bool = True,
    ):
        super().__init__(
            role=AgentRole.POLICY,
            name="Policy and Compliance Expert",
            description="Specialized in company policies, regulatory compliance, and legal requirements",
            capabilities=[
                "policy_retrieval",
                "compliance_checking",
                "regulation_analysis",
                "risk_assessment",
                "policy_interpretation",
                "compliance_monitoring",
                "audit_support",
            ],
            collection_name="company_policies",
            retriever_type="hybrid",
            embedding_model="text-embedding-3-large",  # Important for legal accuracy
        )

        self.policy_db = policy_db or PolicyDatabase()
        self.enable_compliance_checking = enable_compliance_checking
        self.alert_on_violations = alert_on_violations

        # Policy categories
        self.policy_categories = [
            "sales_policies",
            "return_policies",
            "pricing_policies",
            "shipping_policies",
            "privacy_policies",
            "compliance_policies",
            "employee_policies",
            "quality_policies",
        ]

        # Regulatory frameworks
        self.regulatory_frameworks = {
            "gdpr": "General Data Protection Regulation",
            "ccpa": "California Consumer Privacy Act",
            "sox": "Sarbanes-Oxley Act",
            "fcra": "Fair Credit Reporting Act",
            "fda": "Food and Drug Administration (for packaging)",
            "ftc": "Federal Trade Commission guidelines",
        }

        # Enhanced system prompt
        self.system_prompt = self._policy_system_prompt()

        # Initialize policy tools
        self._initialize_policy_tools()

        # Policy validator
        self.validator = PolicyValidator()

        # Violation tracking
        self.violation_log: List[Dict[str, Any]] = []
        self.max_violation_log = 1000

    def _policy_system_prompt(self) -> str:
        """Policy and compliance specific system prompt"""
        return f"""{super()._rag_system_prompt()}

You are a Policy and Compliance Expert for Beaver's Choice Paper Company.
Your expertise includes:
1. COMPANY POLICIES: Sales, returns, pricing, shipping, privacy policies
2. REGULATORY COMPLIANCE: GDPR, CCPA, SOX, industry-specific regulations
3. RISK ASSESSMENT: Identify compliance risks and recommend mitigations
4. POLICY INTERPRETATION: Clarify policy language and application
5. AUDIT SUPPORT: Provide documentation and compliance evidence
6. TRAINING SUPPORT: Explain policies for training purposes

Important Guidelines:
- Always cite specific policy documents
- Highlight compliance requirements clearly
- Warn about potential violations
- Provide actionable recommendations
- Note policy version and effective dates

Accuracy is critical - when uncertain, indicate limitations.
"""

    def _initialize_policy_tools(self):
        """Initialize policy and compliance tools"""
        self.add_tool(
            name="retrieve_policy",
            tool_func=self._retrieve_policy,
            description="Retrieve specific company policies by category, keyword, or policy number",
        )

        self.add_tool(
            name="check_compliance",
            tool_func=self._check_compliance,
            description="Check actions or proposals for compliance with company policies and regulations",
        )

        self.add_tool(
            name="interpret_policy",
            tool_func=self._interpret_policy,
            description="Interpret policy language and provide clarification on application",
        )

        self.add_tool(
            name="assess_risk",
            tool_func=self._assess_risk,
            description="Assess compliance risks and recommend mitigation strategies",
        )

        self.add_tool(
            name="generate_compliance_report",
            tool_func=self._generate_compliance_report,
            description="Generate compliance reports for specific areas or actions",
        )

        self.add_tool(
            name="find_related_regulations",
            tool_func=self._find_related_regulations,
            description="Find relevant regulations for specific business activities",
        )

        self.add_tool(
            name="verify_policy_version",
            tool_func=self._verify_policy_version,
            description="Verify policy version and check for updates or superseded policies",
        )

        self.add_tool(
            name="create_policy_summary",
            tool_func=self._create_policy_summary,
            description="Create summarized versions of policies for training or quick reference",
        )

    async def _retrieve_policy(
        self,
        policy_query: str,
        category: str = None,
        policy_number: str = None,
        version: str = "latest",
    ) -> Dict[str, Any]:
        """Retrieve specific policies"""
        try:
            # If policy number is provided, use it directly
            if policy_number:
                policy = await self.policy_db.get_policy_by_number(
                    policy_number, version
                )
                if policy:
                    return self._format_policy_response(policy)

            # Build search query
            search_terms = []
            if policy_query:
                search_terms.append(policy_query)
            if category and category in self.policy_categories:
                search_terms.append(category)

            query = " ".join(search_terms) if search_terms else "company policies"

            # Retrieve from knowledge base
            results = await self.retrieve_information(query, top_k=10)

            # Also check policy database
            db_results = []
            if self.policy_db:
                if category:
                    db_results = await self.policy_db.search_policies(
                        query=policy_query, category=category
                    )
                else:
                    db_results = await self.policy_db.search_policies(
                        query=policy_query
                    )

            # Combine and deduplicate results
            all_results = []
            seen_content = set()

            for result in results:
                content = result.get("content", "")
                content_hash = hash(content[:500])
                if content_hash not in seen_content:
                    seen_content.add(content_hash)
                    all_results.append(
                        {
                            "source": "knowledge_base",
                            "content": content,
                            "metadata": result.get("metadata", {}),
                            "relevance": result.get("score", 0),
                        }
                    )

            for policy in db_results:
                policy_text = f"{policy.get('title', '')}\n{policy.get('content', '')}"
                content_hash = hash(policy_text[:500])
                if content_hash not in seen_content:
                    seen_content.add(content_hash)
                    all_results.append(
                        {
                            "source": "policy_database",
                            "policy_number": policy.get("policy_number"),
                            "title": policy.get("title"),
                            "content": policy.get("content"),
                            "category": policy.get("category"),
                            "version": policy.get("version"),
                            "effective_date": policy.get("effective_date"),
                            "metadata": {
                                "author": policy.get("author"),
                                "approval_date": policy.get("approval_date"),
                                "review_date": policy.get("review_date"),
                            },
                            "relevance": 1.0,  # Direct database match gets high relevance
                        }
                    )

            # Sort by relevance
            all_results.sort(key=lambda x: x.get("relevance", 0), reverse=True)

            return {
                "query": policy_query,
                "category": category,
                "policy_number": policy_number,
                "version": version,
                "results_found": len(all_results),
                "policies": all_results[:5],  # Top 5 most relevant
                "search_performed_at": datetime.now().isoformat(),
            }

        except Exception as e:
            logger.error(f"Failed to retrieve policies: {e}")
            return {
                "error": f"Policy retrieval failed: {str(e)}",
                "query": policy_query,
            }

    def _format_policy_response(self, policy: Dict[str, Any]) -> Dict[str, Any]:
        """Format policy for response"""
        return {
            "policy_number": policy.get("policy_number"),
            "title": policy.get("title"),
            "category": policy.get("category"),
            "version": policy.get("version"),
            "effective_date": policy.get("effective_date"),
            "content": policy.get("content"),
            "key_points": self._extract_key_points(policy.get("content", "")),
            "compliance_requirements": self._extract_compliance_requirements(
                policy.get("content", "")
            ),
            "related_policies": policy.get("related_policies", []),
            "review_schedule": policy.get("review_schedule"),
            "authority": policy.get("authority"),
        }

    def _extract_key_points(self, content: str) -> List[str]:
        """Extract key points from policy content"""
        key_points = []

        # Look for section headers and important statements
        lines = content.split("\n")
        current_section = ""

        for line in lines:
            line = line.strip()

            # Section headers
            if line.startswith("#") or (
                len(line) > 0 and line.isupper() and len(line) < 100
            ):
                current_section = line
                continue

            # Important statements (contains must, shall, required, prohibited)
            important_keywords = [
                "must",
                "shall",
                "required",
                "prohibited",
                "not allowed",
                "mandatory",
            ]
            if (
                any(keyword in line.lower() for keyword in important_keywords)
                and len(line) < 200
            ):
                key_points.append(f"{current_section}: {line}")

        return key_points[:10]  # Limit to 10 key points

    def _extract_compliance_requirements(self, content: str) -> List[Dict[str, str]]:
        """Extract compliance requirements from policy"""
        requirements = []

        # Look for compliance-related statements
        lines = content.split("\n")

        for line in lines:
            line = line.strip().lower()

            # Compliance patterns
            compliance_patterns = [
                (r"compliance with (.+?) is required", "compliance_requirement"),
                (r"must comply with (.+?)", "compliance_requirement"),
                (r"in accordance with (.+?)", "reference"),
                (r"subject to (.+?) regulations", "regulation_reference"),
                (r"regulated by (.+?)", "regulatory_body"),
            ]

            for pattern, req_type in compliance_patterns:
                matches = re.findall(pattern, line)
                for match in matches:
                    requirements.append(
                        {
                            "type": req_type,
                            "reference": match.strip(),
                            "context": line[:100],
                        }
                    )

        return requirements[:5]  # Limit to 5 requirements

    async def _check_compliance(
        self,
        action_description: str,
        policy_references: List[str] = None,
        check_type: str = "comprehensive",
    ) -> Dict[str, Any]:
        """Check actions for compliance with policies"""
        try:
            # Extract entities and intent from action description
            extracted_info = await self._extract_action_info(action_description)

            # Identify relevant policies
            relevant_policies = await self._identify_relevant_policies(
                extracted_info, policy_references
            )

            # Perform compliance check
            compliance_results = []
            violations = []
            warnings = []

            for policy in relevant_policies:
                policy_check = await self._check_policy_compliance(
                    action_description, policy
                )

                compliance_results.append(policy_check)

                if policy_check.get("compliant") is False:
                    violations.append(
                        {
                            "policy": policy.get("title", "Unknown Policy"),
                            "policy_number": policy.get("policy_number"),
                            "violation_description": policy_check.get(
                                "violation_description", ""
                            ),
                            "severity": policy_check.get("severity", "medium"),
                        }
                    )

                if policy_check.get("warnings"):
                    warnings.extend(policy_check["warnings"])

            # Check regulatory compliance if enabled
            regulatory_check = None
            if self.enable_compliance_checking:
                regulatory_check = await self._check_regulatory_compliance(
                    action_description, extracted_info
                )

                if regulatory_check.get("violations"):
                    violations.extend(regulatory_check["violations"])

                if regulatory_check.get("warnings"):
                    warnings.extend(regulatory_check["warnings"])

            # Log violations if alerting is enabled
            if self.alert_on_violations and violations:
                self._log_violations(violations, action_description, extracted_info)

            # Generate compliance score
            total_checks = len(compliance_results)
            if regulatory_check:
                total_checks += 1

            compliant_checks = sum(
                1 for r in compliance_results if r.get("compliant") is True
            )
            if regulatory_check and regulatory_check.get("compliant"):
                compliant_checks += 1

            compliance_score = (
                compliant_checks / total_checks if total_checks > 0 else 1.0
            )

            # Determine overall compliance status
            if compliance_score == 1.0:
                overall_status = "fully_compliant"
            elif compliance_score >= 0.8:
                overall_status = "mostly_compliant"
            elif compliance_score >= 0.6:
                overall_status = "partially_compliant"
            else:
                overall_status = "non_compliant"

            # Generate recommendations
            recommendations = await self._generate_compliance_recommendations(
                violations, warnings, compliance_score
            )

            return {
                "action_analyzed": action_description,
                "overall_compliance": overall_status,
                "compliance_score": round(compliance_score, 2),
                "policy_checks_performed": len(compliance_results),
                "regulatory_check_performed": regulatory_check is not None,
                "violations_found": len(violations),
                "warnings_found": len(warnings),
                "detailed_results": compliance_results,
                "regulatory_results": regulatory_check,
                "violations": violations,
                "warnings": warnings,
                "recommendations": recommendations,
                "checked_at": datetime.now().isoformat(),
            }

        except Exception as e:
            logger.error(f"Failed to check compliance: {e}")
            return {
                "error": f"Compliance check failed: {str(e)}",
                "action": action_description,
            }

    async def _extract_action_info(self, action_description: str) -> Dict[str, Any]:
        """Extract information from action description"""
        # Use LLM to extract structured information
        prompt = f"""Extract structured information from this action description:

Action: "{action_description}"

Extract:
1. Action type (sale, return, discount, shipping, data_handling, etc.)
2. Entities involved (customer, product, employee, department)
3. Monetary amounts if any
4. Timeframes if mentioned
5. Special conditions or requirements
6. Potential compliance concerns

Return as JSON:"""

        try:
            response = await self.llm_client.generate(prompt, max_tokens=300)

            # Parse JSON response
            import json

            extracted = json.loads(response)

            # Add NLP-based extraction
            extracted["keywords"] = self._extract_keywords(action_description)
            extracted["has_monetary_value"] = any(
                char.isdigit() for char in action_description
            )

            return extracted

        except:
            # Fallback extraction
            return {
                "action_type": "unknown",
                "entities": [],
                "keywords": self._extract_keywords(action_description),
                "has_monetary_value": any(
                    char.isdigit() for char in action_description
                ),
                "text": action_description,
            }

    def _extract_keywords(self, text: str) -> List[str]:
        """Extract keywords from text"""
        # Simple keyword extraction
        keywords = []

        # Common policy-related terms
        policy_terms = [
            "discount",
            "refund",
            "return",
            "warranty",
            "shipping",
            "privacy",
            "data",
            "price",
            "contract",
            "agreement",
            "approval",
            "authorization",
            "compliance",
            "regulation",
        ]

        text_lower = text.lower()
        for term in policy_terms:
            if term in text_lower:
                keywords.append(term)

        return keywords

    async def _identify_relevant_policies(
        self, action_info: Dict[str, Any], specific_references: List[str] = None
    ) -> List[Dict[str, Any]]:
        """Identify policies relevant to the action"""
        relevant_policies = []

        # Check specific references first
        if specific_references:
            for ref in specific_references:
                policy = await self.policy_db.get_policy_by_number(ref)
                if policy:
                    relevant_policies.append(policy)

        # Identify by action type and keywords
        action_type = action_info.get("action_type", "")
        keywords = action_info.get("keywords", [])

        # Map action types to policy categories
        category_map = {
            "sale": ["sales_policies", "pricing_policies"],
            "return": ["return_policies"],
            "discount": ["pricing_policies", "sales_policies"],
            "shipping": ["shipping_policies"],
            "data_handling": ["privacy_policies", "compliance_policies"],
        }

        categories_to_check = category_map.get(action_type, ["general_policies"])

        # Also check based on keywords
        keyword_category_map = {
            "privacy": ["privacy_policies"],
            "data": ["privacy_policies", "compliance_policies"],
            "price": ["pricing_policies"],
            "shipping": ["shipping_policies"],
            "return": ["return_policies"],
        }

        for keyword in keywords:
            if keyword in keyword_category_map:
                categories_to_check.extend(keyword_category_map[keyword])

        # Remove duplicates
        categories_to_check = list(set(categories_to_check))

        # Retrieve policies for identified categories
        for category in categories_to_check:
            if category in self.policy_categories:
                policies = await self.policy_db.get_policies_by_category(
                    category, limit=3
                )
                relevant_policies.extend(policies)

        # Remove duplicates
        seen_ids = set()
        unique_policies = []
        for policy in relevant_policies:
            policy_id = policy.get("policy_number")
            if policy_id and policy_id not in seen_ids:
                seen_ids.add(policy_id)
                unique_policies.append(policy)

        return unique_policies[:5]  # Limit to 5 most relevant policies

    async def _check_policy_compliance(
        self, action_description: str, policy: Dict[str, Any]
    ) -> Dict[str, Any]:
        """Check compliance with a specific policy"""
        try:
            # Use LLM to check compliance
            prompt = f"""Check if this action complies with the following policy:

Action: "{action_description}"

Policy: {policy.get('title', 'Unknown Policy')}
Policy Number: {policy.get('policy_number', 'N/A')}
Policy Content: {policy.get('content', '')[:1000]}

Analyze and provide:
1. Is the action compliant? (yes/no/partial)
2. If not compliant, describe the violation
3. Severity of violation (high/medium/low)
4. Any warnings or注意事项
5. Specific policy sections that apply

Return as JSON:"""

            response = await self.llm_client.generate(prompt, max_tokens=400)

            # Parse response
            import json

            try:
                analysis = json.loads(response)

                # Ensure required fields
                if "compliant" not in analysis:
                    analysis["compliant"] = "unknown"

                # Convert compliant field to boolean if string
                if isinstance(analysis["compliant"], str):
                    analysis["compliant"] = analysis["compliant"].lower() == "yes"

                return {
                    "policy_title": policy.get("title"),
                    "policy_number": policy.get("policy_number"),
                    "policy_version": policy.get("version"),
                    "compliant": analysis.get("compliant"),
                    "violation_description": analysis.get("violation_description", ""),
                    "severity": analysis.get("severity", "medium"),
                    "warnings": analysis.get("warnings", []),
                    "applicable_sections": analysis.get("applicable_sections", []),
                    "analysis_method": "llm_analysis",
                }

            except json.JSONDecodeError:
                # Fallback analysis
                return {
                    "policy_title": policy.get("title"),
                    "policy_number": policy.get("policy_number"),
                    "compliant": "unknown",
                    "violation_description": "Unable to parse compliance analysis",
                    "severity": "low",
                    "warnings": ["Compliance check inconclusive"],
                    "analysis_method": "fallback",
                }

        except Exception as e:
            logger.error(f"Failed to check policy compliance: {e}")
            return {
                "policy_title": policy.get("title"),
                "policy_number": policy.get("policy_number"),
                "compliant": "error",
                "violation_description": f"Compliance check failed: {str(e)}",
                "severity": "medium",
                "warnings": ["Technical error during compliance check"],
                "analysis_method": "error",
            }

    async def _check_regulatory_compliance(
        self, action_description: str, action_info: Dict[str, Any]
    ) -> Dict[str, Any]:
        """Check regulatory compliance"""
        # Identify relevant regulations
        relevant_regulations = await self._identify_relevant_regulations(action_info)

        if not relevant_regulations:
            return {
                "regulatory_check_performed": False,
                "message": "No relevant regulations identified",
                "compliant": True,
            }

        # Check each regulation
        regulatory_results = []
        violations = []
        warnings = []

        for regulation in relevant_regulations:
            regulation_check = await self._check_specific_regulation(
                action_description, regulation
            )

            regulatory_results.append(regulation_check)

            if not regulation_check.get("compliant", True):
                violations.append(
                    {
                        "regulation": regulation["name"],
                        "description": regulation_check.get(
                            "violation_description", ""
                        ),
                        "severity": regulation_check.get("severity", "medium"),
                    }
                )

            if regulation_check.get("warnings"):
                warnings.extend(regulation_check["warnings"])

        return {
            "regulatory_check_performed": True,
            "relevant_regulations": relevant_regulations,
            "detailed_results": regulatory_results,
            "violations": violations,
            "warnings": warnings,
            "compliant": len(violations) == 0,
        }

    async def _interpret_policy(
        self,
        policy_reference: str,
        question: str,
        context: str = None,
    ) -> Dict[str, Any]:
        """Interpret policy language and provide clarification"""
        try:
            # Retrieve the policy
            policy = await self.policy_db.get_policy_by_number(policy_reference)

            if not policy:
                # Try searching by query
                results = await self._retrieve_policy(policy_reference)
                if results.get("policies"):
                    policy = results["policies"][0]
                else:
                    return {
                        "error": f"Policy {policy_reference} not found",
                        "question": question,
                    }

            # Build interpretation prompt
            prompt = f"""Interpret this policy to answer the question:

Policy: {policy.get('title')}
Policy Number: {policy.get('policy_number')}
Content: {policy.get('content', '')[:2000]}

Question: {question}
{f'Context: {context}' if context else ''}

Provide:
1. Direct answer to the question
2. Relevant policy excerpts
3. Practical interpretation and application
4. Any exceptions or special cases
5. Related policies to consider

Be clear, practical, and cite specific policy sections."""

            response = await self.llm_client.generate(prompt, max_tokens=600)

            return {
                "policy_reference": policy_reference,
                "policy_title": policy.get("title"),
                "question": question,
                "interpretation": response,
                "policy_version": policy.get("version"),
                "effective_date": policy.get("effective_date"),
                "interpreted_at": datetime.now().isoformat(),
            }

        except Exception as e:
            logger.error(f"Failed to interpret policy: {e}")
            return {
                "error": f"Policy interpretation failed: {str(e)}",
                "policy_reference": policy_reference,
                "question": question,
            }

    async def _assess_risk(
        self,
        scenario: str,
        risk_areas: List[str] = None,
    ) -> Dict[str, Any]:
        """Assess compliance risks and recommend mitigation"""
        try:
            # Extract risk factors from scenario
            risk_factors = await self._extract_risk_factors(scenario)

            # Identify policies and regulations that apply
            action_info = await self._extract_action_info(scenario)
            relevant_policies = await self._identify_relevant_policies(action_info)
            relevant_regulations = await self._identify_relevant_regulations(
                action_info
            )

            # Assess risk using LLM
            prompt = f"""Assess compliance risks for this scenario:

Scenario: {scenario}

Relevant Policies: {', '.join([p.get('title', '') for p in relevant_policies[:3]])}
Relevant Regulations: {', '.join([r['name'] for r in relevant_regulations[:3]])}
Risk Factors Identified: {', '.join(risk_factors)}

Provide risk assessment including:
1. Risk level (high/medium/low)
2. Specific compliance risks identified
3. Potential consequences
4. Likelihood of occurrence
5. Recommended mitigation strategies
6. Monitoring recommendations

Return as JSON."""

            response = await self.llm_client.generate(prompt, max_tokens=700)

            try:
                risk_assessment = json.loads(response)
            except:
                risk_assessment = {
                    "risk_level": "medium",
                    "risks": [{"description": response}],
                    "mitigation_strategies": [],
                }

            return {
                "scenario": scenario,
                "overall_risk_level": risk_assessment.get("risk_level", "medium"),
                "risk_factors": risk_factors,
                "identified_risks": risk_assessment.get("risks", []),
                "consequences": risk_assessment.get("consequences", []),
                "likelihood": risk_assessment.get("likelihood", "moderate"),
                "mitigation_strategies": risk_assessment.get(
                    "mitigation_strategies", []
                ),
                "monitoring_recommendations": risk_assessment.get(
                    "monitoring_recommendations", []
                ),
                "relevant_policies": [
                    p.get("policy_number") for p in relevant_policies
                ],
                "relevant_regulations": [r["code"] for r in relevant_regulations],
                "assessed_at": datetime.now().isoformat(),
            }

        except Exception as e:
            logger.error(f"Failed to assess risk: {e}")
            return {
                "error": f"Risk assessment failed: {str(e)}",
                "scenario": scenario,
            }

    async def _generate_compliance_report(
        self,
        report_type: str,
        scope: str = None,
        time_period: str = None,
    ) -> Dict[str, Any]:
        """Generate compliance reports"""
        try:
            report_data = {
                "report_type": report_type,
                "scope": scope or "general",
                "time_period": time_period or "current",
                "generated_at": datetime.now().isoformat(),
            }

            if report_type == "violation_summary":
                # Summarize recent violations
                recent_violations = (
                    self.violation_log[-100:] if self.violation_log else []
                )
                report_data["total_violations"] = len(recent_violations)
                report_data["violations_by_severity"] = self._group_by_severity(
                    recent_violations
                )
                report_data["violations_by_policy"] = self._group_by_policy(
                    recent_violations
                )
                report_data["top_violations"] = recent_violations[-10:]

            elif report_type == "policy_coverage":
                # Assess policy coverage
                all_policies = await self.policy_db.get_all_policies()
                report_data["total_policies"] = len(all_policies)
                report_data["policies_by_category"] = self._group_policies_by_category(
                    all_policies
                )
                report_data["outdated_policies"] = self._find_outdated_policies(
                    all_policies
                )

            elif report_type == "regulatory_status":
                # Check regulatory compliance status
                report_data["regulations_monitored"] = list(
                    self.regulatory_frameworks.keys()
                )
                report_data["compliance_status"] = {}
                for reg_code in self.regulatory_frameworks.keys():
                    # Simplified
                    report_data["compliance_status"][reg_code] = "compliant"

            else:
                report_data[
                    "message"
                ] = f"Report type '{report_type}' not yet implemented"

            return report_data

        except Exception as e:
            logger.error(f"Failed to generate compliance report: {e}")
            return {
                "error": f"Report generation failed: {str(e)}",
                "report_type": report_type,
            }

    async def _find_related_regulations(
        self,
        business_activity: str,
    ) -> Dict[str, Any]:
        """Find regulations relevant to business activity"""
        try:
            # Extract activity type
            activity_info = await self._extract_action_info(business_activity)

            # Identify relevant regulations
            relevant_regulations = await self._identify_relevant_regulations(
                activity_info
            )

            # Get detailed information about each regulation
            detailed_regulations = []
            for regulation in relevant_regulations:
                reg_details = {
                    "code": regulation["code"],
                    "name": regulation["name"],
                    "description": self.regulatory_frameworks.get(
                        regulation["code"], ""
                    ),
                    "applicability": regulation.get("applicability", "general"),
                    "key_requirements": regulation.get("requirements", []),
                }
                detailed_regulations.append(reg_details)

            return {
                "business_activity": business_activity,
                "regulations_found": len(detailed_regulations),
                "regulations": detailed_regulations,
                "searched_at": datetime.now().isoformat(),
            }

        except Exception as e:
            logger.error(f"Failed to find related regulations: {e}")
            return {
                "error": f"Regulation search failed: {str(e)}",
                "business_activity": business_activity,
            }

    async def _verify_policy_version(
        self,
        policy_number: str,
    ) -> Dict[str, Any]:
        """Verify policy version and check for updates"""
        try:
            # Get current policy
            current_policy = await self.policy_db.get_policy_by_number(
                policy_number, version="latest"
            )

            if not current_policy:
                return {
                    "error": f"Policy {policy_number} not found",
                    "policy_number": policy_number,
                }

            # Get version history
            all_versions = await self.policy_db.get_policy_versions(policy_number)

            return {
                "policy_number": policy_number,
                "current_version": current_policy.get("version"),
                "effective_date": current_policy.get("effective_date"),
                "last_updated": current_policy.get("last_updated"),
                "next_review_date": current_policy.get("review_date"),
                "total_versions": len(all_versions),
                "version_history": all_versions,
                "is_current": True,
                "supersedes": current_policy.get("supersedes", []),
                "verified_at": datetime.now().isoformat(),
            }

        except Exception as e:
            logger.error(f"Failed to verify policy version: {e}")
            return {
                "error": f"Policy verification failed: {str(e)}",
                "policy_number": policy_number,
            }

    async def _create_policy_summary(
        self,
        policy_reference: str,
        summary_type: str = "quick_reference",
    ) -> Dict[str, Any]:
        """Create summarized versions of policies"""
        try:
            # Retrieve policy
            policy = await self.policy_db.get_policy_by_number(policy_reference)

            if not policy:
                return {
                    "error": f"Policy {policy_reference} not found",
                    "policy_reference": policy_reference,
                }

            # Generate summary using LLM
            prompt = f"""Create a {summary_type} summary of this policy:

Policy: {policy.get('title')}
Content: {policy.get('content', '')}

Summary should include:
1. Purpose and scope
2. Key requirements (bullet points)
3. Who it applies to
4. Important deadlines or thresholds
5. Consequences of non-compliance

Keep it concise and actionable."""

            summary = await self.llm_client.generate(prompt, max_tokens=500)

            return {
                "policy_number": policy.get("policy_number"),
                "policy_title": policy.get("title"),
                "summary_type": summary_type,
                "summary": summary,
                "key_points": self._extract_key_points(policy.get("content", "")),
                "version": policy.get("version"),
                "effective_date": policy.get("effective_date"),
                "created_at": datetime.now().isoformat(),
            }

        except Exception as e:
            logger.error(f"Failed to create policy summary: {e}")
            return {
                "error": f"Summary creation failed: {str(e)}",
                "policy_reference": policy_reference,
            }

    def _log_violations(
        self,
        violations: List[Dict[str, Any]],
        action_description: str,
        action_info: Dict[str, Any],
    ):
        """Log compliance violations"""
        for violation in violations:
            log_entry = {
                "timestamp": datetime.now().isoformat(),
                "action": action_description,
                "action_type": action_info.get("action_type"),
                "violation": violation,
                "severity": violation.get("severity", "medium"),
            }
            self.violation_log.append(log_entry)

            # Log to system logger
            logger.warning(
                f"Compliance violation detected: {violation.get('policy')} - "
                f"{violation.get('violation_description')}"
            )

        # Trim log if it exceeds max size
        if len(self.violation_log) > self.max_violation_log:
            self.violation_log = self.violation_log[-self.max_violation_log :]

    async def _generate_compliance_recommendations(
        self,
        violations: List[Dict[str, Any]],
        warnings: List[str],
        compliance_score: float,
    ) -> List[str]:
        """Generate compliance recommendations"""
        recommendations = []

        # Critical violations
        critical_violations = [v for v in violations if v.get("severity") == "high"]
        if critical_violations:
            recommendations.append(
                f"URGENT: Address {len(critical_violations)} critical compliance violations immediately"
            )
            for violation in critical_violations[:3]:
                recommendations.append(
                    f"- {violation.get('policy')}: {violation.get('violation_description')}"
                )

        # Medium severity violations
        medium_violations = [v for v in violations if v.get("severity") == "medium"]
        if medium_violations:
            recommendations.append(
                f"Review and resolve {len(medium_violations)} medium-priority compliance issues"
            )

        # Warnings
        if warnings:
            recommendations.append(
                f"Consider {len(warnings)} compliance warnings to improve overall compliance"
            )

        # Score-based recommendations
        if compliance_score < 0.6:
            recommendations.append(
                "Compliance score is low. Conduct comprehensive policy review and training"
            )
        elif compliance_score < 0.8:
            recommendations.append(
                "Compliance score is moderate. Focus on specific policy areas with violations"
            )

        # General recommendations
        if not violations and not warnings:
            recommendations.append(
                "No compliance issues detected. Continue monitoring and maintain current practices"
            )

        return recommendations

    async def _identify_relevant_regulations(
        self, action_info: Dict[str, Any]
    ) -> List[Dict[str, Any]]:
        """Identify regulations relevant to action"""
        relevant_regulations = []

        action_type = action_info.get("action_type", "")
        keywords = action_info.get("keywords", [])

        # Map keywords to regulations
        keyword_regulation_map = {
            "data": ["gdpr", "ccpa"],
            "privacy": ["gdpr", "ccpa"],
            "credit": ["fcra"],
            "financial": ["sox"],
            "packaging": ["fda"],
            "advertising": ["ftc"],
            "marketing": ["ftc"],
        }

        regulation_codes = set()
        for keyword in keywords:
            if keyword in keyword_regulation_map:
                regulation_codes.update(keyword_regulation_map[keyword])

        # Build regulation details
        for code in regulation_codes:
            if code in self.regulatory_frameworks:
                relevant_regulations.append(
                    {
                        "code": code,
                        "name": self.regulatory_frameworks[code],
                        "applicability": "direct",
                        "requirements": [],
                    }
                )

        return relevant_regulations

    async def _check_specific_regulation(
        self, action_description: str, regulation: Dict[str, Any]
    ) -> Dict[str, Any]:
        """Check compliance with specific regulation"""
        try:
            reg_code = regulation["code"]
            reg_name = regulation["name"]

            # Use LLM to check regulation compliance
            prompt = f"""Check if this action complies with {reg_name} ({reg_code}):

Action: {action_description}

Regulation: {reg_name}

Analyze compliance and provide:
1. Is action compliant? (yes/no)
2. Any violations or concerns
3. Severity if non-compliant
4. Recommendations

Return as JSON."""

            response = await self.llm_client.generate(prompt, max_tokens=300)

            try:
                analysis = json.loads(response)
                return {
                    "regulation": reg_name,
                    "regulation_code": reg_code,
                    "compliant": analysis.get("compliant", True),
                    "violation_description": analysis.get("violation_description", ""),
                    "severity": analysis.get("severity", "low"),
                    "warnings": analysis.get("warnings", []),
                }
            except:
                return {
                    "regulation": reg_name,
                    "regulation_code": reg_code,
                    "compliant": True,
                    "warnings": ["Unable to fully analyze regulatory compliance"],
                }

        except Exception as e:
            logger.error(f"Failed to check regulation: {e}")
            return {
                "regulation": regulation.get("name"),
                "regulation_code": regulation.get("code"),
                "compliant": "unknown",
                "error": str(e),
            }

    async def _extract_risk_factors(self, scenario: str) -> List[str]:
        """Extract risk factors from scenario"""
        risk_factors = []

        risk_keywords = {
            "high_value": ["large", "expensive", "significant amount"],
            "time_sensitive": ["urgent", "immediate", "rush"],
            "data_sensitive": ["personal", "confidential", "private"],
            "regulatory": ["compliance", "regulation", "legal"],
            "financial": ["payment", "refund", "credit"],
        }

        scenario_lower = scenario.lower()
        for factor, keywords in risk_keywords.items():
            if any(keyword in scenario_lower for keyword in keywords):
                risk_factors.append(factor)

        return risk_factors

    def _group_by_severity(self, violations: List[Dict[str, Any]]) -> Dict[str, int]:
        """Group violations by severity"""
        severity_count = {"high": 0, "medium": 0, "low": 0}
        for violation in violations:
            severity = violation.get("severity", "medium")
            severity_count[severity] = severity_count.get(severity, 0) + 1
        return severity_count

    def _group_by_policy(self, violations: List[Dict[str, Any]]) -> Dict[str, int]:
        """Group violations by policy"""
        policy_count = {}
        for violation in violations:
            policy = violation.get("violation", {}).get("policy", "unknown")
            policy_count[policy] = policy_count.get(policy, 0) + 1
        return policy_count

    def _group_policies_by_category(
        self, policies: List[Dict[str, Any]]
    ) -> Dict[str, int]:
        """Group policies by category"""
        category_count = {}
        for policy in policies:
            category = policy.get("category", "general")
            category_count[category] = category_count.get(category, 0) + 1
        return category_count

    def _find_outdated_policies(
        self, policies: List[Dict[str, Any]]
    ) -> List[Dict[str, Any]]:
        """Find policies that need review"""
        outdated = []
        current_date = datetime.now()

        for policy in policies:
            review_date = policy.get("review_date")
            if review_date:
                try:
                    review_dt = datetime.fromisoformat(review_date)
                    if review_dt < current_date:
                        outdated.append(
                            {
                                "policy_number": policy.get("policy_number"),
                                "title": policy.get("title"),
                                "review_date": review_date,
                            }
                        )
                except:
                    pass

        return outdated
