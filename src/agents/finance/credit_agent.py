# src/agents/finance/credit_agent.py
import asyncio
import json
import logging
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional

from src.core.schemas import Message
from src.external.credit_check_service import CreditCheckService
from src.utils.llm.prompt_templates import AgentRole

from .finance_base_agent import FinanceBaseAgent

logger = logging.getLogger(__name__)


class CreditAgent(FinanceBaseAgent):
    """Agent responsible for credit assessment, risk management, and collections"""

    def __init__(
        self,
        finance_repo=None,
        customer_repo=None,
        credit_service: CreditCheckService = None,
    ):
        super().__init__(
            role=AgentRole.CREDIT,
            name="Credit & Risk Manager",
            description="Manages credit assessment, risk analysis, collections, and credit limits",
            capabilities=[
                "credit_assessment",
                "risk_analysis",
                "collections_management",
                "credit_limit_adjustment",
                "payment_plan_setup",
                "delinquency_handling",
            ],
            finance_repo=finance_repo,
            customer_repo=customer_repo,
        )

        self.credit_service = credit_service or CreditCheckService()

        # Credit risk configuration
        self.credit_config = {
            "risk_tiers": {
                "low": {"min_score": 700, "credit_limit": 50000, "terms": "net_30"},
                "medium": {"min_score": 600, "credit_limit": 20000, "terms": "net_15"},
                "high": {"min_score": 500, "credit_limit": 5000, "terms": "prepaid"},
                "reject": {"max_score": 499, "credit_limit": 0, "terms": "cash_only"},
            },
            "collection_stages": {
                "stage_1": {"days_late": 1, "action": "friendly_reminder"},
                "stage_2": {"days_late": 15, "action": "formal_notice"},
                "stage_3": {"days_late": 30, "action": "collection_agency"},
                "stage_4": {"days_late": 60, "action": "legal_action"},
            },
            "payment_plan_options": {
                "standard": {"term": 6, "interest": 0.0},
                "extended": {"term": 12, "interest": 0.05},
                "custom": {"term": 24, "interest": 0.10},
            },
        }

        # Initialize credit-specific tools
        self._initialize_credit_tools()

        # Update system prompt for credit
        self.system_prompt = self._credit_system_prompt()

    def _credit_system_prompt(self) -> str:
        """Credit-specific system prompt"""
        return f"""{super()._default_system_prompt()}

You are a Credit & Risk Manager for Beaver's Choice Paper Company.
Your responsibilities:
1. Assess creditworthiness of new and existing customers
2. Set and adjust credit limits based on risk assessment
3. Manage collections for overdue accounts
4. Set up payment plans for customers in financial difficulty
5. Monitor credit risk across the customer portfolio
6. Handle credit applications and approvals

Credit Risk Tiers:
- Low Risk (700+): Up to $50,000 credit, Net 30 terms
- Medium Risk (600-699): Up to $20,000 credit, Net 15 terms
- High Risk (500-599): Up to $5,000 credit, Prepaid terms
- Reject (Below 500): Cash only, no credit

Collections Process:
1-14 days late: Friendly reminder
15-29 days late: Formal notice
30-59 days late: Collection agency
60+ days late: Legal action

Be firm but fair. Balance risk management with customer relationships.
        """

    def _initialize_credit_tools(self):
        """Initialize credit-specific tools"""
        self.add_tool(
            name="assess_credit_application",
            tool_func=self._assess_credit_application,
            description="Assess new credit application with risk scoring",
        )

        self.add_tool(
            name="calculate_credit_score",
            tool_func=self._calculate_credit_score,
            description="Calculate credit score based on financial data and history",
        )

        self.add_tool(
            name="review_credit_limit",
            tool_func=self._review_credit_limit,
            description="Review and adjust credit limit for existing customer",
        )

        self.add_tool(
            name="manage_collections",
            tool_func=self._manage_collections,
            description="Manage collections process for overdue accounts",
        )

        self.add_tool(
            name="setup_payment_plan",
            tool_func=self._setup_payment_plan,
            description="Set up payment plan for customers in financial difficulty",
        )

        self.add_tool(
            name="generate_risk_report",
            tool_func=self._generate_risk_report,
            description="Generate credit risk report for customer portfolio",
        )

        self.add_tool(
            name="handle_credit_dispute",
            tool_func=self._handle_credit_dispute,
            description="Handle credit report disputes and corrections",
        )

    async def _assess_credit_application(
        self,
        application_data: Dict[str, Any],
        perform_external_check: bool = True,
        **kwargs,
    ) -> Dict[str, Any]:
        """Assess credit application"""
        try:
            # Validate application data
            required_fields = [
                "customer_name",
                "business_type",
                "annual_revenue",
                "years_in_business",
            ]
            missing = [
                field for field in required_fields if field not in application_data
            ]
            if missing:
                return {
                    "success": False,
                    "message": f"Missing required application fields: {', '.join(missing)}",
                }

            # Calculate internal credit score
            internal_score = await self._calculate_internal_score(application_data)

            # Perform external credit check if requested
            external_score = None
            external_report = None

            if (
                perform_external_check
                and application_data.get("ssn")
                or application_data.get("ein")
            ):
                external_result = await self.credit_service.check_credit(
                    identifier=application_data.get("ssn")
                    or application_data.get("ein"),
                    identifier_type="ssn" if application_data.get("ssn") else "ein",
                )
                external_score = external_result.get("credit_score")
                external_report = external_result.get("report")

            # Determine final score (weighted average)
            if external_score:
                final_score = (internal_score * 0.4) + (external_score * 0.6)
            else:
                final_score = internal_score

            # Determine risk tier
            risk_tier = self._determine_risk_tier(final_score)
            tier_config = self.credit_config["risk_tiers"][risk_tier]

            # Calculate recommended credit limit
            base_limit = tier_config["credit_limit"]

            # Adjust based on business factors
            adjustments = []

            # Revenue adjustment
            annual_revenue = application_data.get("annual_revenue", 0)
            if annual_revenue > 1000000:
                adjustments.append(("high_revenue", 1.5))
            elif annual_revenue > 500000:
                adjustments.append(("medium_revenue", 1.2))

            # Business age adjustment
            years_in_business = application_data.get("years_in_business", 0)
            if years_in_business > 10:
                adjustments.append(("established_business", 1.3))
            elif years_in_business > 5:
                adjustments.append(("mature_business", 1.1))

            # Industry risk adjustment
            industry = application_data.get("industry", "").lower()
            high_risk_industries = ["construction", "restaurant", "retail"]
            if industry in high_risk_industries:
                adjustments.append(("high_risk_industry", 0.8))

            # Apply adjustments
            adjusted_limit = base_limit
            for reason, factor in adjustments:
                adjusted_limit *= factor

            # Cap at maximum
            max_limit = 100000  # $100,000 maximum
            adjusted_limit = min(adjusted_limit, max_limit)

            # Make decision
            if risk_tier == "reject":
                decision = "rejected"
                reason = f"Credit score {final_score:.0f} below minimum threshold"
            else:
                decision = "approved"
                reason = f"Credit score {final_score:.0f} qualifies for {risk_tier} risk tier"

            assessment = {
                "application_id": await self._generate_transaction_id("APP"),
                "customer_name": application_data["customer_name"],
                "internal_score": internal_score,
                "external_score": external_score,
                "final_score": final_score,
                "risk_tier": risk_tier,
                "decision": decision,
                "reason": reason,
                "recommended_credit_limit": adjusted_limit,
                "payment_terms": tier_config["terms"],
                "adjustments_applied": adjustments,
                "external_report_summary": (
                    external_report.get("summary") if external_report else None
                ),
                "assessment_date": datetime.now().isoformat(),
                "valid_until": (
                    datetime.now() + timedelta(days=90)
                ).isoformat(),  # 90 days validity
            }

            # Save assessment
            await self.finance_repo.save_credit_assessment(assessment)

            return {
                "success": True,
                "message": f"Credit assessment completed: {decision}",
                "assessment": assessment,
                "next_steps": [
                    "Notify customer of decision",
                    "Set up account if approved",
                    "Document reasons if rejected",
                ],
            }

        except Exception as e:
            logger.error(f"Credit assessment failed: {e}")
            return {"success": False, "message": f"Credit assessment error: {str(e)}"}

    async def _calculate_internal_score(
        self, application_data: Dict[str, Any]
    ) -> float:
        """Calculate internal credit score"""
        score = 650  # Base score

        # Revenue factor (0-100 points)
        annual_revenue = application_data.get("annual_revenue", 0)
        if annual_revenue > 5000000:
            score += 100
        elif annual_revenue > 1000000:
            score += 80
        elif annual_revenue > 500000:
            score += 60
        elif annual_revenue > 100000:
            score += 40
        elif annual_revenue > 50000:
            score += 20

        # Business age factor (0-50 points)
        years_in_business = application_data.get("years_in_business", 0)
        if years_in_business > 20:
            score += 50
        elif years_in_business > 10:
            score += 40
        elif years_in_business > 5:
            score += 30
        elif years_in_business > 2:
            score += 20
        elif years_in_business > 1:
            score += 10

        # Industry stability factor
        industry = application_data.get("industry", "").lower()
        stable_industries = ["manufacturing", "healthcare", "education", "government"]
        volatile_industries = ["construction", "hospitality", "retail", "entertainment"]

        if industry in stable_industries:
            score += 30
        elif industry in volatile_industries:
            score -= 20

        # Payment references
        if application_data.get("trade_references"):
            references = application_data["trade_references"]
            good_references = sum(
                1 for ref in references if ref.get("payment_history") == "good"
            )
            if len(references) > 0:
                score += (good_references / len(references)) * 50

        # Cap score between 300 and 850
        score = max(300, min(850, score))

        return score

    def _determine_risk_tier(self, score: float) -> str:
        """Determine risk tier based on score"""
        if score >= 700:
            return "low"
        elif score >= 600:
            return "medium"
        elif score >= 500:
            return "high"
        else:
            return "reject"

    async def _calculate_credit_score(
        self, customer_id: str, include_external: bool = True, **kwargs
    ) -> Dict[str, Any]:
        """Calculate credit score for existing customer"""
        try:
            # Get customer financial info
            financial_info = await self._get_customer_financial_info(customer_id)
            if not financial_info["found"]:
                return {"success": False, "message": financial_info["message"]}

            # Base score calculation
            base_score = 650

            # Payment performance factor (0-100 points)
            payment_performance = financial_info.get("payment_performance", 100)
            score_adjustment = (
                payment_performance - 90
            ) * 2  # +2 points per % above 90
            base_score += min(100, max(-50, score_adjustment))

            # Credit utilization factor (0-50 points)
            credit_limit = financial_info.get("credit_limit", 0)
            credit_used = financial_info.get("credit_used", 0)
            if credit_limit > 0:
                utilization = (credit_used / credit_limit) * 100
                if utilization < 30:
                    base_score += 50
                elif utilization < 50:
                    base_score += 30
                elif utilization < 75:
                    base_score += 10
                elif utilization < 90:
                    base_score -= 20
                else:
                    base_score -= 50

            # Account age factor (0-30 points)
            customer = await self.customer_repo.get_customer(customer_id)
            if customer and customer.get("created_at"):
                created_date = datetime.fromisoformat(customer["created_at"])
                account_age_days = (datetime.now() - created_date).days
                if account_age_days > 365 * 5:
                    base_score += 30
                elif account_age_days > 365 * 2:
                    base_score += 20
                elif account_age_days > 365:
                    base_score += 10

            # Outstanding balance factor
            total_outstanding = financial_info.get("total_outstanding", 0)
            if total_outstanding > 10000:
                base_score -= 30
            elif total_outstanding > 5000:
                base_score -= 15
            elif total_outstanding > 1000:
                base_score -= 5

            # External check if requested
            external_score = None
            if include_external and customer.get("ssn") or customer.get("ein"):
                external_result = await self.credit_service.check_credit(
                    identifier=customer.get("ssn") or customer.get("ein")
                )
                external_score = external_result.get("credit_score")

            # Final score (weighted)
            if external_score:
                final_score = (base_score * 0.6) + (external_score * 0.4)
            else:
                final_score = base_score

            # Cap score
            final_score = max(300, min(850, final_score))

            score_result = {
                "customer_id": customer_id,
                "customer_name": financial_info.get("customer_name"),
                "base_score": base_score,
                "external_score": external_score,
                "final_score": final_score,
                "risk_tier": self._determine_risk_tier(final_score),
                "factors": {
                    "payment_performance": payment_performance,
                    "credit_utilization": (
                        (credit_used / credit_limit * 100) if credit_limit > 0 else 0
                    ),
                    "outstanding_balance": total_outstanding,
                    "account_age_days": (
                        account_age_days
                        if customer and customer.get("created_at")
                        else 0
                    ),
                },
                "calculation_date": datetime.now().isoformat(),
            }

            # Save score
            await self.finance_repo.save_credit_score(score_result)

            return {
                "success": True,
                "message": f"Credit score calculated: {final_score:.0f}",
                "score_details": score_result,
            }

        except Exception as e:
            logger.error(f"Credit score calculation failed: {e}")
            return {
                "success": False,
                "message": f"Credit score calculation error: {str(e)}",
            }

    async def _review_credit_limit(
        self,
        customer_id: str,
        requested_limit: float = None,
        reason: str = None,
        **kwargs,
    ) -> Dict[str, Any]:
        """Review and adjust credit limit"""
        try:
            # Get current credit info
            financial_info = await self._get_customer_financial_info(customer_id)
            if not financial_info["found"]:
                return {"success": False, "message": financial_info["message"]}

            current_limit = financial_info.get("credit_limit", 0)
            credit_used = financial_info.get("credit_used", 0)
            payment_performance = financial_info.get("payment_performance", 100)

            # Calculate credit score
            score_result = await self._calculate_credit_score(
                customer_id, include_external=True
            )
            if not score_result["success"]:
                return score_result

            credit_score = score_result["score_details"]["final_score"]
            risk_tier = score_result["score_details"]["risk_tier"]

            # Determine recommended limit based on risk tier
            tier_config = self.credit_config["risk_tiers"][risk_tier]
            tier_limit = tier_config["credit_limit"]

            # Adjust based on payment performance
            performance_factor = payment_performance / 100
            adjusted_limit = tier_limit * performance_factor

            # Consider requested limit if provided
            if requested_limit:
                # Validate requested limit
                if (
                    requested_limit > tier_limit * 1.5
                ):  # 50% above tier limit requires override
                    if payment_performance < 95:
                        return {
                            "success": False,
                            "message": f"Requested limit ${requested_limit:,.2f} requires 95%+ payment performance (current: {payment_performance:.1f}%)",
                            "requires_override": True,
                        }

                adjusted_limit = min(
                    requested_limit, tier_limit * 1.5
                )  # Cap at 50% above tier limit

            # Ensure limit is reasonable compared to current usage
            if adjusted_limit < credit_used * 1.1:  # At least 10% above current usage
                adjusted_limit = credit_used * 1.1

            # Round to nearest $500
            adjusted_limit = round(adjusted_limit / 500) * 500

            # Determine change
            limit_change = adjusted_limit - current_limit
            change_percentage = (
                (limit_change / current_limit * 100) if current_limit > 0 else 100
            )

            # Make decision
            if limit_change > 0:
                decision = "increase"
                action = "approve_increase"
            elif limit_change < 0:
                decision = "decrease"
                action = "approve_decrease"
            else:
                decision = "maintain"
                action = "no_change"

            review = {
                "review_id": await self._generate_transaction_id("CRL"),
                "customer_id": customer_id,
                "customer_name": financial_info.get("customer_name"),
                "current_limit": current_limit,
                "proposed_limit": adjusted_limit,
                "limit_change": limit_change,
                "change_percentage": change_percentage,
                "decision": decision,
                "action": action,
                "reason": reason or "Periodic review",
                "factors": {
                    "credit_score": credit_score,
                    "risk_tier": risk_tier,
                    "payment_performance": payment_performance,
                    "credit_utilization": (
                        (credit_used / current_limit * 100) if current_limit > 0 else 0
                    ),
                    "requested_limit": requested_limit,
                },
                "review_date": datetime.now().isoformat(),
                "effective_date": datetime.now().isoformat(),
            }

            # Apply change if not "maintain"
            if decision != "maintain":
                await self.customer_repo.update_credit_limit(
                    customer_id, adjusted_limit
                )
                review["applied"] = True
            else:
                review["applied"] = False

            # Save review
            await self.finance_repo.save_credit_limit_review(review)

            return {
                "success": True,
                "message": f"Credit limit review completed: {decision} to ${adjusted_limit:,.2f}",
                "review_details": review,
            }

        except Exception as e:
            logger.error(f"Credit limit review failed: {e}")
            return {"success": False, "message": f"Credit limit review error: {str(e)}"}

    async def _manage_collections(
        self, customer_id: str, collection_stage: str = None, **kwargs
    ) -> Dict[str, Any]:
        """Manage collections for overdue accounts"""
        try:
            # Get outstanding invoices
            outstanding_invoices = await self.finance_repo.get_outstanding_invoices(
                customer_id
            )
            if not outstanding_invoices:
                return {
                    "success": False,
                    "message": f"No outstanding invoices found for customer {customer_id}",
                }

            # Calculate total overdue
            overdue_invoices = []
            total_overdue = 0
            max_days_overdue = 0

            for invoice in outstanding_invoices:
                if invoice.get("status") == "overdue":
                    due_date = datetime.fromisoformat(invoice["due_date"])
                    days_overdue = (datetime.now() - due_date).days

                    if days_overdue > 0:
                        invoice_data = {
                            "invoice_id": invoice["invoice_id"],
                            "invoice_number": invoice.get("invoice_number"),
                            "amount_due": invoice["amount_due"],
                            "due_date": invoice["due_date"],
                            "days_overdue": days_overdue,
                        }
                        overdue_invoices.append(invoice_data)
                        total_overdue += invoice["amount_due"]
                        max_days_overdue = max(max_days_overdue, days_overdue)

            if not overdue_invoices:
                return {"success": False, "message": "No overdue invoices found"}

            # Determine collection stage
            if not collection_stage:
                if max_days_overdue >= 60:
                    collection_stage = "stage_4"
                elif max_days_overdue >= 30:
                    collection_stage = "stage_3"
                elif max_days_overdue >= 15:
                    collection_stage = "stage_2"
                else:
                    collection_stage = "stage_1"

            stage_config = self.credit_config["collection_stages"][collection_stage]

            # Get customer info
            customer = await self.customer_repo.get_customer(customer_id)
            customer_name = customer.get("name") if customer else "Unknown Customer"

            # Determine collection action
            action = stage_config["action"]

            # Generate collection plan
            collection_plan = {
                "customer_id": customer_id,
                "customer_name": customer_name,
                "total_overdue": total_overdue,
                "overdue_invoices_count": len(overdue_invoices),
                "max_days_overdue": max_days_overdue,
                "collection_stage": collection_stage,
                "recommended_action": action,
                "overdue_invoices": overdue_invoices,
                "contact_history": await self._get_collection_contact_history(
                    customer_id
                ),
            }

            # Generate appropriate communication based on stage
            communication = await self._generate_collection_communication(
                collection_stage, customer_name, total_overdue, max_days_overdue
            )

            collection_plan["communication"] = communication

            # Take action based on stage
            action_result = None
            if action == "friendly_reminder":
                action_result = await self._send_friendly_reminder(
                    customer_id, collection_plan
                )
            elif action == "formal_notice":
                action_result = await self._send_formal_notice(
                    customer_id, collection_plan
                )
            elif action == "collection_agency":
                action_result = await self._escalate_to_collection_agency(
                    customer_id, collection_plan
                )
            elif action == "legal_action":
                action_result = await self._initiate_legal_action(
                    customer_id, collection_plan
                )

            # Record collection activity
            collection_record = {
                "collection_id": await self._generate_transaction_id("COL"),
                "customer_id": customer_id,
                "stage": collection_stage,
                "action_taken": action,
                "total_amount": total_overdue,
                "invoice_count": len(overdue_invoices),
                "action_result": action_result,
                "processed_by": self.agent_id,
                "processed_at": datetime.now(timezone.utc).isoformat(),
            }

            await self.finance_repo.save_collection_record(collection_record)

            return {
                "success": True,
                "message": f"Collections action '{action}' initiated for ${total_overdue:,.2f} overdue",
                "collection_plan": collection_plan,
                "action_result": action_result,
                "collection_record": collection_record,
            }

        except Exception as e:
            logger.error(f"Collections management failed: {e}")
            return {"success": False, "message": f"Collections error: {str(e)}"}

    async def _generate_collection_communication(
        self, stage: str, customer_name: str, amount: float, days_overdue: int
    ) -> Dict[str, Any]:
        """Generate collection communication"""
        communications = {
            "stage_1": {
                "subject": "Friendly Reminder: Outstanding Invoice",
                "body": f"""Dear {customer_name},

This is a friendly reminder that you have an outstanding balance of ${amount:,.2f} that is {days_overdue} days overdue.

Please make payment at your earliest convenience to avoid any late fees or service interruptions.

You can make payment online at: https://pay.beaverschoice.com
Or contact our billing department at (503) 555-0123.

Thank you for your prompt attention to this matter.

Best regards,
Beaver's Choice Paper Company Billing Department""",
                "channel": "email",
                "urgency": "low",
            },
            "stage_2": {
                "subject": "FORMAL NOTICE: Payment Required",
                "body": f"""FORMAL NOTICE
To: {customer_name}

This is a formal notice regarding your outstanding balance of ${amount:,.2f} which is now {days_overdue} days overdue.

Your account is now past due and requires immediate attention. Failure to make payment within 7 days will result in:
1. Late fees as per our terms of service
2. Possible suspension of credit privileges
3. Escalation to collections

To avoid further action, please remit payment immediately.

Payment options:
Online: https://pay.beaverschoice.com
Phone: (503) 555-0123
Mail: 123 Paper Street, Portland, OR 97201

If you have already made payment, please disregard this notice.

Sincerely,
Credit Department
Beaver's Choice Paper Company""",
                "channel": "certified_mail",
                "urgency": "medium",
            },
            "stage_3": {
                "subject": "URGENT: Account Sent to Collections",
                "body": f"""URGENT NOTICE
To: {customer_name}

Your account has been escalated to our collections department due to non-payment of ${amount:,.2f} which is {days_overdue} days overdue.

This is your final opportunity to resolve this matter before it is reported to credit bureaus and potentially turned over to a third-party collection agency.

Immediate payment in full is required to prevent:
- Negative impact on your credit score
- Additional collection fees
- Possible legal action

Contact our collections department immediately at (503) 555-0199 to discuss payment options.

Sincerely,
Collections Department
Beaver's Choice Paper Company""",
                "channel": "phone_call",
                "urgency": "high",
            },
            "stage_4": {
                "subject": "LEGAL NOTICE: Intent to Pursue Legal Action",
                "body": f"""LEGAL NOTICE
To: {customer_name}

This is a final legal notice regarding the outstanding debt of ${amount:,.2f} which is {days_overdue} days overdue.

Despite multiple attempts to collect, payment has not been received. We now intend to pursue all available legal remedies, including but not limited to:
1. Filing a lawsuit for the full amount plus legal fees
2. Seeking a judgment against your business
3. Garnishment of bank accounts or other assets

To avoid legal action, you must contact our legal department within 10 business days at (503) 555-0200 to arrange for immediate payment in full.

This is your final notice before legal proceedings begin.

Sincerely,
Legal Department
Beaver's Choice Paper Company""",
                "channel": "legal_notice",
                "urgency": "critical",
            },
        }

        return communications.get(stage, communications["stage_1"])

    async def _get_collection_contact_history(
        self, customer_id: str
    ) -> List[Dict[str, Any]]:
        """Get collection contact history for customer"""
        try:
            return await self.finance_repo.get_collection_history(customer_id, limit=10)
        except:
            return []

    async def _send_friendly_reminder(
        self, customer_id: str, plan: Dict[str, Any]
    ) -> Dict[str, Any]:
        """Send friendly reminder"""
        # In production, this would integrate with email/messaging system
        return {
            "action": "friendly_reminder_sent",
            "method": "email",
            "sent_at": datetime.now().isoformat(),
            "status": "sent",
            "notes": "Friendly reminder sent via email",
        }

    async def _send_formal_notice(
        self, customer_id: str, plan: Dict[str, Any]
    ) -> Dict[str, Any]:
        """Send formal notice"""
        # In production, this would integrate with certified mail system
        return {
            "action": "formal_notice_sent",
            "method": "certified_mail",
            "sent_at": datetime.now().isoformat(),
            "status": "sent",
            "tracking_number": f"CM{datetime.now().strftime('%Y%m%d%H%M%S')}",
            "notes": "Formal notice sent via certified mail",
        }

    async def _escalate_to_collection_agency(
        self, customer_id: str, plan: Dict[str, Any]
    ) -> Dict[str, Any]:
        """Escalate to collection agency"""
        # In production, this would integrate with collection agency API
        return {
            "action": "escalated_to_collection_agency",
            "agency": "National Collections Inc.",
            "reference_number": f"COL{datetime.now().strftime('%Y%m%d%H%M%S')}",
            "amount_referred": plan["total_overdue"],
            "date_referred": datetime.now().isoformat(),
            "notes": "Account referred to collection agency",
        }

    async def _initiate_legal_action(
        self, customer_id: str, plan: Dict[str, Any]
    ) -> Dict[str, Any]:
        """Initiate legal action"""
        # In production, this would integrate with legal department system
        return {
            "action": "legal_action_initiated",
            "type": "lawsuit_filing",
            "case_number": f"CV{datetime.now().strftime('%Y%m%d')}-001",
            "court": "Multnomah County Circuit Court",
            "filing_date": datetime.now().isoformat(),
            "amount_claimed": plan["total_overdue"],
            "notes": "Legal action initiated - lawsuit filed",
        }

    async def _setup_payment_plan(
        self,
        customer_id: str,
        total_amount: float,
        plan_type: str = "standard",
        **kwargs,
    ) -> Dict[str, Any]:
        """Set up payment plan"""
        try:
            # Get customer info
            customer = await self.customer_repo.get_customer(customer_id)
            if not customer:
                return {
                    "success": False,
                    "message": f"Customer {customer_id} not found",
                }

            # Validate plan type
            if plan_type not in self.credit_config["payment_plan_options"]:
                return {
                    "success": False,
                    "message": f"Invalid plan type. Choose from: {', '.join(self.credit_config['payment_plan_options'].keys())}",
                }

            plan_config = self.credit_config["payment_plan_options"][plan_type]

            # Calculate payment details
            term_months = kwargs.get("custom_term", plan_config["term"])
            interest_rate = kwargs.get("custom_interest", plan_config["interest"])

            # Calculate monthly payment
            if interest_rate > 0:
                # With interest
                monthly_rate = interest_rate / 12
                monthly_payment = (
                    total_amount
                    * (monthly_rate * (1 + monthly_rate) ** term_months)
                    / ((1 + monthly_rate) ** term_months - 1)
                )
                total_payable = monthly_payment * term_months
                total_interest = total_payable - total_amount
            else:
                # No interest
                monthly_payment = total_amount / term_months
                total_payable = total_amount
                total_interest = 0

            # Generate payment plan
            payment_plan = {
                "plan_id": await self._generate_transaction_id("PLN"),
                "customer_id": customer_id,
                "customer_name": customer.get("name"),
                "original_amount": total_amount,
                "plan_type": plan_type,
                "term_months": term_months,
                "interest_rate": interest_rate,
                "monthly_payment": monthly_payment,
                "total_payable": total_payable,
                "total_interest": total_interest,
                "start_date": datetime.now().isoformat(),
                "first_payment_date": (datetime.now() + timedelta(days=30)).isoformat(),
                "status": "active",
                "created_by": self.agent_id,
                "payment_schedule": [],
            }

            # Generate payment schedule
            current_date = datetime.now()
            for i in range(term_months):
                payment_date = current_date + timedelta(days=30 * (i + 1))
                payment_plan["payment_schedule"].append(
                    {
                        "payment_number": i + 1,
                        "due_date": payment_date.isoformat(),
                        "amount": monthly_payment,
                        "principal": (
                            (total_amount / term_months) if interest_rate == 0 else None
                        ),
                        "interest": (
                            (total_interest / term_months) if interest_rate > 0 else 0
                        ),
                        "status": "pending",
                    }
                )

            # Save payment plan
            await self.finance_repo.save_payment_plan(payment_plan)

            # Update customer credit status
            await self.customer_repo.update_customer_status(
                customer_id, "payment_plan_active"
            )

            return {
                "success": True,
                "message": f"Payment plan created for ${total_amount:,.2f} over {term_months} months",
                "payment_plan": payment_plan,
                "customer_notice": f"""Dear {customer.get('name')},

Your payment plan has been approved.

Details:
- Original Amount: ${total_amount:,.2f}
- Term: {term_months} months
- Monthly Payment: ${monthly_payment:,.2f}
- Total Payable: ${total_payable:,.2f}
- First Payment Due: {payment_plan['first_payment_date'][:10]}

Payments will be automatically deducted on the due date.

Thank you for working with us to resolve this matter.

Sincerely,
Credit Department
Beaver's Choice Paper Company""",
            }

        except Exception as e:
            logger.error(f"Payment plan setup failed: {e}")
            return {"success": False, "message": f"Payment plan setup error: {str(e)}"}

    async def _generate_risk_report(
        self, report_type: str = "portfolio", filters: Dict[str, Any] = None, **kwargs
    ) -> Dict[str, Any]:
        """Generate credit risk report"""
        try:
            filters = filters or {}

            if report_type == "portfolio":
                return await self._generate_portfolio_risk_report(filters)
            elif report_type == "delinquency":
                return await self._generate_delinquency_report(filters)
            elif report_type == "concentration":
                return await self._generate_concentration_report(filters)
            else:
                return {
                    "success": False,
                    "message": f"Unknown report type: {report_type}",
                }

        except Exception as e:
            logger.error(f"Risk report generation failed: {e}")
            return {"success": False, "message": f"Risk report error: {str(e)}"}

    async def _generate_delinquency_report(
        self, filters: Dict[str, Any]
    ) -> Dict[str, Any]:
        """Generate delinquency report for overdue accounts"""
        try:
            customers = await self.customer_repo.get_customers_with_credit()
            delinquency_data = []
            total_delinquent = 0
            total_overdue_amount = 0

            for customer in customers:
                overdue_invoices = await self.finance_repo.get_outstanding_invoices(
                    customer["customer_id"]
                )
                customer_overdue = 0
                max_days_overdue = 0
                for invoice in overdue_invoices:
                    if invoice.get("status") == "overdue":
                        due_date = datetime.fromisoformat(invoice["due_date"])
                        days_overdue = (datetime.now() - due_date).days
                        if days_overdue > 0:
                            customer_overdue += invoice["amount_due"]
                            max_days_overdue = max(max_days_overdue, days_overdue)
                if customer_overdue > 0:
                    delinquency_data.append(
                        {
                            "customer_id": customer["customer_id"],
                            "customer_name": customer.get("name"),
                            "total_overdue": customer_overdue,
                            "max_days_overdue": max_days_overdue,
                        }
                    )
                    total_delinquent += 1
                    total_overdue_amount += customer_overdue

            report = {
                "report_id": await self._generate_transaction_id("DELINQ"),
                "report_type": "delinquency",
                "generated_at": datetime.now().isoformat(),
                "total_delinquent_customers": total_delinquent,
                "total_overdue_amount": total_overdue_amount,
                "delinquency_details": delinquency_data,
                "summary": f"Delinquent customers: {total_delinquent}, Total overdue: ${total_overdue_amount:,.2f}",
            }

            await self.finance_repo.save_risk_report(report)

            return {
                "success": True,
                "message": "Delinquency report generated",
                "report": report,
            }
        except Exception as e:
            logger.error(f"Delinquency report generation failed: {e}")
            return {"success": False, "message": f"Delinquency report error: {str(e)}"}

    async def _generate_concentration_report(
        self, filters: Dict[str, Any]
    ) -> Dict[str, Any]:
        """Generate credit concentration risk report"""
        try:
            customers = await self.customer_repo.get_customers_with_credit()
            concentration_data = {}
            total_credit_extended = 0

            # Aggregate by industry or region (example: by industry)
            for customer in customers:
                industry = customer.get("industry", "Unknown")
                financial_info = await self._get_customer_financial_info(
                    customer["customer_id"]
                )
                credit_limit = financial_info.get("credit_limit", 0)
                total_credit_extended += credit_limit
                if industry not in concentration_data:
                    concentration_data[industry] = 0
                concentration_data[industry] += credit_limit

            # Calculate concentration percentages
            concentration_percentages = {
                k: (v / total_credit_extended * 100) if total_credit_extended > 0 else 0
                for k, v in concentration_data.items()
            }

            # Identify high concentration risks (e.g., >30% in one industry)
            high_concentration = [
                {"industry": k, "percentage": v}
                for k, v in concentration_percentages.items()
                if v > 30
            ]

            report = {
                "report_id": await self._generate_transaction_id("CONC"),
                "report_type": "concentration_risk",
                "generated_at": datetime.now().isoformat(),
                "concentration_by_industry": concentration_percentages,
                "high_concentration_risks": high_concentration,
                "summary": f"Industries with >30% of total credit: {', '.join([x['industry'] for x in high_concentration]) or 'None'}",
            }

            await self.finance_repo.save_risk_report(report)

            return {
                "success": True,
                "message": "Concentration risk report generated",
                "report": report,
            }
        except Exception as e:
            logger.error(f"Concentration report generation failed: {e}")
            return {
                "success": False,
                "message": f"Concentration report error: {str(e)}",
            }

    async def _generate_portfolio_risk_report(
        self, filters: Dict[str, Any]
    ) -> Dict[str, Any]:
        """Generate portfolio risk report"""
        # Get all customers with credit
        customers = await self.customer_repo.get_customers_with_credit()

        portfolio_data = {
            "total_customers": len(customers),
            "total_credit_extended": 0,
            "total_credit_used": 0,
            "risk_distribution": {"low": 0, "medium": 0, "high": 0, "reject": 0},
            "delinquency_stats": {
                "current": 0,
                "1_30_days": 0,
                "31_60_days": 0,
                "61_90_days": 0,
                "90_plus_days": 0,
            },
            "top_risks": [],
            "recommendations": [],
        }

        for customer in customers:
            # Get financial info
            financial_info = await self._get_customer_financial_info(
                customer["customer_id"]
            )

            if financial_info["found"]:
                portfolio_data["total_credit_extended"] += financial_info.get(
                    "credit_limit", 0
                )
                portfolio_data["total_credit_used"] += financial_info.get(
                    "credit_used", 0
                )

                # Calculate credit score
                score_result = await self._calculate_credit_score(
                    customer["customer_id"], include_external=False
                )
                if score_result["success"]:
                    score = score_result["score_details"]["final_score"]
                    risk_tier = self._determine_risk_tier(score)
                    portfolio_data["risk_distribution"][risk_tier] += 1

                # Check delinquency
                overdue_invoices = await self.finance_repo.get_outstanding_invoices(
                    customer["customer_id"]
                )
                for invoice in overdue_invoices:
                    if invoice.get("status") == "overdue":
                        due_date = datetime.fromisoformat(invoice["due_date"])
                        days_overdue = (datetime.now() - due_date).days

                        if days_overdue <= 30:
                            portfolio_data["delinquency_stats"]["1_30_days"] += invoice[
                                "amount_due"
                            ]
                        elif days_overdue <= 60:
                            portfolio_data["delinquency_stats"][
                                "31_60_days"
                            ] += invoice["amount_due"]
                        elif days_overdue <= 90:
                            portfolio_data["delinquency_stats"][
                                "61_90_days"
                            ] += invoice["amount_due"]
                        else:
                            portfolio_data["delinquency_stats"][
                                "90_plus_days"
                            ] += invoice["amount_due"]

                # Identify top risks
                utilization = (
                    financial_info.get("credit_used", 0)
                    / financial_info.get("credit_limit", 1)
                ) * 100
                if (
                    utilization > 90
                    or financial_info.get("payment_performance", 100) < 80
                ):
                    portfolio_data["top_risks"].append(
                        {
                            "customer_id": customer["customer_id"],
                            "customer_name": financial_info.get("customer_name"),
                            "credit_utilization": utilization,
                            "payment_performance": financial_info.get(
                                "payment_performance", 100
                            ),
                            "total_outstanding": financial_info.get(
                                "total_outstanding", 0
                            ),
                        }
                    )

        # Calculate utilization rate
        if portfolio_data["total_credit_extended"] > 0:
            utilization_rate = (
                portfolio_data["total_credit_used"]
                / portfolio_data["total_credit_extended"]
            ) * 100
        else:
            utilization_rate = 0

        portfolio_data["utilization_rate"] = utilization_rate

        # Generate recommendations
        if utilization_rate > 75:
            portfolio_data["recommendations"].append(
                "High portfolio utilization - consider tightening credit standards"
            )

        if portfolio_data["risk_distribution"]["high"] > len(customers) * 0.2:
            portfolio_data["recommendations"].append(
                "High proportion of high-risk customers - review credit policies"
            )

        if (
            portfolio_data["delinquency_stats"]["90_plus_days"]
            > portfolio_data["total_credit_extended"] * 0.05
        ):
            portfolio_data["recommendations"].append(
                "Significant 90+ day delinquencies - escalate collection efforts"
            )

        # Generate report
        report = {
            "report_id": await self._generate_transaction_id("RISK"),
            "report_type": "portfolio_risk",
            "generated_at": datetime.now().isoformat(),
            "period_covered": f"{datetime.now().strftime('%Y-%m')}",
            "portfolio_data": portfolio_data,
            "summary": f"""Portfolio Risk Report:
- Total Customers: {portfolio_data['total_customers']}
- Credit Extended: ${portfolio_data['total_credit_extended']:,.2f}
- Credit Used: ${portfolio_data['total_credit_used']:,.2f}
- Utilization Rate: {utilization_rate:.1f}%
- High Risk Customers: {portfolio_data['risk_distribution']['high']}
- Total Delinquencies: ${sum(portfolio_data['delinquency_stats'].values()):,.2f}
            """,
        }

        await self.finance_repo.save_risk_report(report)

        return {
            "success": True,
            "message": "Portfolio risk report generated",
            "report": report,
        }

    async def _handle_credit_dispute(
        self, customer_id: str, dispute_data: Dict[str, Any], **kwargs
    ) -> Dict[str, Any]:
        """Handle credit report dispute"""
        try:
            # Validate dispute
            required_fields = [
                "dispute_type",
                "disputed_item",
                "explanation",
                "supporting_docs",
            ]
            missing = [field for field in required_fields if field not in dispute_data]
            if missing:
                return {
                    "success": False,
                    "message": f"Missing required dispute fields: {', '.join(missing)}",
                }

            # Get customer info
            customer = await self.customer_repo.get_customer(customer_id)
            if not customer:
                return {
                    "success": False,
                    "message": f"Customer {customer_id} not found",
                }

            # Generate dispute case
            dispute_case = {
                "dispute_id": await self._generate_transaction_id("DIS"),
                "customer_id": customer_id,
                "customer_name": customer.get("name"),
                "dispute_type": dispute_data[
                    "dispute_type"
                ],  # incorrect_info, identity_theft, etc.
                "disputed_item": dispute_data["disputed_item"],
                "explanation": dispute_data["explanation"],
                "supporting_docs": dispute_data["supporting_docs"],
                "status": "received",
                "received_date": datetime.now().isoformat(),
                "assigned_to": self.agent_id,
                "resolution_deadline": (
                    datetime.now() + timedelta(days=30)
                ).isoformat(),
                "investigation_notes": [],
            }

            # Begin investigation
            investigation_result = await self._investigate_credit_dispute(dispute_case)

            dispute_case["investigation_result"] = investigation_result
            dispute_case["investigation_completed"] = datetime.now().isoformat()

            # Make determination
            if investigation_result.get("evidence_supports_dispute", False):
                dispute_case["status"] = "resolved_in_favor_of_customer"
                dispute_case["resolution"] = "correct_information"
                dispute_case["actions_taken"] = [
                    "credit_report_updated",
                    "customer_notified",
                ]

                # Update credit report
                await self._update_credit_report(
                    customer_id, dispute_data["disputed_item"], "corrected"
                )

            else:
                dispute_case["status"] = "resolved_no_change"
                dispute_case["resolution"] = "information_verified_correct"
                dispute_case["actions_taken"] = ["customer_notified"]

            dispute_case["resolved_date"] = datetime.now().isoformat()

            # Save dispute case
            await self.finance_repo.save_credit_dispute(dispute_case)

            return {
                "success": True,
                "message": f"Credit dispute {dispute_case['dispute_id']} resolved: {dispute_case['resolution']}",
                "dispute_case": dispute_case,
            }

        except Exception as e:
            logger.error(f"Credit dispute handling failed: {e}")
            return {"success": False, "message": f"Credit dispute error: {str(e)}"}

    async def _investigate_credit_dispute(
        self, dispute_case: Dict[str, Any]
    ) -> Dict[str, Any]:
        """Investigate credit dispute"""
        # This would involve reviewing documentation, verifying information, etc.
        # For now, simulate investigation

        await asyncio.sleep(2)  # Simulate investigation time

        # Simulate different outcomes based on dispute type
        dispute_type = dispute_case["dispute_type"]

        if dispute_type == "identity_theft":
            return {
                "evidence_supports_dispute": True,
                "findings": "Evidence of identity theft confirmed",
                "recommendation": "Correct credit report and flag account",
                "investigation_duration": "2 days",
            }
        elif dispute_type == "incorrect_info":
            # 50/50 chance for simulation
            import random

            if random.random() > 0.5:
                return {
                    "evidence_supports_dispute": True,
                    "findings": "Information verified as incorrect",
                    "recommendation": "Update credit report with correct information",
                    "investigation_duration": "3 days",
                }
            else:
                return {
                    "evidence_supports_dispute": False,
                    "findings": "Information verified as correct",
                    "recommendation": "Maintain current credit report",
                    "investigation_duration": "3 days",
                }
        else:
            return {
                "evidence_supports_dispute": False,
                "findings": "Insufficient evidence to support dispute",
                "recommendation": "Maintain current credit report",
                "investigation_duration": "2 days",
            }

    async def _update_credit_report(self, customer_id: str, item: str, action: str):
        """Update credit report"""
        # This would update the credit reporting system
        # For now, log the action
        logger.info(f"Credit report updated for {customer_id}: {item} -> {action}")
