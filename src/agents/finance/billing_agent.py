# src/agents/finance/billing_agent.py
import asyncio
import json
import logging
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional

from src.utils.llm.prompt_templates import AgentRole

logger = logging.getLogger(__name__)

from src.core.schemas import Message

from .finance_base_agent import FinanceBaseAgent


class BillingAgent(FinanceBaseAgent):
    """Agent responsible for billing, payment processing, and revenue management"""

    def __init__(self, finance_repo=None, customer_repo=None):
        super().__init__(
            role=AgentRole.BILLING,
            name="Billing Specialist",
            description="Handles payment processing, billing inquiries, and revenue management",
            capabilities=[
                "payment_processing",
                "billing_inquiries",
                "refund_processing",
                "revenue_reporting",
                "payment_reconciliation",
                "subscription_management",
            ],
            finance_repo=finance_repo,
            customer_repo=customer_repo,
        )

        # Billing-specific configuration
        self.billing_config = {
            "payment_gateways": {
                "stripe": {"enabled": True, "fee_percentage": 0.029, "fee_fixed": 0.30},
                "paypal": {"enabled": True, "fee_percentage": 0.029, "fee_fixed": 0.30},
                "bank_transfer": {
                    "enabled": True,
                    "fee_percentage": 0.0,
                    "fee_fixed": 0.0,
                },
            },
            "refund_policy": {
                "full_refund_days": 30,
                "partial_refund_days": 60,
                "restocking_fee": 0.10,  # 10% restocking fee after 30 days
            },
            "recurring_billing": {"monthly": True, "quarterly": True, "annually": True},
        }

        # Initialize billing-specific tools
        self._initialize_billing_tools()

        # Update system prompt for billing
        self.system_prompt = self._billing_system_prompt()

    def _billing_system_prompt(self) -> str:
        """Billing-specific system prompt"""
        return f"""{super()._default_system_prompt()}

You are a Billing Specialist for Beaver's Choice Paper Company.
Your responsibilities:
1. Process payments and handle billing inquiries
2. Generate and send invoices
3. Process refunds according to company policy
4. Manage recurring/subscription billing
5. Reconcile payments and generate revenue reports
6. Handle payment disputes and chargebacks

Payment Methods Accepted:
- Credit/Debit Cards (Visa, MasterCard, American Express)
- Bank Transfers (ACH, Wire)
- PayPal
- Company Checks

Key Policies:
- Full refunds within 30 days of purchase
- Partial refunds (minus 10% restocking fee) within 60 days
- Late fees apply after payment terms expire
- Payment terms: Net 30 for most customers

Always be professional, accurate, and compliant with financial regulations.
        """

    def _initialize_billing_tools(self):
        """Initialize billing-specific tools"""
        self.add_tool(
            name="process_payment",
            tool_func=self._process_payment,
            description="Process customer payment with validation and gateway integration",
        )

        self.add_tool(
            name="generate_receipt",
            tool_func=self._generate_receipt,
            description="Generate payment receipt with transaction details",
        )

        self.add_tool(
            name="process_refund",
            tool_func=self._process_refund,
            description="Process refund according to company policy",
        )

        self.add_tool(
            name="setup_recurring_billing",
            tool_func=self._setup_recurring_billing,
            description="Set up recurring billing for subscription or installment payments",
        )

        self.add_tool(
            name="generate_revenue_report",
            tool_func=self._generate_revenue_report,
            description="Generate revenue report for specified period",
        )

        self.add_tool(
            name="reconcile_payments",
            tool_func=self._reconcile_payments,
            description="Reconcile payments between system records and bank statements",
        )

        self.add_tool(
            name="handle_payment_dispute",
            tool_func=self._handle_payment_dispute,
            description="Handle payment disputes and chargebacks",
        )

    async def _process_payment(
        self,
        invoice_id: str,
        payment_data: Dict[str, Any],
        apply_late_fee: bool = True,
        **kwargs,
    ) -> Dict[str, Any]:
        """Process payment for an invoice"""
        try:
            # Get invoice details
            invoice = await self.finance_repo.get_invoice(invoice_id)
            if not invoice:
                return {"success": False, "message": f"Invoice {invoice_id} not found"}

            # Validate payment
            validation = await self._validate_payment(payment_data)
            if not validation["valid"]:
                return {
                    "success": False,
                    "message": "Payment validation failed",
                    "errors": validation["errors"],
                }

            # Calculate amount due with late fee if applicable
            amount_due = invoice.get("amount_due", 0)
            if apply_late_fee and invoice.get("status") == "overdue":
                due_date = datetime.fromisoformat(invoice.get("due_date"))
                days_overdue = (datetime.now() - due_date).days
                if days_overdue > 0:
                    late_fee_calc = await self._calculate_late_fee(
                        amount_due, days_overdue
                    )
                    amount_due = late_fee_calc["total_due"]

            # Check if payment amount matches
            payment_amount = payment_data.get("amount", 0)
            if abs(payment_amount - amount_due) > 0.01:  # Allow 1 cent tolerance
                return {
                    "success": False,
                    "message": f"Payment amount ${payment_amount:,.2f} does not match invoice amount ${amount_due:,.2f}",
                    "invoice_amount": amount_due,
                    "payment_amount": payment_amount,
                }

            # Process through payment gateway
            gateway = payment_data.get("payment_gateway", "stripe")
            gateway_config = self.billing_config["payment_gateways"].get(gateway)

            if not gateway_config or not gateway_config["enabled"]:
                return {
                    "success": False,
                    "message": f"Payment gateway '{gateway}' is not enabled",
                }

            # Simulate payment processing
            transaction_id = await self._generate_transaction_id("PAY")
            processing_fee = (
                payment_amount * gateway_config["fee_percentage"]
                + gateway_config["fee_fixed"]
            )

            # Create payment record
            payment_record = {
                "transaction_id": transaction_id,
                "invoice_id": invoice_id,
                "customer_id": invoice.get("customer_id"),
                "amount": payment_amount,
                "processing_fee": processing_fee,
                "net_amount": payment_amount - processing_fee,
                "payment_method": payment_data.get("payment_method"),
                "payment_gateway": gateway,
                "status": "completed",
                "processed_at": datetime.now().isoformat(),
                "card_last4": (
                    payment_data.get("card_details", {}).get("card_number", "")[-4:]
                    if payment_data.get("payment_method") == "credit_card"
                    else None
                ),
            }

            # Save payment
            await self.finance_repo.save_payment(payment_record)

            # Update invoice status
            await self.finance_repo.update_invoice_status(invoice_id, "paid")

            # Generate receipt
            receipt = await self._generate_receipt(transaction_id)

            return {
                "success": True,
                "message": f"Payment processed successfully for invoice {invoice_id}",
                "transaction_id": transaction_id,
                "receipt": receipt,
                "payment_details": payment_record,
                "gateway_fees": {
                    "percentage": gateway_config["fee_percentage"],
                    "fixed": gateway_config["fee_fixed"],
                    "total": processing_fee,
                },
            }

        except Exception as e:
            logger.error(f"Payment processing failed: {e}")
            return {"success": False, "message": f"Payment processing error: {str(e)}"}

    async def _generate_receipt(self, transaction_id: str, **kwargs) -> Dict[str, Any]:
        """Generate payment receipt"""
        try:
            # Get payment details
            payment = await self.finance_repo.get_payment(transaction_id)
            if not payment:
                return {"error": f"Payment {transaction_id} not found"}

            # Get invoice details
            invoice = await self.finance_repo.get_invoice(payment["invoice_id"])

            # Get customer details
            customer = await self.customer_repo.get_customer(payment["customer_id"])

            # Format receipt
            receipt = {
                "receipt_id": f"RCP{transaction_id[3:]}",
                "transaction_id": transaction_id,
                "date": payment["processed_at"],
                "customer": {
                    "id": customer.get("customer_id"),
                    "name": customer.get("name"),
                    "email": customer.get("email"),
                    "company": customer.get("company"),
                },
                "invoice": {
                    "id": invoice.get("invoice_id"),
                    "number": invoice.get("invoice_number"),
                    "date": invoice.get("invoice_date"),
                    "due_date": invoice.get("due_date"),
                },
                "payment": {
                    "amount": payment["amount"],
                    "method": payment["payment_method"],
                    "gateway": payment["payment_gateway"],
                    "processing_fee": payment["processing_fee"],
                    "net_amount": payment["net_amount"],
                },
                "items": invoice.get("items", []),
                "subtotal": invoice.get("subtotal", 0),
                "tax": invoice.get("tax", 0),
                "total": payment["amount"],
                "payment_status": "completed",
                "receipt_date": datetime.now().isoformat(),
                "company_info": {
                    "name": "Beaver's Choice Paper Company",
                    "address": "123 Paper Street, Portland, OR 97201",
                    "phone": "(503) 555-0123",
                    "email": "billing@beaverschoice.com",
                },
            }

            # Save receipt
            await self.finance_repo.save_receipt(receipt)

            return receipt

        except Exception as e:
            logger.error(f"Failed to generate receipt: {e}")
            return {"error": f"Receipt generation failed: {str(e)}"}

    async def _process_refund(
        self,
        transaction_id: str,
        refund_amount: float = None,
        reason: str = None,
        **kwargs,
    ) -> Dict[str, Any]:
        """Process refund for a payment"""
        try:
            # Get original payment
            payment = await self.finance_repo.get_payment(transaction_id)
            if not payment:
                return {
                    "success": False,
                    "message": f"Payment {transaction_id} not found",
                }

            original_amount = payment["amount"]

            # Determine refund amount
            if refund_amount is None:
                refund_amount = original_amount  # Full refund by default

            # Validate refund amount
            if refund_amount <= 0:
                return {
                    "success": False,
                    "message": "Refund amount must be greater than 0",
                }

            if refund_amount > original_amount:
                return {
                    "success": False,
                    "message": f"Refund amount ${refund_amount:,.2f} exceeds original payment ${original_amount:,.2f}",
                }

            # Check refund policy
            payment_date = datetime.fromisoformat(payment["processed_at"])
            days_since_payment = (datetime.now() - payment_date).days

            restocking_fee = 0
            if (
                days_since_payment
                > self.billing_config["refund_policy"]["full_refund_days"]
            ):
                if (
                    days_since_payment
                    <= self.billing_config["refund_policy"]["partial_refund_days"]
                ):
                    # Apply restocking fee
                    restocking_fee = (
                        refund_amount
                        * self.billing_config["refund_policy"]["restocking_fee"]
                    )
                    refund_amount -= restocking_fee
                else:
                    return {
                        "success": False,
                        "message": f"Refund period ({self.billing_config['refund_policy']['partial_refund_days']} days) has expired",
                    }

            # Check if refund has already been processed
            existing_refund = await self.finance_repo.get_refunds_by_payment(
                transaction_id
            )
            if existing_refund:
                total_refunded = sum(r["amount"] for r in existing_refund)
                if total_refunded + refund_amount > original_amount:
                    return {
                        "success": False,
                        "message": f"Total refunds would exceed original payment amount",
                    }

            # Generate refund ID
            refund_id = await self._generate_transaction_id("REF")

            # Create refund record
            refund_record = {
                "refund_id": refund_id,
                "transaction_id": transaction_id,
                "original_payment_id": transaction_id,
                "customer_id": payment["customer_id"],
                "amount": refund_amount,
                "restocking_fee": restocking_fee,
                "reason": reason or "Customer request",
                "status": "pending",
                "requested_at": datetime.now().isoformat(),
                "processed_by": self.agent_id,
            }

            # Process through payment gateway (simulated)
            gateway = payment["payment_gateway"]

            # Simulate gateway processing
            await asyncio.sleep(1)  # Simulate processing time

            refund_record["status"] = "completed"
            refund_record["processed_at"] = datetime.now().isoformat()
            refund_record["gateway_reference"] = f"REF_{transaction_id}"

            # Save refund
            await self.finance_repo.save_refund(refund_record)

            # Update invoice status if full refund
            if abs(refund_amount - original_amount) < 0.01:
                invoice_id = payment["invoice_id"]
                await self.finance_repo.update_invoice_status(invoice_id, "refunded")

            return {
                "success": True,
                "message": f"Refund processed successfully",
                "refund_id": refund_id,
                "refund_amount": refund_amount,
                "restocking_fee": restocking_fee,
                "original_amount": original_amount,
                "refund_details": refund_record,
            }

        except Exception as e:
            logger.error(f"Refund processing failed: {e}")
            return {"success": False, "message": f"Refund processing error: {str(e)}"}

    async def _setup_recurring_billing(
        self,
        customer_id: str,
        plan_data: Dict[str, Any],
        payment_method: Dict[str, Any],
        **kwargs,
    ) -> Dict[str, Any]:
        """Set up recurring billing/subscription"""
        try:
            # Validate customer
            customer = await self.customer_repo.get_customer(customer_id)
            if not customer:
                return {
                    "success": False,
                    "message": f"Customer {customer_id} not found",
                }

            # Validate plan
            required_plan_fields = ["plan_name", "amount", "interval", "start_date"]
            missing = [
                field for field in required_plan_fields if field not in plan_data
            ]
            if missing:
                return {
                    "success": False,
                    "message": f"Missing required plan fields: {', '.join(missing)}",
                }

            # Validate payment method
            payment_validation = await self._validate_payment(
                {
                    "amount": plan_data["amount"],
                    "payment_method": payment_method.get("type", "credit_card"),
                    "customer_id": customer_id,
                    "card_details": payment_method.get("card_details", {}),
                }
            )

            if not payment_validation["valid"]:
                return {
                    "success": False,
                    "message": "Payment method validation failed",
                    "errors": payment_validation["errors"],
                }

            # Generate subscription ID
            subscription_id = await self._generate_transaction_id("SUB")

            # Create subscription record
            subscription = {
                "subscription_id": subscription_id,
                "customer_id": customer_id,
                "plan_name": plan_data["plan_name"],
                "description": plan_data.get("description", ""),
                "amount": plan_data["amount"],
                "interval": plan_data["interval"],  # monthly, quarterly, annually
                "currency": self.finance_config["currency"],
                "start_date": plan_data["start_date"],
                "next_billing_date": plan_data["start_date"],
                "status": "active",
                "payment_method": payment_method["type"],
                "card_last4": (
                    payment_method.get("card_details", {}).get("card_number", "")[-4:]
                    if payment_method["type"] == "credit_card"
                    else None
                ),
                "created_at": datetime.now().isoformat(),
                "metadata": plan_data.get("metadata", {}),
            }

            # Calculate next billing date
            subscription["next_billing_date"] = self._calculate_next_billing_date(
                subscription["start_date"], subscription["interval"]
            )

            # Save subscription
            await self.finance_repo.save_subscription(subscription)

            # Process first payment
            first_payment = await self._process_subscription_payment(subscription_id)

            return {
                "success": True,
                "message": f"Recurring billing setup completed for {plan_data['plan_name']}",
                "subscription_id": subscription_id,
                "subscription_details": subscription,
                "first_payment": first_payment,
            }

        except Exception as e:
            logger.error(f"Recurring billing setup failed: {e}")
            return {
                "success": False,
                "message": f"Recurring billing setup error: {str(e)}",
            }

    def _calculate_next_billing_date(self, start_date: str, interval: str) -> str:
        """Calculate next billing date based on interval"""
        start = datetime.fromisoformat(start_date)

        if interval == "monthly":
            next_date = start + timedelta(days=30)
        elif interval == "quarterly":
            next_date = start + timedelta(days=90)
        elif interval == "annually":
            next_date = start + timedelta(days=365)
        else:
            next_date = start + timedelta(days=30)  # Default monthly

        return next_date.isoformat()

    async def _process_subscription_payment(
        self, subscription_id: str
    ) -> Dict[str, Any]:
        """Process subscription payment"""
        # This would integrate with a payment gateway in production
        # For now, simulate successful payment
        subscription = await self.finance_repo.get_subscription(subscription_id)

        if not subscription or subscription["status"] != "active":
            return {
                "success": False,
                "message": f"Subscription {subscription_id} not found or inactive",
            }

        # Generate invoice for subscription
        invoice = await self._generate_subscription_invoice(subscription)

        # Process payment
        payment_data = {
            "amount": subscription["amount"],
            "payment_method": subscription["payment_method"],
            "customer_id": subscription["customer_id"],
            "payment_gateway": "stripe",
        }

        payment_result = await self._process_payment(
            invoice["invoice_id"], payment_data, apply_late_fee=False
        )

        # Update next billing date
        if payment_result["success"]:
            next_date = self._calculate_next_billing_date(
                subscription["next_billing_date"], subscription["interval"]
            )
            await self.finance_repo.update_subscription_next_date(
                subscription_id, next_date
            )

        return payment_result

    async def _generate_subscription_invoice(
        self, subscription: Dict[str, Any]
    ) -> Dict[str, Any]:
        """Generate invoice for subscription"""
        invoice_data = {
            "customer_id": subscription["customer_id"],
            "invoice_type": "subscription",
            "subscription_id": subscription["subscription_id"],
            "items": [
                {
                    "description": f"Subscription: {subscription['plan_name']}",
                    "quantity": 1,
                    "unit_price": subscription["amount"],
                    "total": subscription["amount"],
                }
            ],
            "subtotal": subscription["amount"],
            "tax": subscription["amount"] * self.finance_config["tax_rate"],
            "total": subscription["amount"] * (1 + self.finance_config["tax_rate"]),
            "due_date": subscription["next_billing_date"],
            "notes": f"Automatic subscription payment for {subscription['plan_name']}",
        }

        # Generate invoice using invoice agent
        from .invoice_agent import InvoiceAgent

        invoice_agent = InvoiceAgent()
        invoice_result = await invoice_agent._generate_invoice(invoice_data)

        return invoice_result

    async def _generate_revenue_report(
        self, start_date: str, end_date: str, report_type: str = "detailed", **kwargs
    ) -> Dict[str, Any]:
        """Generate revenue report"""
        try:
            # Get payments in date range
            payments = await self.finance_repo.get_payments_by_date_range(
                start_date, end_date
            )

            if not payments:
                return {
                    "success": False,
                    "message": f"No payments found between {start_date} and {end_date}",
                }

            # Calculate totals
            total_revenue = sum(p["amount"] for p in payments)
            total_fees = sum(p.get("processing_fee", 0) for p in payments)
            net_revenue = total_revenue - total_fees

            # Group by payment method
            by_method = {}
            for payment in payments:
                method = payment["payment_method"]
                if method not in by_method:
                    by_method[method] = {"count": 0, "amount": 0, "fees": 0}
                by_method[method]["count"] += 1
                by_method[method]["amount"] += payment["amount"]
                by_method[method]["fees"] += payment.get("processing_fee", 0)

            # Group by gateway
            by_gateway = {}
            for payment in payments:
                gateway = payment["payment_gateway"]
                if gateway not in by_gateway:
                    by_gateway[gateway] = {"count": 0, "amount": 0, "fees": 0}
                by_gateway[gateway]["count"] += 1
                by_gateway[gateway]["amount"] += payment["amount"]
                by_gateway[gateway]["fees"] += payment.get("processing_fee", 0)

            # Daily breakdown
            daily_breakdown = {}
            for payment in payments:
                date = payment["processed_at"][:10]  # YYYY-MM-DD
                if date not in daily_breakdown:
                    daily_breakdown[date] = {"count": 0, "amount": 0}
                daily_breakdown[date]["count"] += 1
                daily_breakdown[date]["amount"] += payment["amount"]

            # Calculate growth if we have previous period data
            growth_rate = None
            if kwargs.get("compare_previous"):
                previous_start = (
                    datetime.fromisoformat(start_date) - timedelta(days=30)
                ).isoformat()[:10]
                previous_end = (
                    datetime.fromisoformat(end_date) - timedelta(days=30)
                ).isoformat()[:10]
                previous_payments = await self.finance_repo.get_payments_by_date_range(
                    previous_start, previous_end
                )
                previous_revenue = (
                    sum(p["amount"] for p in previous_payments)
                    if previous_payments
                    else 0
                )

                if previous_revenue > 0:
                    growth_rate = (
                        (total_revenue - previous_revenue) / previous_revenue
                    ) * 100

            report = {
                "report_id": await self._generate_transaction_id("RPT"),
                "period": {"start_date": start_date, "end_date": end_date},
                "summary": {
                    "total_payments": len(payments),
                    "total_revenue": total_revenue,
                    "total_processing_fees": total_fees,
                    "net_revenue": net_revenue,
                    "average_transaction": (
                        total_revenue / len(payments) if payments else 0
                    ),
                    "revenue_growth": growth_rate,
                },
                "breakdown": {
                    "by_payment_method": by_method,
                    "by_payment_gateway": by_gateway,
                    "daily": daily_breakdown,
                },
                "generated_at": datetime.now().isoformat(),
                "generated_by": self.agent_id,
                "report_type": report_type,
            }

            # Add detailed transactions if requested
            if report_type == "detailed":
                report["transactions"] = payments[:100]  # Limit to 100 transactions

            # Save report
            await self.finance_repo.save_revenue_report(report)

            return {
                "success": True,
                "message": f"Revenue report generated for {start_date} to {end_date}",
                "report": report,
            }

        except Exception as e:
            logger.error(f"Revenue report generation failed: {e}")
            return {"success": False, "message": f"Revenue report error: {str(e)}"}

    async def _reconcile_payments(
        self,
        bank_statement_data: List[Dict[str, Any]],
        start_date: str,
        end_date: str,
        **kwargs,
    ) -> Dict[str, Any]:
        """Reconcile payments with bank statements"""
        try:
            # Get system payments
            system_payments = await self.finance_repo.get_payments_by_date_range(
                start_date, end_date
            )

            # Create mapping for comparison
            system_map = {}
            for payment in system_payments:
                key = f"{payment['transaction_id']}_{payment['amount']:.2f}"
                system_map[key] = {
                    "source": "system",
                    "data": payment,
                    "matched": False,
                }

            bank_map = {}
            for bank_tx in bank_statement_data:
                # Extract key from bank transaction
                amount = bank_tx.get("amount", 0)
                description = bank_tx.get("description", "")

                # Try to extract transaction ID from description
                import re

                tx_id_match = re.search(r"TRX\d+", description)
                if tx_id_match:
                    key = f"{tx_id_match.group()}_{amount:.2f}"
                else:
                    # Use amount and date as key
                    date = bank_tx.get("date", "")[:10]
                    key = f"{date}_{amount:.2f}"

                bank_map[key] = {"source": "bank", "data": bank_tx, "matched": False}

            # Find matches
            matches = []
            for key in list(system_map.keys()):
                if key in bank_map:
                    matches.append(
                        {
                            "system": system_map[key]["data"],
                            "bank": bank_map[key]["data"],
                            "match_key": key,
                        }
                    )
                    system_map[key]["matched"] = True
                    bank_map[key]["matched"] = True

            # Find unmatched
            unmatched_system = [
                v["data"] for v in system_map.values() if not v["matched"]
            ]
            unmatched_bank = [v["data"] for v in bank_map.values() if not v["matched"]]

            # Calculate totals
            system_total = sum(p["amount"] for p in system_payments)
            bank_total = sum(tx["amount"] for tx in bank_statement_data)
            matched_total = sum(m["system"]["amount"] for m in matches)

            reconciliation = {
                "reconciliation_id": await self._generate_transaction_id("REC"),
                "period": {"start_date": start_date, "end_date": end_date},
                "summary": {
                    "system_total": system_total,
                    "bank_total": bank_total,
                    "difference": system_total - bank_total,
                    "matched_total": matched_total,
                    "match_percentage": (
                        (matched_total / system_total * 100) if system_total > 0 else 0
                    ),
                    "system_count": len(system_payments),
                    "bank_count": len(bank_statement_data),
                    "matched_count": len(matches),
                },
                "matches": matches[:50],  # Limit matches in response
                "unmatched": {
                    "system": unmatched_system[:20],
                    "bank": unmatched_bank[:20],
                },
                "reconciled_at": datetime.now().isoformat(),
                "status": (
                    "completed"
                    if len(unmatched_system) == 0 and len(unmatched_bank) == 0
                    else "needs_review"
                ),
            }

            # Save reconciliation
            await self.finance_repo.save_reconciliation(reconciliation)

            return {
                "success": True,
                "message": f"Reconciliation completed with {len(matches)} matches",
                "reconciliation": reconciliation,
            }

        except Exception as e:
            logger.error(f"Payment reconciliation failed: {e}")
            return {"success": False, "message": f"Reconciliation error: {str(e)}"}

    async def _handle_payment_dispute(
        self, transaction_id: str, dispute_data: Dict[str, Any], **kwargs
    ) -> Dict[str, Any]:
        """Handle payment dispute/chargeback"""
        try:
            # Get payment details
            payment = await self.finance_repo.get_payment(transaction_id)
            if not payment:
                return {
                    "success": False,
                    "message": f"Payment {transaction_id} not found",
                }

            # Validate dispute data
            required_fields = ["reason", "dispute_type", "customer_explanation"]
            missing = [field for field in required_fields if field not in dispute_data]
            if missing:
                return {
                    "success": False,
                    "message": f"Missing required dispute fields: {', '.join(missing)}",
                }

            # Generate dispute ID
            dispute_id = await self._generate_transaction_id("DSP")

            # Create dispute record
            dispute_record = {
                "dispute_id": dispute_id,
                "transaction_id": transaction_id,
                "customer_id": payment["customer_id"],
                "amount": payment["amount"],
                "reason": dispute_data["reason"],
                "dispute_type": dispute_data[
                    "dispute_type"
                ],  # chargeback, inquiry, retrieval
                "customer_explanation": dispute_data["customer_explanation"],
                "status": "received",
                "received_date": datetime.now(timezone.utc).isoformat(),
                "due_date": (
                    datetime.now(timezone.utc) + timedelta(days=30)
                ).isoformat(),  # Typically 30 days to respond
                "evidence_required": True,
                "assigned_to": self.agent_id,
            }

            # Check if we have evidence
            invoice = await self.finance_repo.get_invoice(payment["invoice_id"])
            customer = await self.customer_repo.get_customer(payment["customer_id"])

            evidence = []
            if invoice:
                evidence.append(
                    {
                        "type": "invoice",
                        "description": f"Invoice {invoice.get('invoice_number')}",
                        "date": invoice.get("invoice_date"),
                        "amount": invoice.get("total"),
                    }
                )

            if customer:
                evidence.append(
                    {
                        "type": "customer_history",
                        "description": f"Customer since {customer.get('created_at', 'unknown')}",
                        "purchase_count": customer.get("order_count", 0),
                    }
                )

            # Check delivery proof if available
            if invoice and invoice.get("order_id"):
                # This would check logistics system in production
                evidence.append(
                    {
                        "type": "delivery_proof",
                        "description": "Order fulfillment record",
                        "status": "to_be_verified",
                    }
                )

            dispute_record["evidence"] = evidence
            dispute_record["evidence_count"] = len(evidence)

            # Save dispute
            await self.finance_repo.save_dispute(dispute_record)

            # Update payment status
            await self.finance_repo.update_payment_status(transaction_id, "disputed")

            # Generate response strategy based on evidence
            if len(evidence) >= 3:
                strategy = "contest_with_evidence"
                confidence = "high"
            elif len(evidence) >= 1:
                strategy = "negotiate_settlement"
                confidence = "medium"
            else:
                strategy = "accept_dispute"
                confidence = "low"

            response_plan = {
                "strategy": strategy,
                "confidence": confidence,
                "recommended_actions": [
                    "Gather all relevant documentation",
                    "Prepare evidence package",
                    "Submit response before due date",
                ],
                "timeline": {
                    "evidence_gathering": 7,  # days
                    "response_preparation": 3,
                    "submission": 1,
                },
            }

            return {
                "success": True,
                "message": f"Dispute {dispute_id} recorded for transaction {transaction_id}",
                "dispute_id": dispute_id,
                "dispute_details": dispute_record,
                "response_plan": response_plan,
                "next_steps": [
                    "Review evidence and gather additional documentation",
                    "Prepare formal response",
                    "Submit to payment gateway within deadline",
                ],
            }

        except Exception as e:
            logger.error(f"Dispute handling failed: {e}")
            return {"success": False, "message": f"Dispute handling error: {str(e)}"}
