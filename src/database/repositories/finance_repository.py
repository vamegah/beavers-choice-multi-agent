# src/database/repositories/finance_repository.py
"""
Repository for financial operations including billing, invoices, payments, and credit management.
"""

import uuid
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from typing import Any, Dict, List, Optional, Tuple
from uuid import UUID

from sqlalchemy import (
    Column,
    DateTime,
    ForeignKey,
    Index,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    and_,
    asc,
    case,
    desc,
    func,
    or_,
    select,
    update,
)
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import joinedload, relationship

from src.config.logging import get_logger
from src.database.core.models import (
    Agent,
    Base,
    CollectionRecord,
    CreditAssessment,
    CreditLimitReview,
    CreditNote,
    Customer,
    Dispute,
    Invoice,
    Order,
    OrderItem,
    Payment,
    PaymentPlan,
    Receipt,
    RiskReport,
    Subscription,
    SystemLog,
)
from src.database.crud.base_crud import CRUDBase
from src.external.credit_check_service import CreditScore

# Import moved to method level to avoid circular dependency

logger = get_logger(__name__)


class FinanceRepository:
    """Repository for financial operations."""

    def __init__(self):
        self.payment_crud = CRUDBase(Payment)
        self.invoice_crud = CRUDBase(Invoice)
        self.credit_note_crud = CRUDBase(CreditNote)
        self.customer_crud = CRUDBase(Customer)
        self.order_crud = CRUDBase(Order)
        self._validation_rules = None  # Lazy loaded to avoid circular import

    @property
    def validation_rules(self):
        """Lazy load validation rules to avoid circular import."""
        if self._validation_rules is None:
            from src.utils.validation.business_rules import FinanceValidationRules

            self._validation_rules = FinanceValidationRules()
        return self._validation_rules

    # Invoice Operations

    async def create_invoice(
        self,
        db: AsyncSession,
        customer_id: UUID,
        items: List[Dict[str, Any]],
        due_date: Optional[datetime] = None,
        payment_terms: str = "Net 30",
        **kwargs,
    ) -> Optional[Invoice]:
        """Create an invoice for a customer."""
        try:
            customer = await self.customer_crud.get(db, customer_id)
            if not customer:
                raise ValueError(f"Customer not found: {customer_id}")

            # Validate customer credit
            if not await self.validation_rules.validate_customer_credit(
                db, customer_id
            ):
                raise ValueError("Customer credit check failed")

            # Calculate invoice totals
            subtotal = Decimal("0")
            for item in items:
                subtotal += Decimal(str(item.get("amount", 0)))

            # Calculate tax (simplified - 8%)
            tax_rate = Decimal("0.08")
            tax_amount = subtotal * tax_rate
            total_amount = subtotal + tax_amount

            # Set due date (default 30 days from now)
            if not due_date:
                due_date = datetime.now(timezone.utc) + timedelta(days=30)

            # Generate invoice number
            invoice_number = f"INV-{datetime.now(timezone.utc).strftime('%Y%m%d')}-{uuid.uuid4().hex[:6].upper()}"

            # Create invoice
            invoice_data = {
                "invoice_number": invoice_number,
                "customer_id": customer_id,
                "subtotal": subtotal,
                "tax_amount": tax_amount,
                "total_amount": total_amount,
                "balance_due": total_amount,
                "due_date": due_date,
                "payment_terms": payment_terms,
                **kwargs,
            }

            invoice = await self.invoice_crud.create(db, invoice_data)

            # Update customer's credit limit usage
            await self._update_customer_credit_usage(db, customer_id, total_amount)

            logger.info(f"Created invoice {invoice_number} for customer {customer_id}")
            return invoice

        except Exception as e:
            logger.error(f"Failed to create invoice: {e}")
            raise

    async def get_payments_by_date_range(
        self,
        db: AsyncSession,
        start_date: datetime,
        end_date: datetime,
    ) -> List[Payment]:
        """Get payments made within a date range."""
        try:
            query = (
                select(Payment)
                .where(
                    and_(
                        Payment.payment_date >= start_date,
                        Payment.payment_date <= end_date,
                    )
                )
                .order_by(Payment.payment_date.desc())
            )

            result = await db.execute(query)
            payments = result.scalars().all()

            logger.info(
                f"Retrieved {len(payments)} payments from {start_date} to {end_date}"
            )
            return payments

        except Exception as e:
            logger.error(f"Failed to get payments by date range: {e}")
            raise

    async def save_revenue_report(
        self, db: AsyncSession, report_data: Dict[str, Any]
    ) -> None:
        """Save a revenue report log entry."""
        try:
            log_entry = SystemLog(
                log_type="revenue_report",
                message="Revenue report generated",
                metadata=report_data,
                created_at=datetime.now(timezone.utc),
            )
            db.add(log_entry)
            await db.commit()
            logger.info("Saved revenue report log entry")
        except Exception as e:
            await db.rollback()
            logger.error(f"Failed to save revenue report: {e}")
            raise

    async def save_reconciliation(
        self, db: AsyncSession, reconciliation_data: Dict[str, Any]
    ) -> None:
        """Save a reconciliation log entry."""
        try:
            log_entry = SystemLog(
                log_type="reconciliation",
                message="Financial reconciliation completed",
                metadata=reconciliation_data,
                created_at=datetime.now(timezone.utc),
            )
            db.add(log_entry)
            await db.commit()
            logger.info("Saved reconciliation log entry")
        except Exception as e:
            await db.rollback()
            logger.error(f"Failed to save reconciliation: {e}")
            raise

    async def get_payment(
        self, db: AsyncSession, payment_id: UUID
    ) -> Optional[Payment]:
        """Get payment details."""
        try:
            payment = await self.payment_crud.get(db, payment_id)
            if not payment:
                return None

            return payment

        except Exception as e:
            logger.error(f"Failed to get payment: {e}")
            raise
        finally:
            await db.close()

    async def get_invoice(
        self, db: AsyncSession, invoice_id: UUID
    ) -> Optional[Invoice]:
        """Get invoice details."""
        try:
            invoice = await self.invoice_crud.get(db, invoice_id)
            if not invoice:
                return None

            return invoice

        except Exception as e:
            logger.error(f"Failed to get invoice: {e}")
            raise
        finally:
            await db.close()

    async def update_subscription_next_date(
        self, db: AsyncSession, subscription_id: UUID, next_date: datetime
    ) -> None:
        """Update the next billing date for a subscription."""
        try:
            query = (
                update(Order)
                .where(Order.id == subscription_id)
                .values(
                    next_billing_date=next_date, updated_at=datetime.now(timezone.utc)
                )
            )
            await db.execute(query)
            await db.commit()
            logger.info(
                f"Updated subscription {subscription_id} next billing date to {next_date}"
            )
        except Exception as e:
            await db.rollback()
            logger.error(f"Failed to update subscription next date: {e}")
            raise

    async def get_payments_for_invoice(
        self, db: AsyncSession, invoice_id: UUID
    ) -> List[Payment]:
        """Get payments associated with an invoice."""
        try:
            query = (
                select(Payment)
                .where(Payment.id == invoice_id)
                .order_by(Payment.payment_date.desc())
            )

            result = await db.execute(query)
            payments = result.scalars().all()

            return payments

        except Exception as e:
            logger.error(f"Failed to get payments for invoice: {e}")
            raise
        finally:
            await db.close()

    async def get_credit_memo(
        self, db: AsyncSession, credit_memo_id: UUID
    ) -> Optional[CreditNote]:
        """Get credit memo details."""
        try:
            credit_memo = await self.credit_note_crud.get(db, credit_memo_id)
            if not credit_memo:
                return None

            return credit_memo

        except Exception as e:
            logger.error(f"Failed to get credit memo: {e}")
            raise
        finally:
            await db.close()

    async def save_credit_application(
        self, db: AsyncSession, application_data: Dict[str, Any]
    ) -> None:
        """Save a credit application record."""
        try:
            log_entry = SystemLog(
                log_type="credit_application",
                message="Credit application recorded",
                metadata=application_data,
                created_at=datetime.now(timezone.utc),
            )
            db.add(log_entry)
            await db.commit()
            logger.info("Saved credit application record")
        except Exception as e:
            await db.rollback()
            logger.error(f"Failed to save credit application: {e}")
            raise

    async def update_credit_memo(
        self, db: AsyncSession, credit_memo_id: UUID, update_data: Dict[str, Any]
    ) -> Optional[CreditNote]:
        """Update a credit memo."""
        try:
            credit_memo = await self.credit_note_crud.get(db, credit_memo_id)
            if not credit_memo:
                raise ValueError(f"Credit memo not found: {credit_memo_id}")

            updated_credit_memo = await self.credit_note_crud.update(
                db,
                db_obj=credit_memo,
                obj_in={**update_data, "updated_at": datetime.now(timezone.utc)},
            )

            logger.info(f"Updated credit memo {credit_memo.credit_note_number}")
            return updated_credit_memo

        except Exception as e:
            logger.error(f"Failed to update credit memo: {e}")
            raise
        finally:
            await db.close()

    async def save_reminder_record(
        self, db: AsyncSession, reminder_data: Dict[str, Any]
    ) -> None:
        """Save a payment reminder log entry."""
        try:
            log_entry = SystemLog(
                log_type="payment_reminder",
                message="Payment reminder sent",
                metadata=reminder_data,
                created_at=datetime.now(timezone.utc),
            )
            db.add(log_entry)
            await db.commit()
            logger.info("Saved payment reminder log entry")
        except Exception as e:
            await db.rollback()
            logger.error(f"Failed to save payment reminder: {e}")
            raise

    async def save_aging_report(
        self, db: AsyncSession, aging_data: Dict[str, Any]
    ) -> None:
        """Save an accounts receivable aging report log entry."""
        try:
            log_entry = SystemLog(
                log_type="aging_report",
                message="Accounts receivable aging report generated",
                metadata=aging_data,
                created_at=datetime.now(timezone.utc),
            )
            db.add(log_entry)
            await db.commit()
            logger.info("Saved aging report log entry")
        except Exception as e:
            await db.rollback()
            logger.error(f"Failed to save aging report: {e}")
            raise

    async def get_all_outstanding_invoices(self, db: AsyncSession) -> List[Invoice]:
        """Get all outstanding invoices."""
        try:
            query = (
                select(Invoice)
                .where(Invoice.balance_due > 0)
                .order_by(Invoice.due_date.asc())
            )

            result = await db.execute(query)
            invoices = result.scalars().all()

            return invoices

        except Exception as e:
            logger.error(f"Failed to get outstanding invoices: {e}")
            raise
        finally:
            await db.close()

    async def update_invoice_status(
        self, db: AsyncSession, invoice_id: UUID, new_status: str
    ) -> Optional[Invoice]:
        """Update the status of an invoice."""
        try:
            invoice = await self.invoice_crud.get(db, invoice_id)
            if not invoice:
                raise ValueError(f"Invoice not found: {invoice_id}")

            valid_statuses = [
                "draft",
                "sent",
                "viewed",
                "paid",
                "overdue",
                "cancelled",
            ]
            if new_status not in valid_statuses:
                raise ValueError(f"Invalid invoice status: {new_status}")

            updated_invoice = await self.invoice_crud.update(
                db,
                db_obj=invoice,
                obj_in={"status": new_status, "updated_at": datetime.now(timezone.utc)},
            )

            logger.info(
                f"Updated invoice {invoice.invoice_number} to status {new_status}"
            )
            return updated_invoice

        except Exception as e:
            logger.error(f"Failed to update invoice status: {e}")
            raise
        finally:
            await db.close()

    async def get_subscription(
        self, db: AsyncSession, subscription_id: UUID
    ) -> Optional[Dict[str, Any]]:
        """Get subscription details."""
        try:
            query = select(Order).where(Order.id == subscription_id)
            result = await db.execute(query)
            subscription = result.scalar_one_or_none()

            if not subscription:
                return None

            return {
                "id": subscription.id,
                "customer_id": subscription.customer_id,
                "status": subscription.status,
                "start_date": subscription.start_date,
                "end_date": subscription.end_date,
                "amount": subscription.total_amount,
                "currency": subscription.currency,
            }

        except Exception as e:
            logger.error(f"Failed to get subscription: {e}")
            raise
        finally:
            await db.close()

    async def save_refund(
        self, db: AsyncSession, refund_data: Dict[str, Any]
    ) -> Optional[Payment]:
        """Save a refund payment."""
        try:
            payment = await self.payment_crud.create(db, refund_data)
            logger.info(f"Saved refund payment {payment.transaction_id}")
            return payment
        except Exception as e:
            logger.error(f"Failed to save refund: {e}")
            raise
        finally:
            await db.close()

    async def create_invoice_from_order(
        self, db: AsyncSession, order_id: UUID, payment_terms: str = "Net 30"
    ) -> Optional[Invoice]:
        """Create an invoice from an existing order."""
        try:
            order = await self.order_crud.get(db, order_id)
            if not order:
                raise ValueError(f"Order not found: {order_id}")

            # Check if invoice already exists
            existing_query = select(Invoice).where(Invoice.order_id == order_id)
            existing_result = await db.execute(existing_query)
            existing_invoice = existing_result.scalar_one_or_none()

            if existing_invoice:
                raise ValueError(
                    f"Invoice already exists for order {order.order_number}"
                )

            # Create invoice items from order
            items_query = select(OrderItem).where(OrderItem.order_id == order_id)
            items_result = await db.execute(items_query)
            order_items = items_result.scalars().all()

            items = []
            for order_item in order_items:
                items.append(
                    {
                        "description": f"Product: {order_item.product_id}",
                        "quantity": order_item.quantity,
                        "unit_price": order_item.unit_price,
                        "amount": order_item.line_total,
                    }
                )

            # Add shipping and tax as line items
            if order.shipping_cost > 0:
                items.append(
                    {
                        "description": "Shipping",
                        "quantity": 1,
                        "unit_price": order.shipping_cost,
                        "amount": order.shipping_cost,
                    }
                )

            if order.tax_amount > 0:
                items.append(
                    {
                        "description": "Sales Tax",
                        "quantity": 1,
                        "unit_price": order.tax_amount,
                        "amount": order.tax_amount,
                    }
                )

            # Create invoice
            invoice = await self.create_invoice(
                db,
                order.customer_id,
                items,
                payment_terms=payment_terms,
                order_id=order_id,
                notes=f"Invoice for order {order.order_number}",
            )

            # Update order with invoice reference
            await self.order_crud.update(
                db, db_obj=order, obj_in={"invoice_id": invoice.id}
            )

            logger.info(
                f"Created invoice {invoice.invoice_number} from order {order.order_number}"
            )
            return invoice

        except Exception as e:
            logger.error(f"Failed to create invoice from order: {e}")
            raise

    async def process_payment(
        self,
        db: AsyncSession,
        invoice_id: UUID,
        amount: Decimal,
        payment_method: str,
        transaction_id: Optional[str] = None,
        **kwargs,
    ) -> Tuple[Payment, Invoice]:
        """Process a payment for an invoice."""
        try:
            invoice = await self.invoice_crud.get(db, invoice_id)
            if not invoice:
                raise ValueError(f"Invoice not found: {invoice_id}")

            # Validate payment
            validation_result = await self.validation_rules.validate_payment(
                db, invoice_id, amount, payment_method
            )

            if not validation_result["valid"]:
                raise ValueError(
                    f"Payment validation failed: {validation_result.get('message')}"
                )

            # Generate transaction ID if not provided
            if not transaction_id:
                transaction_id = f"TXN-{datetime.now(timezone.utc).strftime('%Y%m%d%H%M%S')}-{uuid.uuid4().hex[:6].upper()}"

            # Calculate gateway fee (simplified)
            gateway_fee = Decimal("0")
            if payment_method == "credit_card":
                gateway_fee = amount * Decimal("0.029") + Decimal(
                    "0.30"
                )  # 2.9% + $0.30

            net_amount = amount - gateway_fee

            # Create payment record
            payment_data = {
                "invoice_id": invoice_id,
                "transaction_id": transaction_id,
                "payment_method": payment_method,
                "amount": amount,
                "fee_amount": gateway_fee,
                "net_amount": net_amount,
                "status": "completed",
                "payment_date": datetime.now(timezone.utc),
                "processed_at": datetime.now(timezone.utc),
                **kwargs,
            }

            payment = await self.payment_crud.create(db, payment_data, commit=False)

            # Update invoice
            new_amount_paid = invoice.amount_paid + amount
            new_balance_due = invoice.balance_due - amount

            payment_status = "paid" if new_balance_due <= 0 else "partial"

            invoice_update = {
                "amount_paid": new_amount_paid,
                "balance_due": new_balance_due,
                "payment_status": payment_status,
                "updated_at": datetime.now(timezone.utc),
            }

            if new_balance_due <= 0:
                invoice_update["status"] = "paid"
                invoice_update["paid_date"] = datetime.now(timezone.utc)

            updated_invoice = await self.invoice_crud.update(
                db, db_obj=invoice, obj_in=invoice_update, commit=False
            )

            await db.commit()

            logger.info(
                f"Processed payment of {amount} for invoice {invoice.invoice_number}"
            )
            return payment, updated_invoice

        except Exception as e:
            await db.rollback()
            logger.error(f"Failed to process payment: {e}")
            raise

    async def get_customer_invoices(
        self,
        db: AsyncSession,
        customer_id: UUID,
        status: Optional[str] = None,
        overdue_only: bool = False,
    ) -> List[Invoice]:
        """Get invoices for a customer."""
        filters = {"customer_id": customer_id}

        if status:
            filters["status"] = status

        invoices = await self.invoice_crud.get_multi(db, filters=filters)

        if overdue_only:
            now = datetime.now(timezone.utc)
            invoices = [
                inv for inv in invoices if inv.due_date < now and inv.status != "paid"
            ]

        return invoices

    async def get_overdue_invoices(
        self, db: AsyncSession, days_overdue: int = 1
    ) -> List[Invoice]:
        """Get invoices that are overdue by specified days."""
        cutoff_date = datetime.now(timezone.utc) - timedelta(days=days_overdue)

        query = (
            select(Invoice)
            .where(
                and_(
                    Invoice.due_date < cutoff_date,
                    Invoice.status.not_in(["paid", "cancelled"]),
                    Invoice.balance_due > 0,
                )
            )
            .order_by(Invoice.due_date)
        )

        result = await db.execute(query)
        return result.scalars().all()

    async def get_refunds_by_payment(
        self, db: AsyncSession, payment_id: UUID
    ) -> List[Invoice]:
        """Get refunds associated with a payment."""
        query = (
            select(Invoice)
            .where(
                and_(
                    Invoice.payment_id == payment_id,
                    Invoice.status == "refunded",
                )
            )
            .order_by(Invoice.invoice_date.desc())
        )

        result = await db.execute(query)
        return result.scalars().all()

    async def apply_late_fees(
        self,
        db: AsyncSession,
        invoice_id: UUID,
        fee_percentage: Optional[Decimal] = None,
    ) -> Optional[Invoice]:
        """Apply late fees to an overdue invoice."""
        try:
            invoice = await self.invoice_crud.get(db, invoice_id)
            if not invoice:
                return None

            # Check if invoice is overdue
            if (
                invoice.due_date > datetime.now(timezone.utc)
                or invoice.status == "paid"
            ):
                return invoice

            # Calculate late fee
            if fee_percentage is None:
                fee_percentage = invoice.late_fee_percentage or Decimal("1.5")

            late_fee = invoice.balance_due * (fee_percentage / Decimal("100"))

            # Create credit note for late fee (negative credit)
            credit_note = await self.create_credit_note(
                db,
                invoice.customer_id,
                invoice_id=invoice_id,
                reason="late_fee",
                description=f"Late fee for invoice {invoice.invoice_number}",
                credit_amount=-late_fee,  # Negative amount = charge
            )

            # Update invoice with late fee
            new_balance = invoice.balance_due + late_fee
            new_total = invoice.total_amount + late_fee

            updated_invoice = await self.invoice_crud.update(
                db,
                db_obj=invoice,
                obj_in={
                    "balance_due": new_balance,
                    "total_amount": new_total,
                    "notes": f"Late fee applied: ${late_fee:.2f}\n{invoice.notes or ''}",
                },
            )

            logger.info(
                f"Applied late fee of {late_fee} to invoice {invoice.invoice_number}"
            )
            return updated_invoice

        except Exception as e:
            logger.error(f"Failed to apply late fees: {e}")
            raise

    # Credit Note Operations

    async def create_credit_note(
        self,
        db: AsyncSession,
        customer_id: UUID,
        reason: str,
        credit_amount: Decimal,
        invoice_id: Optional[UUID] = None,
        order_id: Optional[UUID] = None,
        **kwargs,
    ) -> CreditNote:
        """Create a credit note."""
        try:
            # Generate credit note number
            credit_note_number = f"CN-{datetime.now(timezone.utc).strftime('%Y%m%d')}-{uuid.uuid4().hex[:6].upper()}"

            # Calculate tax (if applicable)
            tax_amount = Decimal("0")
            if kwargs.get("taxable", False):
                tax_rate = Decimal("0.08")
                tax_amount = credit_amount * tax_rate

            total_amount = credit_amount + tax_amount

            # Set expiry date (default 90 days)
            expiry_date = datetime.now(timezone.utc) + timedelta(days=90)

            credit_note_data = {
                "credit_note_number": credit_note_number,
                "customer_id": customer_id,
                "invoice_id": invoice_id,
                "order_id": order_id,
                "reason": reason,
                "credit_amount": credit_amount,
                "tax_amount": tax_amount,
                "total_amount": total_amount,
                "expiry_date": expiry_date,
                **kwargs,
            }

            credit_note = await self.credit_note_crud.create(db, credit_note_data)

            logger.info(
                f"Created credit note {credit_note_number} for customer {customer_id}"
            )
            return credit_note

        except Exception as e:
            logger.error(f"Failed to create credit note: {e}")
            raise

    async def apply_credit_note_to_invoice(
        self,
        db: AsyncSession,
        credit_note_id: UUID,
        invoice_id: UUID,
        apply_amount: Optional[Decimal] = None,
    ) -> Tuple[CreditNote, Invoice]:
        """Apply a credit note to an invoice."""
        try:
            credit_note = await self.credit_note_crud.get(db, credit_note_id)
            invoice = await self.invoice_crud.get(db, invoice_id)

            if not credit_note or not invoice:
                raise ValueError("Credit note or invoice not found")

            if credit_note.customer_id != invoice.customer_id:
                raise ValueError("Credit note and invoice must belong to same customer")

            if credit_note.status != "issued":
                raise ValueError(
                    f"Cannot apply credit note with status: {credit_note.status}"
                )

            if credit_note.expiry_date and credit_note.expiry_date < datetime.now(
                timezone.utc
            ):
                raise ValueError("Credit note has expired")

            # Determine amount to apply
            available_credit = credit_note.total_amount - credit_note.applied_amount
            if apply_amount is None:
                apply_amount = min(available_credit, invoice.balance_due)
            else:
                if apply_amount > available_credit:
                    raise ValueError(
                        f"Apply amount exceeds available credit. Available: {available_credit}"
                    )
                if apply_amount > invoice.balance_due:
                    raise ValueError(
                        f"Apply amount exceeds invoice balance. Balance: {invoice.balance_due}"
                    )

            # Update credit note
            new_applied = credit_note.applied_amount + apply_amount
            credit_status = (
                "applied" if new_applied >= credit_note.total_amount else "partial"
            )

            updated_credit_note = await self.credit_note_crud.update(
                db,
                db_obj=credit_note,
                obj_in={
                    "applied_amount": new_applied,
                    "status": credit_status,
                    "applied_date": (
                        datetime.now(timezone.utc) if new_applied > 0 else None
                    ),
                    "updated_at": datetime.now(timezone.utc),
                },
                commit=False,
            )

            # Update invoice
            new_balance = invoice.balance_due - apply_amount
            new_paid = invoice.amount_paid + apply_amount

            payment_status = "paid" if new_balance <= 0 else "partial"

            updated_invoice = await self.invoice_crud.update(
                db,
                db_obj=invoice,
                obj_in={
                    "balance_due": new_balance,
                    "amount_paid": new_paid,
                    "payment_status": payment_status,
                    "updated_at": datetime.now(timezone.utc),
                    "notes": f"Credit note {credit_note.credit_note_number} applied: ${apply_amount:.2f}\n{invoice.notes or ''}",
                },
                commit=False,
            )

            # Create payment record for the credit application
            if apply_amount > 0:
                payment_data = {
                    "invoice_id": invoice_id,
                    "transaction_id": f"CREDIT-{credit_note.credit_note_number}",
                    "payment_method": "credit_note",
                    "amount": apply_amount,
                    "fee_amount": 0,
                    "net_amount": apply_amount,
                    "status": "completed",
                    "payment_date": datetime.now(timezone.utc),
                    "notes": f"Applied from credit note {credit_note.credit_note_number}",
                }

                payment = Payment(**payment_data)
                db.add(payment)

            await db.commit()

            logger.info(
                f"Applied credit note {credit_note.credit_note_number} to invoice {invoice.invoice_number}"
            )
            return updated_credit_note, updated_invoice

        except Exception as e:
            await db.rollback()
            logger.error(f"Failed to apply credit note: {e}")
            raise

    # Financial Analytics

    async def get_revenue_analytics(
        self,
        db: AsyncSession,
        start_date: Optional[datetime] = None,
        end_date: Optional[datetime] = None,
    ) -> Dict[str, Any]:
        """Get revenue analytics for a period."""
        if not end_date:
            end_date = datetime.now(timezone.utc)
        if not start_date:
            start_date = end_date - timedelta(days=30)

        # Total revenue
        revenue_query = select(
            func.sum(Payment.amount).label("total_revenue"),
            func.count(Payment.id).label("payment_count"),
            func.avg(Payment.amount).label("avg_payment"),
        ).where(
            and_(
                Payment.payment_date >= start_date,
                Payment.payment_date <= end_date,
                Payment.status == "completed",
            )
        )

        revenue_result = await db.execute(revenue_query)
        revenue_stats = revenue_result.first()

        # Revenue by payment method
        method_query = (
            select(
                Payment.payment_method,
                func.count(Payment.id).label("count"),
                func.sum(Payment.amount).label("revenue"),
                func.avg(Payment.amount).label("avg_amount"),
            )
            .where(
                and_(
                    Payment.payment_date >= start_date,
                    Payment.payment_date <= end_date,
                    Payment.status == "completed",
                )
            )
            .group_by(Payment.payment_method)
        )

        method_result = await db.execute(method_query)
        method_stats = [
            {
                "method": row.payment_method,
                "count": row.count,
                "revenue": float(row.revenue or 0),
                "average": float(row.avg_amount or 0),
            }
            for row in method_result.all()
        ]

        # Invoice status distribution
        invoice_query = (
            select(
                Invoice.status,
                func.count(Invoice.id).label("count"),
                func.sum(Invoice.total_amount).label("total_amount"),
                func.sum(Invoice.balance_due).label("balance_due"),
            )
            .where(
                and_(
                    Invoice.invoice_date >= start_date, Invoice.invoice_date <= end_date
                )
            )
            .group_by(Invoice.status)
        )

        invoice_result = await db.execute(invoice_query)
        invoice_stats = {
            row.status: {
                "count": row.count,
                "total_amount": float(row.total_amount or 0),
                "balance_due": float(row.balance_due or 0),
            }
            for row in invoice_result.all()
        }

        # Daily revenue trend
        daily_query = (
            select(
                func.date(Payment.payment_date).label("payment_date"),
                func.count(Payment.id).label("payment_count"),
                func.sum(Payment.amount).label("daily_revenue"),
            )
            .where(
                and_(
                    Payment.payment_date >= start_date,
                    Payment.payment_date <= end_date,
                    Payment.status == "completed",
                )
            )
            .group_by(func.date(Payment.payment_date))
            .order_by(func.date(Payment.payment_date))
        )

        daily_result = await db.execute(daily_query)
        daily_trend = [
            {
                "date": row.payment_date.isoformat(),
                "payment_count": row.payment_count,
                "revenue": float(row.daily_revenue or 0),
            }
            for row in daily_result.all()
        ]

        return {
            "period": {
                "start_date": start_date.isoformat(),
                "end_date": end_date.isoformat(),
            },
            "revenue_summary": {
                "total_revenue": float(revenue_stats.total_revenue or 0),
                "payment_count": revenue_stats.payment_count or 0,
                "average_payment": float(revenue_stats.avg_payment or 0),
            },
            "revenue_by_method": method_stats,
            "invoice_status": invoice_stats,
            "daily_revenue_trend": daily_trend,
        }

    async def get_aged_receivables(
        self, db: AsyncSession
    ) -> Dict[str, List[Dict[str, Any]]]:
        """Get aged receivables report."""
        now = datetime.now(timezone.utc)

        # Define aging buckets
        buckets = [
            ("current", 0, 30),
            ("31-60", 31, 60),
            ("61-90", 61, 90),
            ("91+", 91, 9999),
        ]

        aged_receivables = {}

        for bucket_name, min_days, max_days in buckets:
            cutoff_start = now - timedelta(days=max_days)
            cutoff_end = now - timedelta(days=min_days) if min_days > 0 else now

            query = (
                select(
                    Invoice.id,
                    Invoice.invoice_number,
                    Customer.company_name,
                    Customer.full_name,
                    Invoice.invoice_date,
                    Invoice.due_date,
                    Invoice.total_amount,
                    Invoice.balance_due,
                )
                .join(Customer)
                .where(
                    and_(
                        Invoice.status.not_in(["paid", "cancelled"]),
                        Invoice.balance_due > 0,
                        Invoice.due_date <= cutoff_end,
                        Invoice.due_date > cutoff_start if min_days > 0 else True,
                    )
                )
                .order_by(Invoice.due_date)
            )

            result = await db.execute(query)
            invoices = result.all()

            aged_receivables[bucket_name] = [
                {
                    "invoice_id": str(row.id),
                    "invoice_number": row.invoice_number,
                    "customer": row.company_name or row.full_name,
                    "invoice_date": row.invoice_date.isoformat(),
                    "due_date": row.due_date.isoformat(),
                    "total_amount": float(row.total_amount),
                    "balance_due": float(row.balance_due),
                    "days_overdue": (
                        (now - row.due_date).days if row.due_date < now else 0
                    ),
                }
                for row in invoices
            ]

        # Calculate totals
        totals = {}
        for bucket_name, invoices in aged_receivables.items():
            total_amount = sum(inv["balance_due"] for inv in invoices)
            totals[bucket_name] = {
                "invoice_count": len(invoices),
                "total_amount": total_amount,
            }

        return {
            "aged_receivables": aged_receivables,
            "totals": totals,
            "as_of_date": now.isoformat(),
        }

    async def get_customer_credit_summary(
        self, db: AsyncSession, customer_id: UUID
    ) -> Dict[str, Any]:
        """Get credit summary for a customer."""
        customer = await self.customer_crud.get(db, customer_id)
        if not customer:
            raise ValueError(f"Customer not found: {customer_id}")

        # Get unpaid invoices
        unpaid_invoices = await self.get_customer_invoices(
            db, customer_id, status="sent"
        )

        # Calculate total outstanding
        total_outstanding = sum(inv.balance_due for inv in unpaid_invoices)

        # Get available credit
        available_credit = customer.credit_limit or Decimal("0")
        if available_credit > 0:
            credit_used = total_outstanding
            credit_available = max(available_credit - credit_used, Decimal("0"))
            credit_utilization = (
                (credit_used / available_credit * 100) if available_credit > 0 else 0
            )
        else:
            credit_available = Decimal("0")
            credit_utilization = 0

        # Get payment history
        payment_query = (
            select(
                func.count(Payment.id).label("payment_count"),
                func.sum(Payment.amount).label("total_paid"),
                func.min(Payment.payment_date).label("first_payment"),
                func.max(Payment.payment_date).label("last_payment"),
            )
            .join(Invoice)
            .where(
                and_(Invoice.customer_id == customer_id, Payment.status == "completed")
            )
        )

        payment_result = await db.execute(payment_query)
        payment_stats = payment_result.first()

        # Calculate average days to pay
        avg_days_to_pay = None
        if payment_stats.payment_count > 0:
            # Get sample of paid invoices to calculate payment timing
            paid_query = (
                select(Invoice.invoice_date, Invoice.paid_date)
                .where(
                    and_(
                        Invoice.customer_id == customer_id,
                        Invoice.status == "paid",
                        Invoice.paid_date.is_not(None),
                    )
                )
                .limit(10)
            )

            paid_result = await db.execute(paid_query)
            paid_invoices = paid_result.all()

            if paid_invoices:
                days_list = []
                for inv in paid_invoices:
                    days = (inv.paid_date - inv.invoice_date).days
                    days_list.append(days)

                avg_days_to_pay = sum(days_list) / len(days_list)

        return {
            "customer_id": str(customer_id),
            "customer_name": customer.full_name,
            "company": customer.company_name,
            "credit_summary": {
                "credit_limit": float(customer.credit_limit or 0),
                "credit_score": customer.credit_score,
                "credit_used": float(total_outstanding),
                "credit_available": float(credit_available),
                "credit_utilization_percent": round(float(credit_utilization), 2),
            },
            "payment_history": {
                "total_payments": payment_stats.payment_count or 0,
                "total_amount_paid": float(payment_stats.total_paid or 0),
                "first_payment": (
                    payment_stats.first_payment.isoformat()
                    if payment_stats.first_payment
                    else None
                ),
                "last_payment": (
                    payment_stats.last_payment.isoformat()
                    if payment_stats.last_payment
                    else None
                ),
                "average_days_to_pay": (
                    round(avg_days_to_pay, 2) if avg_days_to_pay else None
                ),
            },
            "outstanding_invoices": {
                "count": len(unpaid_invoices),
                "total_amount": float(total_outstanding),
                "invoices": [
                    {
                        "invoice_number": inv.invoice_number,
                        "invoice_date": inv.invoice_date.isoformat(),
                        "due_date": inv.due_date.isoformat(),
                        "amount": float(inv.total_amount),
                        "balance_due": float(inv.balance_due),
                        "days_overdue": (
                            max((datetime.now(timezone.utc) - inv.due_date).days, 0)
                            if inv.due_date < datetime.now(timezone.utc)
                            else 0
                        ),
                    }
                    for inv in unpaid_invoices[:5]  # Last 5 invoices
                ],
            },
        }

    async def generate_financial_report(
        self,
        db: AsyncSession,
        report_type: str,
        start_date: datetime,
        end_date: datetime,
    ) -> Dict[str, Any]:
        """Generate financial reports."""
        if report_type == "income_statement":
            return await self._generate_income_statement(db, start_date, end_date)
        elif report_type == "balance_sheet":
            return await self._generate_balance_sheet(db, end_date)
        elif report_type == "cash_flow":
            return await self._generate_cash_flow(db, start_date, end_date)
        else:
            raise ValueError(f"Unknown report type: {report_type}")

    async def _generate_income_statement(
        self, db: AsyncSession, start_date: datetime, end_date: datetime
    ) -> Dict[str, Any]:
        """Generate income statement for a period."""
        # Revenue
        revenue_query = select(func.sum(Payment.amount).label("total_revenue")).where(
            and_(
                Payment.payment_date >= start_date,
                Payment.payment_date <= end_date,
                Payment.status == "completed",
            )
        )

        revenue_result = await db.execute(revenue_query)
        total_revenue = revenue_result.scalar() or Decimal("0")

        # Cost of Goods Sold (simplified - 60% of revenue)
        cogs = total_revenue * Decimal("0.6")

        # Gross Profit
        gross_profit = total_revenue - cogs

        # Expenses (estimated)
        expenses = {
            "salaries": total_revenue * Decimal("0.15"),
            "marketing": total_revenue * Decimal("0.05"),
            "operations": total_revenue * Decimal("0.08"),
            "technology": total_revenue * Decimal("0.02"),
        }

        total_expenses = sum(expenses.values())

        # Net Income
        net_income = gross_profit - total_expenses

        return {
            "report_type": "income_statement",
            "period": {
                "start_date": start_date.isoformat(),
                "end_date": end_date.isoformat(),
            },
            "revenue": {
                "total_revenue": float(total_revenue),
                "details": {
                    "product_sales": float(total_revenue * Decimal("0.8")),
                    "service_fees": float(total_revenue * Decimal("0.15")),
                    "other_income": float(total_revenue * Decimal("0.05")),
                },
            },
            "cost_of_goods_sold": {
                "total_cogs": float(cogs),
                "gross_profit": float(gross_profit),
                "gross_margin_percent": float(
                    (gross_profit / total_revenue * 100) if total_revenue > 0 else 0
                ),
            },
            "expenses": {
                "total_expenses": float(total_expenses),
                "details": {k: float(v) for k, v in expenses.items()},
                "expense_percent_of_revenue": float(
                    (total_expenses / total_revenue * 100) if total_revenue > 0 else 0
                ),
            },
            "net_income": {
                "amount": float(net_income),
                "net_margin_percent": float(
                    (net_income / total_revenue * 100) if total_revenue > 0 else 0
                ),
            },
        }

    async def _generate_balance_sheet(
        self, db: AsyncSession, as_of_date: datetime
    ) -> Dict[str, Any]:
        """Generate balance sheet as of a date."""
        # Assets
        # Cash (estimated - 30% of annual revenue)
        annual_revenue_query = select(
            func.sum(Payment.amount).label("annual_revenue")
        ).where(
            and_(
                Payment.payment_date >= as_of_date - timedelta(days=365),
                Payment.payment_date <= as_of_date,
                Payment.status == "completed",
            )
        )

        annual_revenue_result = await db.execute(annual_revenue_query)
        annual_revenue = annual_revenue_result.scalar() or Decimal(
            "1000000"
        )  # Default 1M

        cash = annual_revenue * Decimal("0.3")

        # Accounts Receivable
        ar_query = select(
            func.sum(Invoice.balance_due).label("accounts_receivable")
        ).where(
            and_(
                Invoice.status.not_in(["paid", "cancelled"]),
                Invoice.balance_due > 0,
                Invoice.invoice_date <= as_of_date,
            )
        )

        ar_result = await db.execute(ar_query)
        accounts_receivable = ar_result.scalar() or Decimal("0")

        # Inventory (estimated)
        inventory = annual_revenue * Decimal("0.15")

        total_assets = cash + accounts_receivable + inventory

        # Liabilities
        # Accounts Payable (estimated - 20% of COGS)
        cogs = annual_revenue * Decimal("0.6")
        accounts_payable = cogs * Decimal("0.2")

        total_liabilities = accounts_payable

        # Equity
        equity = total_assets - total_liabilities

        return {
            "report_type": "balance_sheet",
            "as_of_date": as_of_date.isoformat(),
            "assets": {
                "current_assets": {
                    "cash": float(cash),
                    "accounts_receivable": float(accounts_receivable),
                    "inventory": float(inventory),
                    "total_current_assets": float(
                        cash + accounts_receivable + inventory
                    ),
                },
                "total_assets": float(total_assets),
            },
            "liabilities": {
                "current_liabilities": {
                    "accounts_payable": float(accounts_payable),
                    "total_current_liabilities": float(accounts_payable),
                },
                "total_liabilities": float(total_liabilities),
            },
            "equity": {
                "retained_earnings": float(equity * Decimal("0.7")),
                "common_stock": float(equity * Decimal("0.3")),
                "total_equity": float(equity),
            },
            "balance_check": float(total_assets - (total_liabilities + equity)),
        }

    async def _generate_cash_flow(
        self, db: AsyncSession, start_date: datetime, end_date: datetime
    ) -> Dict[str, Any]:
        """Generate cash flow statement for a period."""
        # Cash from operations
        payments_query = select(func.sum(Payment.amount).label("cash_in")).where(
            and_(
                Payment.payment_date >= start_date,
                Payment.payment_date <= end_date,
                Payment.status == "completed",
            )
        )

        payments_result = await db.execute(payments_query)
        cash_from_operations = payments_result.scalar() or Decimal("0")

        # Cash used in operations (estimated)
        cash_used_operations = cash_from_operations * Decimal("0.7")

        net_cash_operations = cash_from_operations - cash_used_operations

        # Cash from investing (simplified)
        cash_from_investing = Decimal("0")
        # Estimated capital expenditures
        cash_used_investing = Decimal("50000")

        net_cash_investing = cash_from_investing - cash_used_investing

        # Cash from financing (simplified)
        cash_from_financing = Decimal("0")
        cash_used_financing = Decimal("20000")  # Estimated debt payments

        net_cash_financing = cash_from_financing - cash_used_financing

        # Net cash flow
        net_cash_flow = net_cash_operations + net_cash_investing + net_cash_financing

        # Beginning cash (estimated)
        beginning_cash = Decimal("150000")
        ending_cash = beginning_cash + net_cash_flow

        return {
            "report_type": "cash_flow",
            "period": {
                "start_date": start_date.isoformat(),
                "end_date": end_date.isoformat(),
            },
            "cash_flows_from_operations": {
                "cash_received": float(cash_from_operations),
                "cash_paid": float(cash_used_operations),
                "net_cash_operations": float(net_cash_operations),
            },
            "cash_flows_from_investing": {
                "cash_received": float(cash_from_investing),
                "cash_paid": float(cash_used_investing),
                "net_cash_investing": float(net_cash_investing),
            },
            "cash_flows_from_financing": {
                "cash_received": float(cash_from_financing),
                "cash_paid": float(cash_used_financing),
                "net_cash_financing": float(net_cash_financing),
            },
            "net_cash_flow": float(net_cash_flow),
            "cash_position": {
                "beginning_cash": float(beginning_cash),
                "ending_cash": float(ending_cash),
            },
        }

    # Helper Methods

    async def _update_customer_credit_usage(
        self, db: AsyncSession, customer_id: UUID, amount: Decimal
    ) -> None:
        """Update customer's credit usage."""
        customer = await self.customer_crud.get(db, customer_id)
        if not customer:
            return

        # In a real system, you would track credit usage separately
        # For now, we'll just log it
        logger.info(f"Customer {customer_id} credit usage increased by {amount}")

    async def validate_invoice_for_payment(
        self, db: AsyncSession, invoice_id: UUID
    ) -> Dict[str, Any]:
        """Validate if an invoice is ready for payment."""
        invoice = await self.invoice_crud.get(db, invoice_id)
        if not invoice:
            return {"valid": False, "message": "Invoice not found"}

        if invoice.status == "paid":
            return {"valid": False, "message": "Invoice already paid"}

        if invoice.status == "cancelled":
            return {"valid": False, "message": "Invoice is cancelled"}

        if invoice.balance_due <= 0:
            return {"valid": False, "message": "Invoice has no balance due"}

        return {
            "valid": True,
            "invoice": {
                "number": invoice.invoice_number,
                "balance_due": float(invoice.balance_due),
                "due_date": invoice.due_date.isoformat(),
                "customer_id": str(invoice.customer_id),
            },
        }

    async def send_invoice_reminder(
        self, db: AsyncSession, invoice_id: UUID, reminder_type: str = "due_date"
    ) -> bool:
        """Send reminder for an invoice."""
        try:
            invoice = await self.invoice_crud.get(db, invoice_id)
            if not invoice:
                logger.warning(f"Invoice not found for reminder: {invoice_id}")
                return False

            # Validate invoice status
            if invoice.status in ["paid", "cancelled"]:
                logger.info(
                    f"Skipping reminder for invoice {invoice.invoice_number} with status {invoice.status}"
                )
                return False

            if invoice.balance_due <= 0:
                logger.info(
                    f"Skipping reminder for invoice {invoice.invoice_number} - no balance due"
                )
                return False

            # Get customer information
            customer = await self.customer_crud.get(db, invoice.customer_id)
            if not customer:
                logger.error(f"Customer not found for invoice {invoice.invoice_number}")
                return False

            # Determine reminder message based on type
            if reminder_type == "due_date":
                days_until_due = (invoice.due_date - datetime.now(timezone.utc)).days
                if days_until_due < 0:
                    logger.info(
                        f"Invoice {invoice.invoice_number} is already overdue - use 'overdue' reminder type"
                    )
                    return False

                subject = f"Reminder: Invoice {invoice.invoice_number} Due in {days_until_due} Days"
                message = (
                    f"Dear {customer.full_name},\n\n"
                    f"This is a friendly reminder that invoice {invoice.invoice_number} "
                    f"for ${invoice.balance_due:.2f} is due on {invoice.due_date.strftime('%Y-%m-%d')} "
                    f"({days_until_due} days from now).\n\n"
                    f"Payment Terms: {invoice.payment_terms}\n"
                    f"Total Amount: ${invoice.total_amount:.2f}\n"
                    f"Amount Paid: ${invoice.amount_paid:.2f}\n"
                    f"Balance Due: ${invoice.balance_due:.2f}\n\n"
                    f"Please ensure payment is made by the due date to avoid any late fees.\n\n"
                    f"Thank you for your business!"
                )

            elif reminder_type == "overdue":
                days_overdue = (datetime.now(timezone.utc) - invoice.due_date).days
                if days_overdue < 0:
                    logger.info(
                        f"Invoice {invoice.invoice_number} is not yet overdue - use 'due_date' reminder type"
                    )
                    return False

                subject = f"URGENT: Invoice {invoice.invoice_number} is {days_overdue} Days Overdue"
                message = (
                    f"Dear {customer.full_name},\n\n"
                    f"This is an urgent notice that invoice {invoice.invoice_number} "
                    f"for ${invoice.balance_due:.2f} is now {days_overdue} days overdue.\n\n"
                    f"Invoice Date: {invoice.invoice_date.strftime('%Y-%m-%d')}\n"
                    f"Due Date: {invoice.due_date.strftime('%Y-%m-%d')}\n"
                    f"Days Overdue: {days_overdue}\n"
                    f"Balance Due: ${invoice.balance_due:.2f}\n\n"
                    f"Please remit payment immediately to avoid additional late fees and "
                    f"potential collection action.\n\n"
                    f"If you have already made payment, please disregard this notice."
                )

            elif reminder_type == "final_notice":
                days_overdue = (datetime.now(timezone.utc) - invoice.due_date).days
                subject = f"FINAL NOTICE: Invoice {invoice.invoice_number} - Immediate Payment Required"
                message = (
                    f"Dear {customer.full_name},\n\n"
                    f"FINAL NOTICE: Invoice {invoice.invoice_number} for ${invoice.balance_due:.2f} "
                    f"is {days_overdue} days overdue and requires immediate payment.\n\n"
                    f"If payment is not received within 7 days, this account will be forwarded "
                    f"to our collections department.\n\n"
                    f"Balance Due: ${invoice.balance_due:.2f}\n\n"
                    f"Please contact us immediately if you have questions about this invoice."
                )

            else:
                logger.error(f"Invalid reminder type: {reminder_type}")
                return False

            # Create reminder record
            reminder_data = {
                "customer_id": customer.id,
                "invoice_id": invoice_id,
                "reminder_type": reminder_type,
                "subject": subject,
                "message": message,
                "sent_date": datetime.now(timezone.utc),
                "recipient_email": customer.email,
            }

            await self.save_reminder_record(db, reminder_data)

            # Update invoice notes
            reminder_note = (
                f"[{datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M:%S')}] "
                f"{reminder_type.upper()} reminder sent to {customer.email}"
            )
            current_notes = invoice.notes or ""
            updated_notes = f"{reminder_note}\n{current_notes}"

            await self.invoice_crud.update(
                db,
                db_obj=invoice,
                obj_in={
                    "notes": updated_notes,
                    "updated_at": datetime.now(timezone.utc),
                },
            )

            # Update invoice status to overdue if applicable
            if (
                reminder_type in ["overdue", "final_notice"]
                and invoice.status != "overdue"
            ):
                await self.invoice_crud.update(
                    db,
                    db_obj=invoice,
                    obj_in={
                        "status": "overdue",
                        "updated_at": datetime.now(timezone.utc),
                    },
                )

            logger.info(
                f"Invoice reminder sent successfully: {invoice.invoice_number} ({reminder_type}) to {customer.email}"
            )
            return True

        except Exception as e:
            logger.error(f"Failed to send invoice reminder: {e}")
            return False

    async def save_dispute(
        self, db: AsyncSession, dispute_data: Dict[str, Any]
    ) -> Dispute:
        """Save a new dispute record."""
        try:
            dispute = Dispute(**dispute_data)
            db.add(dispute)
            await db.commit()
            await db.refresh(dispute)

            logger.info(f"Dispute record created: {dispute.id}")
            return dispute

        except Exception as e:
            await db.rollback()
            logger.error(f"Failed to save dispute record: {e}")
            raise

    async def update_payment_status(
        self, db: AsyncSession, payment_id: UUID, status: str
    ) -> Payment:
        """Update payment status."""
        payment = await self.payment_crud.get(db, payment_id)
        if not payment:
            raise ValueError(f"Payment not found: {payment_id}")

        updated_payment = await self.payment_crud.update(
            db,
            db_obj=payment,
            obj_in={"status": status, "updated_at": datetime.now(timezone.utc)},
        )
        return updated_payment

    async def save_payment(
        self, db: AsyncSession, payment_data: Dict[str, Any]
    ) -> Payment:
        """Save a new payment record."""
        try:
            payment = Payment(**payment_data)
            db.add(payment)
            await db.commit()
            await db.refresh(payment)

            logger.info(f"Payment record created: {payment.id}")
            return payment

        except Exception as e:
            await db.rollback()
            logger.error(f"Failed to save payment record: {e}")
            raise

    async def save_receipt(
        self, db: AsyncSession, receipt_data: Dict[str, Any]
    ) -> Receipt:
        """Save a new receipt record."""
        try:
            receipt = Receipt(**receipt_data)
            db.add(receipt)
            await db.commit()
            await db.refresh(receipt)

            logger.info(f"Receipt record created: {receipt.id}")
            return receipt

        except Exception as e:
            await db.rollback()
            logger.error(f"Failed to save receipt record: {e}")
            raise

    async def save_subscription(
        self, db: AsyncSession, subscription_data: Dict[str, Any]
    ) -> Subscription:
        """Save a new subscription record."""
        try:
            subscription = Subscription(**subscription_data)
            db.add(subscription)
            await db.commit()
            await db.refresh(subscription)

            logger.info(f"Subscription record created: {subscription.id}")
            return subscription

        except Exception as e:
            await db.rollback()
            logger.error(f"Failed to save subscription record: {e}")
            raise

    async def save_credit_assessment(
        self, db: AsyncSession, assessment_data: Dict[str, Any]
    ) -> CreditAssessment:
        """Save a new credit assessment record."""
        try:
            assessment = CreditAssessment(**assessment_data)
            db.add(assessment)
            await db.commit()
            await db.refresh(assessment)

            logger.info(f"Credit assessment record created: {assessment.id}")
            return assessment

        except Exception as e:
            await db.rollback()
            logger.error(f"Failed to save credit assessment record: {e}")
            raise

    async def save_credit_score(
        self, db: AsyncSession, score_data: Dict[str, Any]
    ) -> CreditScore:
        """Save a new credit score record."""
        try:
            score = CreditScore(**score_data)
            db.add(score)
            await db.commit()
            await db.refresh(score)

            logger.info(f"Credit score record created: {score.id}")
            return score

        except Exception as e:
            await db.rollback()
            logger.error(f"Failed to save credit score record: {e}")
            raise

    async def save_credit_limit_review(
        self, db: AsyncSession, review_data: Dict[str, Any]
    ) -> CreditLimitReview:
        """Save a new credit limit review record."""
        try:
            review = CreditLimitReview(**review_data)
            db.add(review)
            await db.commit()
            await db.refresh(review)

            logger.info(f"Credit limit review record created: {review.id}")
            return review

        except Exception as e:
            await db.rollback()
            logger.error(f"Failed to save credit limit review record: {e}")
            raise

    async def get_outstanding_invoices(self, db: AsyncSession) -> List[Invoice]:
        """Get all outstanding invoices."""
        query = select(Invoice).where(
            and_(Invoice.status.not_in(["paid", "cancelled"]), Invoice.balance_due > 0)
        )

        result = await db.execute(query)
        invoices = result.scalars().all()
        return invoices

    async def save_collection_record(
        self, db: AsyncSession, collection_data: Dict[str, Any]
    ) -> CollectionRecord:
        """Save a new collection record."""
        try:
            collection_record = CollectionRecord(**collection_data)
            db.add(collection_record)
            await db.commit()
            await db.refresh(collection_record)

            logger.info(f"Collection record created: {collection_record.id}")
            return collection_record

        except Exception as e:
            await db.rollback()
            logger.error(f"Failed to save collection record: {e}")
            raise

    async def get_collection_history(
        self, db: AsyncSession, customer_id: UUID
    ) -> List[CollectionRecord]:
        """Get collection history for a customer."""
        query = (
            select(CollectionRecord)
            .where(CollectionRecord.customer_id == customer_id)
            .order_by(CollectionRecord.created_at.desc())
        )

        result = await db.execute(query)
        records = result.scalars().all()
        return records

    async def save_credit_dispute(
        self, db: AsyncSession, dispute_data: Dict[str, Any]
    ) -> Dispute:
        """Save a new credit dispute record."""
        try:
            dispute = Dispute(**dispute_data)
            db.add(dispute)
            await db.commit()
            await db.refresh(dispute)

            logger.info(f"Credit dispute record created: {dispute.id}")
            return dispute

        except Exception as e:
            await db.rollback()
            logger.error(f"Failed to save credit dispute record: {e}")
            raise

    async def get_last_invoice(
        self, db: AsyncSession, customer_id: UUID
    ) -> Optional[Invoice]:
        """Get the last invoice for a customer."""
        query = (
            select(Invoice)
            .where(Invoice.customer_id == customer_id)
            .order_by(Invoice.invoice_date.desc())
            .limit(1)
        )

        result = await db.execute(query)
        invoice = result.scalars().first()
        return invoice

    async def update_invoice(
        self, db: AsyncSession, invoice_id: UUID, update_data: Dict[str, Any]
    ) -> Invoice:
        """Update an existing invoice record."""
        invoice = await self.invoice_crud.get(db, invoice_id)
        if not invoice:
            raise ValueError(f"Invoice not found: {invoice_id}")

        updated_invoice = await self.invoice_crud.update(
            db, db_obj=invoice, obj_in=update_data
        )
        return updated_invoice

    async def save_invoice(
        self, db: AsyncSession, invoice_data: Dict[str, Any]
    ) -> Invoice:
        """Save a new invoice record."""
        try:
            invoice = Invoice(**invoice_data)
            db.add(invoice)
            await db.commit()
            await db.refresh(invoice)

            logger.info(f"Invoice record created: {invoice.id}")
            return invoice

        except Exception as e:
            await db.rollback()
            logger.error(f"Failed to save invoice record: {e}")
            raise

    async def get_payment_history(
        self, db: AsyncSession, customer_id: UUID
    ) -> List[Payment]:
        """Get payment history for a customer."""
        query = (
            select(Payment)
            .join(Invoice)
            .where(Invoice.customer_id == customer_id)
            .order_by(Payment.payment_date.desc())
        )

        result = await db.execute(query)
        payments = result.scalars().all()
        return payments

    async def save_payment_plan(
        self, db: AsyncSession, plan_data: Dict[str, Any]
    ) -> PaymentPlan:
        """Save a new payment plan record."""
        try:
            plan = PaymentPlan(**plan_data)
            db.add(plan)
            await db.commit()
            await db.refresh(plan)

            logger.info(f"Payment plan record created: {plan.id}")
            return plan

        except Exception as e:
            await db.rollback()
            logger.error(f"Failed to save payment plan record: {e}")
            raise

    async def save_risk_report(
        self, db: AsyncSession, report_data: Dict[str, Any]
    ) -> RiskReport:
        """Save a new risk report record."""
        try:
            report = RiskReport(**report_data)
            db.add(report)
            await db.commit()
            await db.refresh(report)

            logger.info(f"Risk report record created: {report.id}")
            return report

        except Exception as e:
            await db.rollback()
            logger.error(f"Failed to save risk report record: {e}")
            raise
