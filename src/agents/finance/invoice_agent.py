# src/agents/finance/invoice_agent.py
import json
import logging
from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional

from src.core.schemas import Message
from src.external.email_service import EmailService
from src.utils.llm.prompt_templates import AgentRole

from .finance_base_agent import FinanceBaseAgent

logger = logging.getLogger(__name__)


class InvoiceAgent(FinanceBaseAgent):
    """Agent responsible for invoice generation, management, and tracking"""

    def __init__(
        self, finance_repo=None, customer_repo=None, email_service: EmailService = None
    ):
        super().__init__(
            role=AgentRole.INVOICE,
            name="Invoice Manager",
            description="Handles invoice generation, distribution, tracking, and reporting",
            capabilities=[
                "invoice_generation",
                "invoice_distribution",
                "payment_tracking",
                "aging_report",
                "reminder_management",
                "tax_compliance",
            ],
            finance_repo=finance_repo,
            customer_repo=customer_repo,
        )

        self.email_service = email_service or EmailService()

        # Invoice configuration
        self.invoice_config = {
            "numbering_format": "INV-{year}{month}-{sequence:04d}",
            "payment_terms": {
                "net_30": 30,
                "net_15": 15,
                "due_on_receipt": 0,
                "net_60": 60,
            },
            "reminder_schedule": {
                "reminder_1": {"days_before": 7, "type": "friendly"},
                "reminder_2": {"days_after": 7, "type": "formal"},
                "reminder_3": {"days_after": 14, "type": "urgent"},
                "final_notice": {"days_after": 21, "type": "final"},
            },
            "default_notes": "Thank you for your business. Please remit payment by the due date.",
            "company_info": {
                "name": "Beaver's Choice Paper Company",
                "address": "123 Paper Street, Portland, OR 97201",
                "phone": "(503) 555-0123",
                "email": "invoices@beaverschoice.com",
                "website": "www.beaverschoice.com",
                "tax_id": "93-1234567",
            },
        }

        # Initialize invoice-specific tools
        self._initialize_invoice_tools()

        # Update system prompt for invoices
        self.system_prompt = self._invoice_system_prompt()

    def _invoice_system_prompt(self) -> str:
        """Invoice-specific system prompt"""
        return f"""{super()._default_system_prompt()}

You are an Invoice Manager for Beaver's Choice Paper Company.
Your responsibilities:
1. Generate accurate and professional invoices
2. Distribute invoices to customers via appropriate channels
3. Track invoice status and payments
4. Generate aging reports and follow up on overdue invoices
5. Manage invoice reminders and notifications
6. Ensure tax compliance on all invoices

Invoice Details:
- Standard payment terms: Net 30 days
- Accepted payment methods: Credit Card, Bank Transfer, Check
- Late fee: 1.5% per month after due date
- Tax: 8% sales tax (unless tax exempt)

Always ensure invoices are accurate, professional, and compliant with regulations.
        """

    def _initialize_invoice_tools(self):
        """Initialize invoice-specific tools"""
        self.add_tool(
            name="generate_invoice",
            tool_func=self._generate_invoice,
            description="Generate invoice from order or quote data",
        )

        self.add_tool(
            name="send_invoice",
            tool_func=self._send_invoice,
            description="Send invoice to customer via email or other channels",
        )

        self.add_tool(
            name="get_invoice_status",
            tool_func=self._get_invoice_status,
            description="Get current status and payment details for invoice",
        )

        self.add_tool(
            name="generate_aging_report",
            tool_func=self._generate_aging_report,
            description="Generate accounts receivable aging report",
        )

        self.add_tool(
            name="send_reminder",
            tool_func=self._send_reminder,
            description="Send payment reminder for overdue invoice",
        )

        self.add_tool(
            name="apply_credit_memo",
            tool_func=self._apply_credit_memo,
            description="Apply credit memo to invoice",
        )

        self.add_tool(
            name="void_invoice",
            tool_func=self._void_invoice,
            description="Void or cancel invoice",
        )

        self.add_tool(
            name="generate_invoice_batch",
            tool_func=self._generate_invoice_batch,
            description="Generate multiple invoices in batch",
        )

    async def _generate_invoice(
        self, invoice_data: Dict[str, Any], **kwargs
    ) -> Dict[str, Any]:
        """Generate invoice from data"""
        try:
            # Validate required data
            required_fields = ["customer_id", "items", "invoice_date"]
            missing = [field for field in required_fields if field not in invoice_data]
            if missing:
                return {
                    "success": False,
                    "message": f"Missing required invoice fields: {', '.join(missing)}",
                }

            # Get customer info
            customer = await self.customer_repo.get_customer(
                invoice_data["customer_id"]
            )
            if not customer:
                return {
                    "success": False,
                    "message": f"Customer {invoice_data['customer_id']} not found",
                }

            # Get next invoice number
            invoice_number = await self._get_next_invoice_number()

            # Calculate totals
            items = invoice_data["items"]
            subtotal = sum(item.get("total", 0) for item in items)

            # Calculate tax
            tax_exempt = customer.get("tax_exempt", False)
            tax_calculation = await self._calculate_tax(subtotal, tax_exempt)

            # Determine due date
            payment_terms = invoice_data.get(
                "payment_terms", customer.get("payment_terms", "net_30")
            )
            terms_days = self.invoice_config["payment_terms"].get(payment_terms, 30)

            invoice_date = datetime.fromisoformat(invoice_data["invoice_date"])
            due_date = invoice_date + timedelta(days=terms_days)

            # Create invoice
            invoice = {
                "invoice_id": await self._generate_transaction_id("INV"),
                "invoice_number": invoice_number,
                "customer_id": invoice_data["customer_id"],
                "customer_info": {
                    "name": customer.get("name"),
                    "company": customer.get("company"),
                    "address": customer.get("billing_address", {}),
                    "email": customer.get("email"),
                    "phone": customer.get("phone"),
                },
                "invoice_date": invoice_date.isoformat(),
                "due_date": due_date.isoformat(),
                "payment_terms": payment_terms,
                "items": items,
                "subtotal": subtotal,
                "tax": tax_calculation["tax_amount"],
                "total": tax_calculation["total"],
                "amount_due": tax_calculation["total"],
                "tax_exempt": tax_exempt,
                "tax_rate": tax_calculation["tax_rate"],
                "status": "issued",
                "notes": invoice_data.get(
                    "notes", self.invoice_config["default_notes"]
                ),
                "company_info": self.invoice_config["company_info"],
                "created_at": datetime.now().isoformat(),
                "created_by": self.agent_id,
                "metadata": invoice_data.get("metadata", {}),
            }

            # Add PO number if provided
            if invoice_data.get("po_number"):
                invoice["po_number"] = invoice_data["po_number"]

            # Save invoice
            await self.finance_repo.save_invoice(invoice)

            # Update customer's outstanding balance
            await self.customer_repo.update_outstanding_balance(
                invoice_data["customer_id"], invoice["total"]
            )

            return {
                "success": True,
                "message": f"Invoice {invoice_number} generated successfully",
                "invoice": invoice,
                "next_steps": [
                    "Review invoice for accuracy",
                    "Send to customer",
                    "Update accounting system",
                ],
            }

        except Exception as e:
            logger.error(f"Invoice generation failed: {e}")
            return {"success": False, "message": f"Invoice generation error: {str(e)}"}

    async def _get_next_invoice_number(self) -> str:
        """Get next invoice number in sequence"""
        try:
            # Get last invoice number
            last_invoice = await self.finance_repo.save_invoice()

            if not last_invoice:
                # First invoice
                sequence = 1
            else:
                # Extract sequence from last invoice number
                import re

                last_number = last_invoice.get("invoice_number", "")
                match = re.search(r"(\d{4})$", last_number)
                if match:
                    sequence = int(match.group(1)) + 1
                else:
                    sequence = 1

            # Format invoice number
            now = datetime.now()
            invoice_number = self.invoice_config["numbering_format"].format(
                year=now.strftime("%Y"), month=now.strftime("%m"), sequence=sequence
            )

            return invoice_number

        except Exception as e:
            logger.error(f"Failed to generate invoice number: {e}")
            # Fallback
            return f"INV-{datetime.now().strftime('%Y%m%d')}-{int(datetime.now().timestamp()) % 10000:04d}"

    async def _send_invoice(
        self, invoice_id: str, delivery_method: str = "email", **kwargs
    ) -> Dict[str, Any]:
        """Send invoice to customer"""
        try:
            # Get invoice
            invoice = await self.finance_repo.get_invoice(invoice_id)
            if not invoice:
                return {"success": False, "message": f"Invoice {invoice_id} not found"}

            # Get customer
            customer = await self.customer_repo.get_customer(invoice["customer_id"])
            if not customer:
                return {
                    "success": False,
                    "message": f"Customer {invoice['customer_id']} not found",
                }

            # Prepare invoice for delivery
            invoice_formatted = await self._format_invoice_for_delivery(invoice)

            # Send via chosen method
            if delivery_method == "email":
                result = await self._send_invoice_email(
                    invoice, customer, invoice_formatted
                )
            elif delivery_method == "portal":
                result = await self._upload_to_customer_portal(
                    invoice, customer, invoice_formatted
                )
            elif delivery_method == "mail":
                result = await self._send_invoice_mail(
                    invoice, customer, invoice_formatted
                )
            else:
                return {
                    "success": False,
                    "message": f"Unknown delivery method: {delivery_method}",
                }

            # Update invoice status
            if result["success"]:
                await self.finance_repo.update_invoice_status(invoice_id, "sent")
                invoice["status"] = "sent"
                invoice["sent_date"] = datetime.now().isoformat()
                invoice["delivery_method"] = delivery_method
                invoice["delivery_reference"] = result.get("reference")

                await self.finance_repo.update_invoice(invoice_id, invoice)

            return result

        except Exception as e:
            logger.error(f"Invoice sending failed: {e}")
            return {"success": False, "message": f"Invoice sending error: {str(e)}"}

    async def _format_invoice_for_delivery(
        self, invoice: Dict[str, Any]
    ) -> Dict[str, Any]:
        """Format invoice for delivery"""
        # Format dates
        invoice_date = datetime.fromisoformat(invoice["invoice_date"])
        due_date = datetime.fromisoformat(invoice["due_date"])

        # Format currency
        formatted_invoice = {
            "invoice_number": invoice["invoice_number"],
            "invoice_date": invoice_date.strftime("%B %d, %Y"),
            "due_date": due_date.strftime("%B %d, %Y"),
            "customer": invoice["customer_info"],
            "company": invoice["company_info"],
            "items": [],
            "totals": {
                "subtotal": await self._format_currency(invoice["subtotal"]),
                "tax": await self._format_currency(invoice["tax"]),
                "total": await self._format_currency(invoice["total"]),
                "amount_due": await self._format_currency(invoice["amount_due"]),
            },
            "payment_terms": invoice["payment_terms"].replace("_", " ").title(),
            "notes": invoice.get("notes", ""),
            "payment_instructions": """Payment Methods:
1. Credit Card: https://pay.beaverschoice.com
2. Bank Transfer:
   Bank: First National Bank
   Account: 123456789
   Routing: 021000021
3. Check:
   Payable to: Beaver's Choice Paper Company
   Mail to: 123 Paper Street, Portland, OR 97201""",
        }

        # Format items
        for item in invoice["items"]:
            formatted_item = {
                "description": item.get("description", ""),
                "quantity": item.get("quantity", 1),
                "unit_price": await self._format_currency(item.get("unit_price", 0)),
                "total": await self._format_currency(item.get("total", 0)),
            }
            formatted_invoice["items"].append(formatted_item)

        return formatted_invoice

    async def _send_invoice_email(
        self,
        invoice: Dict[str, Any],
        customer: Dict[str, Any],
        formatted_invoice: Dict[str, Any],
    ) -> Dict[str, Any]:
        """Send invoice via email"""
        try:
            # Prepare email
            subject = f"Invoice {invoice['invoice_number']} from Beaver's Choice Paper Company"

            # Generate HTML email body
            body = await self._generate_invoice_email_body(formatted_invoice)

            # Send email
            email_result = await self.email_service.send_email(
                to_email=customer.get("email"),
                subject=subject,
                html_body=body,
                attachments=[
                    {
                        "filename": f"Invoice_{invoice['invoice_number']}.pdf",
                        "content": await self._generate_invoice_pdf(formatted_invoice),
                    }
                ],
            )

            return {
                "success": email_result.get("success", False),
                "message": f"Invoice emailed to {customer.get('email')}",
                "reference": email_result.get("message_id"),
                "delivery_details": email_result,
            }

        except Exception as e:
            logger.error(f"Invoice email failed: {e}")
            return {"success": False, "message": f"Email sending error: {str(e)}"}

    async def _generate_invoice_email_body(self, invoice: Dict[str, Any]) -> str:
        """Generate HTML email body for invoice"""
        html = f"""
        <!DOCTYPE html>
        <html>
        <head>
            <style>
                body {{ font-family: Arial, sans-serif; line-height: 1.6; color: #333; }}
                .invoice-container {{ max-width: 800px; margin: 0 auto; padding: 20px; }}
                .header {{ border-bottom: 2px solid #2c5282; padding-bottom: 20px; margin-bottom: 30px; }}
                .company-info {{ color: #2c5282; }}
                .invoice-details {{ background: #f7fafc; padding: 20px; border-radius: 5px; margin: 20px 0; }}
                .totals {{ background: #edf2f7; padding: 15px; border-radius: 5px; margin-top: 20px; }}
                table {{ width: 100%; border-collapse: collapse; margin: 20px 0; }}
                th {{ background: #2c5282; color: white; padding: 10px; text-align: left; }}
                td {{ padding: 10px; border-bottom: 1px solid #e2e8f0; }}
                .due-date {{ color: #c53030; font-weight: bold; }}
            </style>
        </head>
        <body>
            <div class="invoice-container">
                <div class="header">
                    <h1>INVOICE</h1>
                    <div class="company-info">
                        <h2>{invoice['company']['name']}</h2>
                        <p>{invoice['company']['address']}</p>
                        <p>Phone: {invoice['company']['phone']} | Email: {invoice['company']['email']}</p>
                    </div>
                </div>
                
                <div class="invoice-details">
                    <p><strong>Invoice #:</strong> {invoice['invoice_number']}</p>
                    <p><strong>Date:</strong> {invoice['invoice_date']}</p>
                    <p><strong>Due Date:</strong> <span class="due-date">{invoice['due_date']}</span></p>
                    <p><strong>Payment Terms:</strong> {invoice['payment_terms']}</p>
                </div>
                
                <div>
                    <h3>Bill To:</h3>
                    <p><strong>{invoice['customer']['name']}</strong><br>
                    {invoice['customer']['company']}<br>
                    {invoice['customer']['address'].get('street', '')}<br>
                    {invoice['customer']['address'].get('city', '')}, {invoice['customer']['address'].get('state', '')} {invoice['customer']['address'].get('zip', '')}
                    </p>
                </div>
                
                <table>
                    <thead>
                        <tr>
                            <th>Description</th>
                            <th>Quantity</th>
                            <th>Unit Price</th>
                            <th>Total</th>
                        </tr>
                    </thead>
                    <tbody>
        """

        for item in invoice["items"]:
            html += f"""
                        <tr>
                            <td>{item['description']}</td>
                            <td>{item['quantity']}</td>
                            <td>{item['unit_price']}</td>
                            <td>{item['total']}</td>
                        </tr>
            """

        html += f"""
                    </tbody>
                </table>
                
                <div class="totals">
                    <p><strong>Subtotal:</strong> {invoice['totals']['subtotal']}</p>
                    <p><strong>Tax:</strong> {invoice['totals']['tax']}</p>
                    <h3>Total Amount Due: {invoice['totals']['amount_due']}</h3>
                </div>
                
                <div>
                    <h3>Payment Instructions:</h3>
                    <p>{invoice['payment_instructions']}</p>
                </div>
                
                <div>
                    <p>{invoice['notes']}</p>
                </div>
                
                <div style="margin-top: 40px; padding-top: 20px; border-top: 1px solid #e2e8f0;">
                    <p>Thank you for your business!</p>
                    <p><strong>{invoice['company']['name']}</strong></p>
                </div>
            </div>
        </body>
        </html>
        """

        return html

    async def _generate_invoice_pdf(self, invoice: Dict[str, Any]) -> bytes:
        """Generate PDF version of invoice"""
        # In production, this would use a PDF generation library
        # For now, return mock PDF data
        return b"Mock PDF content for invoice"

    async def _upload_to_customer_portal(
        self,
        invoice: Dict[str, Any],
        customer: Dict[str, Any],
        formatted_invoice: Dict[str, Any],
    ) -> Dict[str, Any]:
        """Upload invoice to customer portal"""
        # This would integrate with customer portal API
        # For now, simulate success
        portal_reference = f"PORTAL-{invoice['invoice_number']}"

        return {
            "success": True,
            "message": f"Invoice uploaded to customer portal",
            "reference": portal_reference,
            "portal_url": f"https://portal.beaverschoice.com/invoices/{invoice['invoice_id']}",
            "customer_notified": True,
        }

    async def _send_invoice_mail(
        self,
        invoice: Dict[str, Any],
        customer: Dict[str, Any],
        formatted_invoice: Dict[str, Any],
    ) -> Dict[str, Any]:
        """Send invoice via physical mail"""
        # This would integrate with mail service API
        # For now, simulate success
        tracking_number = f"MAIL{datetime.now().strftime('%Y%m%d%H%M%S')}"

        return {
            "success": True,
            "message": f"Invoice sent via mail with tracking {tracking_number}",
            "reference": tracking_number,
            "estimated_delivery": (datetime.now() + timedelta(days=3)).isoformat(),
            "mailing_address": customer.get("billing_address", {}),
        }

    async def _get_invoice_status(self, invoice_id: str, **kwargs) -> Dict[str, Any]:
        """Get invoice status and details"""
        try:
            invoice = await self.finance_repo.get_invoice(invoice_id)
            if not invoice:
                return {"success": False, "message": f"Invoice {invoice_id} not found"}

            # Get payment history for this invoice
            payments = await self.finance_repo.get_payments_for_invoice(invoice_id)

            # Calculate days overdue if applicable
            days_overdue = 0
            if invoice["status"] == "overdue":
                due_date = datetime.fromisoformat(invoice["due_date"])
                days_overdue = max(0, (datetime.now() - due_date).days)

            # Calculate amount paid
            amount_paid = sum(p["amount"] for p in payments)
            balance_due = invoice["amount_due"] - amount_paid

            status_details = {
                "invoice_id": invoice_id,
                "invoice_number": invoice["invoice_number"],
                "customer_id": invoice["customer_id"],
                "customer_name": invoice["customer_info"].get("name"),
                "invoice_date": invoice["invoice_date"],
                "due_date": invoice["due_date"],
                "status": invoice["status"],
                "original_amount": invoice["total"],
                "amount_paid": amount_paid,
                "balance_due": balance_due,
                "days_overdue": days_overdue,
                "payment_terms": invoice["payment_terms"],
                "payment_history": payments,
                "last_updated": invoice.get("updated_at", invoice["created_at"]),
            }

            # Add late fee calculation if overdue
            if days_overdue > 0:
                late_fee = await self._calculate_late_fee(balance_due, days_overdue)
                status_details["late_fee_calculation"] = late_fee
                status_details["total_with_late_fee"] = late_fee["total_due"]

            return {
                "success": True,
                "message": f"Invoice status: {invoice['status']}",
                "status_details": status_details,
            }

        except Exception as e:
            logger.error(f"Invoice status check failed: {e}")
            return {"success": False, "message": f"Invoice status error: {str(e)}"}

    async def _generate_aging_report(
        self, aging_date: str = None, **kwargs
    ) -> Dict[str, Any]:
        """Generate accounts receivable aging report"""
        try:
            if not aging_date:
                aging_date = datetime.now().isoformat()

            # Get all outstanding invoices
            outstanding_invoices = (
                await self.finance_repo.get_all_outstanding_invoices()
            )

            # Initialize aging buckets
            aging_buckets = {
                "current": {"count": 0, "amount": 0, "invoices": []},
                "1_30_days": {"count": 0, "amount": 0, "invoices": []},
                "31_60_days": {"count": 0, "amount": 0, "invoices": []},
                "61_90_days": {"count": 0, "amount": 0, "invoices": []},
                "90_plus_days": {"count": 0, "amount": 0, "invoices": []},
            }

            report_date = datetime.fromisoformat(aging_date)

            for invoice in outstanding_invoices:
                due_date = datetime.fromisoformat(invoice["due_date"])
                days_overdue = (report_date - due_date).days

                invoice_summary = {
                    "invoice_id": invoice["invoice_id"],
                    "invoice_number": invoice["invoice_number"],
                    "customer_id": invoice["customer_id"],
                    "customer_name": invoice["customer_info"].get("name"),
                    "invoice_date": invoice["invoice_date"],
                    "due_date": invoice["due_date"],
                    "amount_due": invoice["amount_due"],
                    "status": invoice["status"],
                }

                if days_overdue <= 0:
                    bucket = "current"
                elif days_overdue <= 30:
                    bucket = "1_30_days"
                elif days_overdue <= 60:
                    bucket = "31_60_days"
                elif days_overdue <= 90:
                    bucket = "61_90_days"
                else:
                    bucket = "90_plus_days"

                aging_buckets[bucket]["count"] += 1
                aging_buckets[bucket]["amount"] += invoice["amount_due"]
                aging_buckets[bucket]["invoices"].append(invoice_summary)

            # Calculate totals
            total_invoices = sum(bucket["count"] for bucket in aging_buckets.values())
            total_amount = sum(bucket["amount"] for bucket in aging_buckets.values())

            # Calculate percentages
            for bucket in aging_buckets:
                if total_amount > 0:
                    aging_buckets[bucket]["percentage"] = (
                        aging_buckets[bucket]["amount"] / total_amount
                    ) * 100
                else:
                    aging_buckets[bucket]["percentage"] = 0

            # Generate report
            report = {
                "report_id": await self._generate_transaction_id("AGE"),
                "report_date": aging_date,
                "generated_at": datetime.now().isoformat(),
                "summary": {
                    "total_outstanding_invoices": total_invoices,
                    "total_outstanding_amount": total_amount,
                    "aging_distribution": aging_buckets,
                },
                "top_customers_by_aging": await self._get_top_customers_by_aging(
                    outstanding_invoices
                ),
                "recommendations": await self._generate_aging_recommendations(
                    aging_buckets
                ),
            }

            # Save report
            await self.finance_repo.save_aging_report(report)

            return {
                "success": True,
                "message": f"Aging report generated as of {aging_date[:10]}",
                "report": report,
            }

        except Exception as e:
            logger.error(f"Aging report generation failed: {e}")
            return {"success": False, "message": f"Aging report error: {str(e)}"}

    async def _get_top_customers_by_aging(
        self, invoices: List[Dict[str, Any]], limit: int = 10
    ) -> List[Dict[str, Any]]:
        """Get top customers by aging amount"""
        customer_totals = {}

        for invoice in invoices:
            customer_id = invoice["customer_id"]
            customer_name = invoice["customer_info"].get("name", "Unknown")

            if customer_id not in customer_totals:
                customer_totals[customer_id] = {
                    "customer_id": customer_id,
                    "customer_name": customer_name,
                    "total_outstanding": 0,
                    "invoice_count": 0,
                }

            customer_totals[customer_id]["total_outstanding"] += invoice["amount_due"]
            customer_totals[customer_id]["invoice_count"] += 1

        # Sort by total outstanding (descending)
        sorted_customers = sorted(
            customer_totals.values(), key=lambda x: x["total_outstanding"], reverse=True
        )

        return sorted_customers[:limit]

    async def _generate_aging_recommendations(
        self, aging_buckets: Dict[str, Any]
    ) -> List[str]:
        """Generate recommendations based on aging report"""
        recommendations = []

        # Check 90+ days bucket
        ninety_plus_amount = aging_buckets["90_plus_days"]["amount"]
        if ninety_plus_amount > 10000:  # More than $10,000
            recommendations.append(
                f"${ninety_plus_amount:,.2f} in 90+ days aging - escalate to collections immediately"
            )

        # Check 61-90 days bucket
        sixty_ninety_amount = aging_buckets["61_90_days"]["amount"]
        if sixty_ninety_amount > 20000:  # More than $20,000
            recommendations.append(
                f"${sixty_ninety_amount:,.2f} in 61-90 days aging - increase follow-up frequency"
            )

        # Check percentage of overdue
        total_amount = sum(bucket["amount"] for bucket in aging_buckets.values())
        current_amount = aging_buckets["current"]["amount"]

        if total_amount > 0:
            overdue_percentage = ((total_amount - current_amount) / total_amount) * 100
            if overdue_percentage > 30:
                recommendations.append(
                    f"High overdue percentage ({overdue_percentage:.1f}%) - review credit policies"
                )

        # If no specific issues, provide general recommendation
        if not recommendations:
            recommendations.append(
                "Aging profile looks healthy. Continue current collection practices."
            )

        return recommendations

    async def _send_reminder(
        self, invoice_id: str, reminder_type: str = None, **kwargs
    ) -> Dict[str, Any]:
        """Send payment reminder"""
        try:
            # Get invoice status
            status_result = await self._get_invoice_status(invoice_id)
            if not status_result["success"]:
                return status_result

            status_details = status_result["status_details"]

            # Check if invoice is overdue
            if status_details["status"] != "overdue":
                return {
                    "success": False,
                    "message": f"Invoice is not overdue. Current status: {status_details['status']}",
                }

            # Determine reminder type based on days overdue
            days_overdue = status_details["days_overdue"]

            if not reminder_type:
                if days_overdue >= 21:
                    reminder_type = "final_notice"
                elif days_overdue >= 14:
                    reminder_type = "reminder_3"
                elif days_overdue >= 7:
                    reminder_type = "reminder_2"
                else:
                    reminder_type = "reminder_1"

            # Get reminder configuration
            reminder_config = self.invoice_config["reminder_schedule"].get(
                reminder_type, {}
            )

            # Generate reminder
            reminder = await self._generate_reminder_message(
                status_details, reminder_type, reminder_config.get("type", "friendly")
            )

            # Send reminder
            customer = await self.customer_repo.get_customer(
                status_details["customer_id"]
            )
            if not customer:
                return {
                    "success": False,
                    "message": f"Customer {status_details['customer_id']} not found",
                }

            # Send via email
            email_result = await self.email_service.send_email(
                to_email=customer.get("email"),
                subject=reminder["subject"],
                html_body=reminder["body"],
                cc=kwargs.get("cc_emails", []),
            )

            # Record reminder
            reminder_record = {
                "reminder_id": await self._generate_transaction_id("REM"),
                "invoice_id": invoice_id,
                "customer_id": status_details["customer_id"],
                "reminder_type": reminder_type,
                "days_overdue": days_overdue,
                "amount_due": status_details["balance_due"],
                "sent_via": "email",
                "sent_to": customer.get("email"),
                "sent_at": datetime.now().isoformat(),
                "message_id": email_result.get("message_id"),
            }

            await self.finance_repo.save_reminder_record(reminder_record)

            return {
                "success": email_result.get("success", False),
                "message": f"{reminder_type.replace('_', ' ').title()} sent for invoice {status_details['invoice_number']}",
                "reminder_details": reminder_record,
                "email_result": email_result,
            }

        except Exception as e:
            logger.error(f"Reminder sending failed: {e}")
            return {"success": False, "message": f"Reminder error: {str(e)}"}

    async def _generate_reminder_message(
        self, invoice_status: Dict[str, Any], reminder_type: str, tone: str
    ) -> Dict[str, Any]:
        """Generate reminder message"""
        invoice_number = invoice_status["invoice_number"]
        customer_name = invoice_status["customer_name"]
        balance_due = invoice_status["balance_due"]
        days_overdue = invoice_status["days_overdue"]
        due_date = invoice_status["due_date"]

        messages = {
            "reminder_1": {
                "subject": f"Friendly Reminder: Invoice {invoice_number} Past Due",
                "body": f"""Dear {customer_name},

This is a friendly reminder that invoice {invoice_number} for ${balance_due:,.2f} is now {days_overdue} days past due (due date: {due_date[:10]}).

If you have already made payment, please disregard this email. Otherwise, please remit payment at your earliest convenience.

Payment options:
- Online: https://pay.beaverschoice.com
- Phone: (503) 555-0123
- Mail: Check payable to Beaver's Choice Paper Company

Thank you for your prompt attention.

Best regards,
Accounts Receivable
Beaver's Choice Paper Company""",
            },
            "reminder_2": {
                "subject": f"Second Notice: Invoice {invoice_number} Overdue",
                "body": f"""Dear {customer_name},

This is our second notice regarding invoice {invoice_number} for ${balance_due:,.2f}, which is now {days_overdue} days overdue.

Your prompt attention to this matter is required to avoid late fees and potential service interruptions.

Please make payment immediately to bring your account current.

Payment options:
- Online: https://pay.beaverschoice.com
- Phone: (503) 555-0123

If you are experiencing difficulties making payment, please contact us to discuss options.

Sincerely,
Accounts Receivable
Beaver's Choice Paper Company""",
            },
            "reminder_3": {
                "subject": f"URGENT: Invoice {invoice_number} Seriously Overdue",
                "body": f"""URGENT NOTICE
To: {customer_name}

Invoice {invoice_number} for ${balance_due:,.2f} is now {days_overdue} days overdue.

This account is now seriously past due. Failure to make immediate payment will result in:
1. Late fees as per our terms (1.5% per month)
2. Possible suspension of credit privileges
3. Escalation to collections department

Contact our billing department immediately at (503) 555-0123 to arrange payment.

Sincerely,
Credit Department
Beaver's Choice Paper Company""",
            },
            "final_notice": {
                "subject": f"FINAL NOTICE: Immediate Payment Required for Invoice {invoice_number}",
                "body": f"""FINAL NOTICE
To: {customer_name}

This is the FINAL NOTICE regarding invoice {invoice_number} for ${balance_due:,.2f}, which is now {days_overdue} days overdue.

Your account will be referred to a collection agency within 7 days if payment is not received immediately.

To avoid collections action and negative credit reporting, you must:
1. Make full payment immediately, OR
2. Contact our collections department at (503) 555-0199 to discuss payment options

This is your final opportunity to resolve this matter before escalation.

Sincerely,
Collections Department
Beaver's Choice Paper Company""",
            },
        }

        return messages.get(reminder_type, messages["reminder_1"])

    async def _apply_credit_memo(
        self, invoice_id: str, credit_memo_id: str, amount: float = None, **kwargs
    ) -> Dict[str, Any]:
        """Apply credit memo to invoice"""
        try:
            # Get invoice
            invoice = await self.finance_repo.get_invoice(invoice_id)
            if not invoice:
                return {"success": False, "message": f"Invoice {invoice_id} not found"}

            # Get credit memo
            credit_memo = await self.finance_repo.get_credit_memo(credit_memo_id)
            if not credit_memo:
                return {
                    "success": False,
                    "message": f"Credit memo {credit_memo_id} not found",
                }

            # Check if credit memo is available
            if credit_memo["status"] != "available":
                return {
                    "success": False,
                    "message": f"Credit memo {credit_memo_id} is not available (status: {credit_memo['status']})",
                }

            # Determine amount to apply
            if amount is None:
                amount = min(credit_memo["remaining_amount"], invoice["amount_due"])

            if amount <= 0:
                return {"success": False, "message": "Amount must be greater than 0"}

            if amount > credit_memo["remaining_amount"]:
                return {
                    "success": False,
                    "message": f"Amount ${amount:,.2f} exceeds credit memo balance ${credit_memo['remaining_amount']:,.2f}",
                }

            if amount > invoice["amount_due"]:
                return {
                    "success": False,
                    "message": f"Amount ${amount:,.2f} exceeds invoice balance ${invoice['amount_due']:,.2f}",
                }

            # Apply credit
            application = {
                "application_id": await self._generate_transaction_id("CMA"),
                "credit_memo_id": credit_memo_id,
                "invoice_id": invoice_id,
                "amount_applied": amount,
                "applied_date": datetime.now().isoformat(),
                "applied_by": self.agent_id,
                "notes": kwargs.get("notes", "Credit applied to invoice"),
            }

            # Update invoice
            invoice["amount_due"] -= amount
            if invoice["amount_due"] <= 0:
                invoice["status"] = "paid"

            await self.finance_repo.update_invoice(invoice_id, invoice)

            # Update credit memo
            credit_memo["remaining_amount"] -= amount
            if credit_memo["remaining_amount"] <= 0:
                credit_memo["status"] = "fully_applied"

            await self.finance_repo.update_credit_memo(credit_memo_id, credit_memo)

            # Save application record
            await self.finance_repo.save_credit_application(application)

            return {
                "success": True,
                "message": f"Credit memo applied: ${amount:,.2f} to invoice {invoice['invoice_number']}",
                "application_details": application,
                "updated_invoice": {
                    "invoice_number": invoice["invoice_number"],
                    "new_balance": invoice["amount_due"],
                    "status": invoice["status"],
                },
                "updated_credit_memo": {
                    "remaining_amount": credit_memo["remaining_amount"],
                    "status": credit_memo["status"],
                },
            }

        except Exception as e:
            logger.error(f"Credit memo application failed: {e}")
            return {
                "success": False,
                "message": f"Credit memo application error: {str(e)}",
            }

    async def _void_invoice(
        self, invoice_id: str, reason: str, **kwargs
    ) -> Dict[str, Any]:
        """Void or cancel invoice"""
        try:
            # Get invoice
            invoice = await self.finance_repo.get_invoice(invoice_id)
            if not invoice:
                return {"success": False, "message": f"Invoice {invoice_id} not found"}

            # Check if invoice can be voided
            if invoice["status"] in ["paid", "partially_paid"]:
                return {
                    "success": False,
                    "message": f"Cannot void invoice with status: {invoice['status']}. Use credit memo instead.",
                }

            if invoice["status"] == "void":
                return {"success": False, "message": "Invoice is already void"}

            # Void invoice
            invoice["status"] = "void"
            invoice["void_reason"] = reason
            invoice["void_date"] = datetime.now().isoformat()
            invoice["voided_by"] = self.agent_id

            await self.finance_repo.update_invoice(invoice_id, invoice)

            # Update customer balance
            await self.customer_repo.update_outstanding_balance(
                invoice["customer_id"],
                -invoice["total"],  # Subtract from outstanding balance
            )

            # Record void transaction
            void_record = {
                "void_id": await self._generate_transaction_id("VOID"),
                "invoice_id": invoice_id,
                "invoice_number": invoice["invoice_number"],
                "customer_id": invoice["customer_id"],
                "amount": invoice["total"],
                "reason": reason,
                "void_date": datetime.now().isoformat(),
                "voided_by": self.agent_id,
            }

            await self.finance_repo.save_void_record(void_record)

            return {
                "success": True,
                "message": f"Invoice {invoice['invoice_number']} voided successfully",
                "void_details": void_record,
                "customer_notice": f"Invoice {invoice['invoice_number']} for ${invoice['total']:,.2f} has been voided. Reason: {reason}",
            }

        except Exception as e:
            logger.error(f"Invoice void failed: {e}")
            return {"success": False, "message": f"Invoice void error: {str(e)}"}

    async def _generate_invoice_batch(
        self, batch_data: List[Dict[str, Any]], send_immediately: bool = False, **kwargs
    ) -> Dict[str, Any]:
        """Generate multiple invoices in batch"""
        try:
            if not batch_data:
                return {
                    "success": False,
                    "message": "No invoice data provided for batch",
                }

            batch_id = await self._generate_transaction_id("BATCH")

            results = {
                "batch_id": batch_id,
                "total_invoices": len(batch_data),
                "successful": 0,
                "failed": 0,
                "invoices": [],
                "start_time": datetime.now().isoformat(),
            }

            # Process each invoice
            for i, invoice_data in enumerate(batch_data):
                try:
                    # Generate invoice
                    invoice_result = await self._generate_invoice(invoice_data)

                    invoice_info = {
                        "sequence": i + 1,
                        "customer_id": invoice_data.get("customer_id"),
                        "success": invoice_result["success"],
                        "message": invoice_result["message"],
                    }

                    if invoice_result["success"]:
                        invoice_info["invoice_id"] = invoice_result["invoice"][
                            "invoice_id"
                        ]
                        invoice_info["invoice_number"] = invoice_result["invoice"][
                            "invoice_number"
                        ]
                        invoice_info["amount"] = invoice_result["invoice"]["total"]

                        results["successful"] += 1

                        # Send invoice if requested
                        if send_immediately:
                            send_result = await self._send_invoice(
                                invoice_result["invoice"]["invoice_id"],
                                delivery_method="email",
                            )
                            invoice_info["sent"] = send_result["success"]
                            invoice_info["sent_message"] = send_result["message"]
                    else:
                        invoice_info["error"] = invoice_result.get(
                            "error", "Unknown error"
                        )
                        results["failed"] += 1

                    results["invoices"].append(invoice_info)

                except Exception as e:
                    logger.error(f"Batch invoice {i+1} failed: {e}")
                    results["invoices"].append(
                        {"sequence": i + 1, "success": False, "error": str(e)}
                    )
                    results["failed"] += 1

            results["end_time"] = datetime.now().isoformat()
            results["duration_seconds"] = (
                datetime.now() - datetime.fromisoformat(results["start_time"])
            ).total_seconds()

            # Save batch results
            await self.finance_repo.save_batch_results(results)

            return {
                "success": True,
                "message": f"Batch completed: {results['successful']} successful, {results['failed']} failed",
                "batch_results": results,
            }

        except Exception as e:
            logger.error(f"Invoice batch generation failed: {e}")
            return {"success": False, "message": f"Invoice batch error: {str(e)}"}
