# src/agents/finance/finance_base_agent.py
import json
import logging
from datetime import datetime, timedelta
from decimal import Decimal
from typing import Any, Dict, List, Optional

from src.utils.llm.prompt_templates import AgentRole

logger = logging.getLogger(__name__)

from src.agents.base.specialized_agent import SpecializedAgent
from src.core.schemas import Message
from src.database.repositories.customer_repository import CustomerRepository
from src.database.repositories.finance_repository import FinanceRepository
from src.utils.validation.business_rules import FinanceValidationRules


class FinanceBaseAgent(SpecializedAgent):
    """Base class for all finance-related agents with common financial operations"""

    def __init__(
        self,
        role: AgentRole,
        name: str = None,
        description: str = None,
        capabilities: List[str] = None,
        finance_repo: FinanceRepository = None,
        customer_repo: CustomerRepository = None,
        **kwargs,
    ):
        super().__init__(
            role=role,
            name=name,
            description=description,
            capabilities=capabilities,
            **kwargs,
        )

        self.finance_repo = finance_repo or FinanceRepository()
        self.customer_repo = customer_repo or CustomerRepository()
        self.validation_rules = FinanceValidationRules()

        # Financial configuration
        self.finance_config = {
            "tax_rate": 0.08,  # 8% sales tax
            "late_fee_percentage": 0.015,  # 1.5% per month
            "payment_terms": {"net_30": 30, "net_60": 60, "due_on_receipt": 0},
            "currency": "USD",
            "rounding_precision": 2,
        }

        # Initialize common finance tools
        self._initialize_finance_tools()

    def _initialize_finance_tools(self):
        """Initialize common finance tools for all finance agents"""
        self.add_tool(
            name="calculate_tax",
            tool_func=self._calculate_tax,
            description="Calculate sales tax for an amount",
        )

        self.add_tool(
            name="calculate_late_fee",
            tool_func=self._calculate_late_fee,
            description="Calculate late fee for overdue payment",
        )

        self.add_tool(
            name="format_currency",
            tool_func=self._format_currency,
            description="Format amount as currency string",
        )

        self.add_tool(
            name="validate_payment",
            tool_func=self._validate_payment,
            description="Validate payment information",
        )

        self.add_tool(
            name="generate_transaction_id",
            tool_func=self._generate_transaction_id,
            description="Generate unique transaction ID",
        )

    async def _calculate_tax(
        self, amount: float, tax_exempt: bool = False, **kwargs
    ) -> Dict[str, Any]:
        """Calculate tax for an amount"""
        try:
            if tax_exempt:
                return {
                    "amount": float(amount),
                    "tax_rate": 0.0,
                    "tax_amount": 0.0,
                    "total": float(amount),
                    "tax_exempt": True,
                }

            tax_rate = self.finance_config["tax_rate"]
            tax_amount = amount * tax_rate
            total = amount + tax_amount

            return {
                "amount": float(amount),
                "tax_rate": tax_rate,
                "tax_amount": float(tax_amount),
                "total": float(total),
                "tax_exempt": False,
            }
        except Exception as e:
            logger.error(f"Failed to calculate tax: {e}")
            raise

    async def _calculate_late_fee(
        self,
        amount_due: float,
        days_overdue: int,
        late_fee_rate: float = None,
        **kwargs,
    ) -> Dict[str, Any]:
        """Calculate late fee for overdue payment"""
        try:
            if days_overdue <= 0:
                return {
                    "amount_due": float(amount_due),
                    "days_overdue": days_overdue,
                    "late_fee_rate": 0.0,
                    "late_fee_amount": 0.0,
                    "total_due": float(amount_due),
                }

            rate = late_fee_rate or self.finance_config["late_fee_percentage"]

            # Calculate monthly fee (prorated for partial months)
            months_overdue = days_overdue / 30.0
            late_fee_amount = amount_due * rate * months_overdue

            # Cap at 25% of original amount
            max_fee = amount_due * 0.25
            late_fee_amount = min(late_fee_amount, max_fee)

            total_due = amount_due + late_fee_amount

            return {
                "amount_due": float(amount_due),
                "days_overdue": days_overdue,
                "late_fee_rate": rate,
                "late_fee_amount": float(late_fee_amount),
                "total_due": float(total_due),
            }
        except Exception as e:
            logger.error(f"Failed to calculate late fee: {e}")
            raise

    async def _format_currency(
        self, amount: float, currency: str = None, **kwargs
    ) -> str:
        """Format amount as currency string"""
        try:
            currency = currency or self.finance_config["currency"]
            precision = self.finance_config["rounding_precision"]

            if currency == "USD":
                return f"${amount:,.{precision}f}"
            elif currency == "EUR":
                return f"€{amount:,.{precision}f}"
            elif currency == "GBP":
                return f"£{amount:,.{precision}f}"
            else:
                return f"{amount:,.{precision}f} {currency}"
        except Exception as e:
            logger.error(f"Failed to format currency: {e}")
            return str(amount)

    async def _validate_payment(
        self, payment_data: Dict[str, Any], **kwargs
    ) -> Dict[str, Any]:
        """Validate payment information"""
        try:
            errors = []
            warnings = []

            # Required fields
            required_fields = ["amount", "payment_method", "customer_id"]
            for field in required_fields:
                if field not in payment_data:
                    errors.append(f"Missing required field: {field}")

            if errors:
                return {"valid": False, "errors": errors, "warnings": warnings}

            # Validate amount
            amount = payment_data.get("amount", 0)
            if amount <= 0:
                errors.append("Amount must be greater than 0")

            # Validate payment method
            payment_method = payment_data.get("payment_method", "").lower()
            valid_methods = ["credit_card", "bank_transfer", "check", "cash", "paypal"]
            if payment_method not in valid_methods:
                errors.append(
                    f"Invalid payment method. Must be one of: {', '.join(valid_methods)}"
                )

            # Validate credit card if applicable
            if payment_method == "credit_card":
                card_data = payment_data.get("card_details", {})
                if not card_data:
                    errors.append(
                        "Credit card details required for credit card payment"
                    )
                else:
                    # Validate card number
                    card_number = card_data.get("card_number", "")
                    if not self.validation_rules.validate_credit_card(card_number):
                        errors.append("Invalid credit card number")

                    # Validate expiration
                    exp_month = card_data.get("expiration_month", 0)
                    exp_year = card_data.get("expiration_year", 0)
                    if not self.validation_rules.validate_card_expiration(
                        exp_month, exp_year
                    ):
                        errors.append("Credit card expired or invalid expiration date")

            # Check for suspicious amount
            if amount > 100000:  # $100,000 threshold
                warnings.append("Large payment amount - may require manager approval")

            return {
                "valid": len(errors) == 0,
                "errors": errors,
                "warnings": warnings,
                "payment_method": payment_method,
                "amount": amount,
            }

        except Exception as e:
            logger.error(f"Payment validation failed: {e}")
            return {"valid": False, "errors": [f"Validation error: {str(e)}"]}

    async def _generate_transaction_id(self, prefix: str = "TRX", **kwargs) -> str:
        """Generate unique transaction ID"""
        timestamp = datetime.now().strftime("%Y%m%d%H%M%S")
        random_suffix = str(hash(timestamp))[-6:].replace("-", "X")
        return f"{prefix}{timestamp}{random_suffix}"

    async def _get_customer_financial_info(self, customer_id: str) -> Dict[str, Any]:
        """Get customer financial information"""
        try:
            customer = await self.customer_repo.get_customer(customer_id)
            if not customer:
                return {"found": False, "message": f"Customer {customer_id} not found"}

            # Get financial history
            payment_history = await self.finance_repo.get_payment_history(
                customer_id, limit=12
            )
            outstanding_invoices = await self.finance_repo.get_outstanding_invoices(
                customer_id
            )

            # Calculate metrics
            total_paid = sum(p.amount for p in payment_history)
            total_outstanding = sum(i.amount_due for i in outstanding_invoices)

            # Calculate payment performance
            on_time_payments = sum(
                1 for p in payment_history if not p.get("late", False)
            )
            payment_performance = (
                (on_time_payments / len(payment_history) * 100)
                if payment_history
                else 100
            )

            return {
                "found": True,
                "customer_id": customer_id,
                "customer_name": customer.get("name"),
                "customer_type": customer.get("customer_type", "individual"),
                "credit_limit": customer.get("credit_limit", 0),
                "credit_used": customer.get("credit_used", 0),
                "payment_terms": customer.get("payment_terms", "net_30"),
                "total_paid": total_paid,
                "total_outstanding": total_outstanding,
                "payment_performance": payment_performance,
                "outstanding_invoices": outstanding_invoices,
                "recent_payments": payment_history[:6],  # Last 6 payments
            }

        except Exception as e:
            logger.error(f"Failed to get customer financial info: {e}")
            return {
                "found": False,
                "message": f"Error retrieving customer financial information: {str(e)}",
            }
