# src/external/payment_gateway.py
"""
Payment gateway integration for processing customer payments.
Supports multiple payment processors with unified interface.
"""

import logging
from datetime import datetime, timezone
from decimal import Decimal
from enum import Enum
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field, field_validator

from .base_service import BaseExternalService, ExternalServiceError, ServiceConfig

logger = logging.getLogger(__name__)


class PaymentProcessor(str, Enum):
    """Supported payment processors"""

    STRIPE = "stripe"
    PAYPAL = "paypal"
    SQUARE = "square"
    AUTHORIZE_NET = "authorize_net"
    BRAINTREE = "braintree"


class Currency(str, Enum):
    """Supported currencies"""

    USD = "usd"
    EUR = "eur"
    GBP = "gbp"
    CAD = "cad"
    AUD = "aud"
    JPY = "jpy"


class PaymentMethodType(str, Enum):
    """Payment method types"""

    CARD = "card"
    BANK_ACCOUNT = "bank_account"
    PAYPAL = "paypal"
    APPLE_PAY = "apple_pay"
    GOOGLE_PAY = "google_pay"
    ACH = "ach"


class PaymentStatus(str, Enum):
    """Payment statuses"""

    PENDING = "pending"
    PROCESSING = "processing"
    SUCCEEDED = "succeeded"
    FAILED = "failed"
    CANCELED = "canceled"
    REFUNDED = "refunded"
    PARTIALLY_REFUNDED = "partially_refunded"


class CardDetails(BaseModel):
    """Credit/debit card details"""

    number: str
    exp_month: int
    exp_year: int
    cvc: str
    name: Optional[str] = None
    address_line1: Optional[str] = None
    address_line2: Optional[str] = None
    address_city: Optional[str] = None
    address_state: Optional[str] = None
    address_zip: Optional[str] = None
    address_country: Optional[str] = None

    @field_validator("number")
    @classmethod
    def validate_card_number(cls, v):
        """Validate card number using Luhn algorithm"""
        # Remove spaces and dashes
        v = v.replace(" ", "").replace("-", "")

        if not v.isdigit():
            raise ValueError("Card number must contain only digits")

        # Luhn algorithm
        def luhn_checksum(card_number):
            def digits_of(n):
                return [int(d) for d in str(n)]

            digits = digits_of(card_number)
            odd_digits = digits[-1::-2]
            even_digits = digits[-2::-2]
            checksum = sum(odd_digits)
            for d in even_digits:
                checksum += sum(digits_of(d * 2))
            return checksum % 10

        if luhn_checksum(v) != 0:
            raise ValueError("Invalid card number")

        return v

    @field_validator("exp_month")
    @classmethod
    def validate_exp_month(cls, v):
        if v < 1 or v > 12:
            raise ValueError("Expiration month must be between 1 and 12")
        return v

    @field_validator("exp_year")
    @classmethod
    def validate_exp_year(cls, v):
        current_year = datetime.now().year
        if v < current_year or v > current_year + 20:
            raise ValueError("Invalid expiration year")
        return v


class PaymentRequest(BaseModel):
    """Payment request model"""

    amount: Decimal = Field(
        ..., gt=0, decimal_places=2
    )  # Positive decimal with 2 places
    currency: Currency = Currency.USD
    description: str
    customer_email: Optional[str] = None
    customer_name: Optional[str] = None
    customer_id: Optional[str] = None  # Existing customer ID

    # Payment method
    payment_method_type: PaymentMethodType = PaymentMethodType.CARD
    payment_method_id: Optional[str] = None  # Saved payment method
    card_details: Optional[CardDetails] = None  # New card
    token: Optional[str] = None  # Payment token from frontend

    # Metadata
    order_id: Optional[str] = None
    invoice_id: Optional[str] = None
    metadata: Dict[str, str] = Field(default_factory=dict)

    # Options
    capture: bool = True  # Whether to capture immediately
    setup_future_usage: Optional[str] = None  # 'on_session' or 'off_session'
    receipt_email: Optional[str] = None

    @field_validator("amount")
    @classmethod
    def convert_amount(cls, v):
        """Convert to cents/pence for payment processors"""
        return v


class PaymentResponse(BaseModel):
    """Payment response model"""

    payment_id: str
    status: PaymentStatus
    processor: PaymentProcessor
    amount: Decimal
    currency: Currency
    created_at: datetime
    customer_id: Optional[str] = None
    payment_method_id: Optional[str] = None
    requires_action: bool = False  # For 3D Secure
    action_url: Optional[str] = None
    error_message: Optional[str] = None
    processor_response: Optional[Dict[str, Any]] = None


class RefundRequest(BaseModel):
    """Refund request model"""

    payment_id: str
    amount: Optional[Decimal] = None  # Partial refund if specified
    reason: Optional[str] = None
    metadata: Dict[str, str] = Field(default_factory=dict)


class RefundResponse(BaseModel):
    """Refund response model"""

    refund_id: str
    payment_id: str
    amount: Decimal
    status: PaymentStatus
    created_at: datetime
    processor_response: Optional[Dict[str, Any]] = None


class PaymentGateway(BaseExternalService[PaymentRequest]):
    """
    Payment gateway with support for multiple processors.
    """

    def __init__(self, config: ServiceConfig, processor: PaymentProcessor = None):
        super().__init__(config, "payment_gateway")
        self.processor = processor or PaymentProcessor.STRIPE
        self.fallback_processors = []

    async def create_payment(self, payment_request: PaymentRequest) -> PaymentResponse:
        """
        Create a payment.
        """
        processors_to_try = [self.processor] + self.fallback_processors

        for processor in processors_to_try:
            try:
                logger.info(f"Attempting payment via {processor.value}")

                if processor == PaymentProcessor.STRIPE:
                    return await self._create_payment_via_stripe(payment_request)
                elif processor == PaymentProcessor.PAYPAL:
                    return await self._create_payment_via_paypal(payment_request)
                elif processor == PaymentProcessor.SQUARE:
                    return await self._create_payment_via_square(payment_request)
                elif processor == PaymentProcessor.AUTHORIZE_NET:
                    return await self._create_payment_via_authnet(payment_request)
                elif processor == PaymentProcessor.BRAINTREE:
                    return await self._create_payment_via_braintree(payment_request)

            except Exception as e:
                logger.warning(f"Failed to process via {processor.value}: {e}")
                if processor == processors_to_try[-1]:
                    raise ExternalServiceError(
                        "payment_gateway", f"All payment processors failed: {e}"
                    )
                continue

        raise ExternalServiceError("payment_gateway", "No payment processors available")

    async def _create_payment_via_stripe(
        self, payment: PaymentRequest
    ) -> PaymentResponse:
        """Process payment via Stripe"""

        # Convert amount to cents
        amount_in_cents = int(payment.amount * 100)

        stripe_data = {
            "amount": amount_in_cents,
            "currency": payment.currency.value,
            "description": payment.description,
            "metadata": payment.metadata,
            "capture": payment.capture,
            "receipt_email": payment.receipt_email,
        }

        # Add customer if exists
        if payment.customer_id:
            stripe_data["customer"] = payment.customer_id

        # Add payment method
        if payment.payment_method_id:
            stripe_data["payment_method"] = payment.payment_method_id
            stripe_data["confirm"] = True
        elif payment.token:
            stripe_data["source"] = payment.token
        elif payment.card_details:
            # Create payment method first
            card = payment.card_details

            # Create payment method
            pm_data = {
                "type": "card",
                "card": {
                    "number": card.number,
                    "exp_month": card.exp_month,
                    "exp_year": card.exp_year,
                    "cvc": card.cvc,
                },
            }

            if card.name:
                pm_data["billing_details"] = {"name": card.name}

            # Create payment method
            pm_response = await self._make_request(
                method="POST", endpoint="/v1/payment_methods", data=pm_data
            )

            payment_method_id = pm_response["id"]
            stripe_data["payment_method"] = payment_method_id
            stripe_data["confirm"] = True

        # Handle 3D Secure
        if payment.setup_future_usage:
            stripe_data["setup_future_usage"] = payment.setup_future_usage

        response = await self._make_request(
            method="POST", endpoint="/v1/payment_intents", data=stripe_data
        )

        # Check if action required (3D Secure)
        requires_action = response.get("status") == "requires_action"
        action_url = None
        if requires_action:
            # Get next action URL
            next_action = response.get("next_action")
            if next_action and next_action.get("type") == "redirect_to_url":
                action_url = next_action.get("redirect_to_url", {}).get("url")

        return PaymentResponse(
            payment_id=response["id"],
            status=PaymentStatus(response.get("status", "pending")),
            processor=PaymentProcessor.STRIPE,
            amount=payment.amount,
            currency=payment.currency,
            created_at=datetime.fromtimestamp(response["created"]),
            customer_id=response.get("customer"),
            payment_method_id=response.get("payment_method"),
            requires_action=requires_action,
            action_url=action_url,
            processor_response=response,
        )

    async def _create_payment_via_paypal(
        self, payment: PaymentRequest
    ) -> PaymentResponse:
        """Process payment via PayPal"""
        # First get access token
        auth_response = await self._make_request(
            method="POST",
            endpoint="/v1/oauth2/token",
            data={"grant_type": "client_credentials"},
            headers={
                "Authorization": f"Basic {self._get_paypal_auth_header()}",
                "Content-Type": "application/x-www-form-urlencoded",
            },
        )

        access_token = auth_response["access_token"]

        # Create order
        order_data = {
            "intent": "CAPTURE" if payment.capture else "AUTHORIZE",
            "purchase_units": [
                {
                    "amount": {
                        "currency_code": payment.currency.value.upper(),
                        "value": str(payment.amount),
                    },
                    "description": payment.description,
                    "custom_id": payment.order_id or payment.invoice_id or "",
                    "invoice_id": payment.invoice_id or "",
                    "payment_linked_group": "INVOICE" if payment.invoice_id else None,
                }
            ],
            "payment_source": {
                "paypal": {
                    "experience_context": {
                        "payment_method_preference": "IMMEDIATE_PAYMENT_REQUIRED",
                        "brand_name": "Beaver's Choice Paper Company",
                        "locale": "en-US",
                        "landing_page": "LOGIN",
                        "user_action": "PAY_NOW",
                        "return_url": "https://beaverschoice.com/payment/success",
                        "cancel_url": "https://beaverschoice.com/payment/cancel",
                    }
                }
            },
        }

        order_response = await self._make_request(
            method="POST",
            endpoint="/v2/checkout/orders",
            data=order_data,
            headers={"Authorization": f"Bearer {access_token}"},
        )

        # For immediate capture, capture the payment
        payment_id = order_response["id"]

        if payment.capture and order_response["status"] == "APPROVED":
            capture_response = await self._make_request(
                method="POST",
                endpoint=f"/v2/checkout/orders/{payment_id}/capture",
                data={},
                headers={"Authorization": f"Bearer {access_token}"},
            )
            status = capture_response["status"]
        else:
            status = order_response["status"]

        # Map PayPal status to our status
        status_map = {
            "CREATED": PaymentStatus.PENDING,
            "SAVED": PaymentStatus.PENDING,
            "APPROVED": PaymentStatus.PROCESSING,
            "VOIDED": PaymentStatus.CANCELED,
            "COMPLETED": PaymentStatus.SUCCEEDED,
            "PAYER_ACTION_REQUIRED": PaymentStatus.PENDING,
        }

        return PaymentResponse(
            payment_id=payment_id,
            status=status_map.get(status, PaymentStatus.PENDING),
            processor=PaymentProcessor.PAYPAL,
            amount=payment.amount,
            currency=payment.currency,
            created_at=datetime.now(timezone.utc),
            requires_action=status == "PAYER_ACTION_REQUIRED",
            action_url=(
                order_response.get("links", [{}])[1].get("href")
                if status == "PAYER_ACTION_REQUIRED"
                else None
            ),
            processor_response=order_response,
        )

    async def _create_payment_via_square(
        self, payment: PaymentRequest
    ) -> PaymentResponse:
        """Process payment via Square"""
        square_data = {
            "source_id": payment.token or payment.payment_method_id,
            "idempotency_key": f"payment_{int(datetime.now(timezone.utc).timestamp())}",
            "amount_money": {
                "amount": int(payment.amount * 100),  # Convert to cents
                "currency": payment.currency.value.upper(),
            },
            "customer_id": payment.customer_id,
            "reference_id": payment.order_id,
            "note": payment.description,
            "autocomplete": payment.capture,
        }

        if payment.card_details:
            # Mock implementation for development/testing
            # In production, this would use Square's frontend SDK for secure card processing
            logger.warning(
                "Using mock card processing - replace with Square SDK in production"
            )
            square_data["source_id"] = "cnon:mock_card_nonce_" + str(
                int(datetime.now(timezone.utc).timestamp())
            )

        response = await self._make_request(
            method="POST",
            endpoint="/v2/payments",
            data=square_data,
            headers={
                "Authorization": f"Bearer {self.config.api_key}",
                "Square-Version": "2023-09-25",
            },
        )

        payment_data = response.get("payment", {})

        # Map Square status to our status
        status_map = {
            "PENDING": PaymentStatus.PENDING,
            "APPROVED": PaymentStatus.SUCCEEDED,
            "COMPLETED": PaymentStatus.SUCCEEDED,
            "CANCELED": PaymentStatus.CANCELED,
            "FAILED": PaymentStatus.FAILED,
        }

        return PaymentResponse(
            payment_id=payment_data.get("id", ""),
            status=status_map.get(
                payment_data.get("status", ""), PaymentStatus.PENDING
            ),
            processor=PaymentProcessor.SQUARE,
            amount=payment.amount,
            currency=payment.currency,
            created_at=datetime.fromisoformat(
                payment_data.get("created_at", datetime.now(timezone.utc).isoformat())
            ),
            customer_id=payment_data.get("customer_id"),
            processor_response=response,
        )

    async def _create_payment_via_authnet(
        self, payment: PaymentRequest
    ) -> PaymentResponse:
        """Process payment via Authorize.Net"""
        # Authorize.Net uses XML API
        import xml.etree.ElementTree as ET

        if not payment.card_details:
            raise ValueError("Card details required for Authorize.Net")

        card = payment.card_details

        # Create XML request
        root = ET.Element(
            "createTransactionRequest", xmlns="AnetApi/xml/v1/schema/AnetApiSchema.xsd"
        )

        # Add authentication
        merchant_auth = ET.SubElement(root, "merchantAuthentication")
        ET.SubElement(merchant_auth, "name").text = self.config.api_key
        ET.SubElement(merchant_auth, "transactionKey").text = self.config.api_secret

        # Transaction request
        transaction_request = ET.SubElement(root, "transactionRequest")
        ET.SubElement(transaction_request, "transactionType").text = (
            "authCaptureTransaction" if payment.capture else "authOnlyTransaction"
        )

        # Amount
        amount_elem = ET.SubElement(transaction_request, "amount")
        amount_elem.text = str(payment.amount)

        # Payment
        payment_elem = ET.SubElement(transaction_request, "payment")
        credit_card = ET.SubElement(payment_elem, "creditCard")
        ET.SubElement(credit_card, "cardNumber").text = card.number
        ET.SubElement(credit_card, "expirationDate").text = (
            f"{card.exp_month:02d}-{card.exp_year}"
        )
        if card.cvc:
            ET.SubElement(credit_card, "cardCode").text = card.cvc

        # Order
        order_elem = ET.SubElement(transaction_request, "order")
        ET.SubElement(order_elem, "invoiceNumber").text = payment.order_id or ""
        ET.SubElement(order_elem, "description").text = payment.description

        # Convert to string
        xml_str = ET.tostring(root, encoding="unicode")

        headers = {"Content-Type": "text/xml", "Accept": "text/xml"}

        async with self.session.post(
            self.config.base_url, data=xml_str, headers=headers
        ) as response:
            if response.status == 200:
                response_text = await response.text()
                response_xml = ET.fromstring(response_text)

                # Parse response
                messages = response_xml.find(".//messages")
                result_code = (
                    messages.find("resultCode").text if messages is not None else None
                )

                if result_code == "Ok":
                    transaction = response_xml.find(".//transactionResponse")
                    trans_id = (
                        transaction.find("transId").text
                        if transaction is not None
                        else "unknown"
                    )

                    return PaymentResponse(
                        payment_id=trans_id,
                        status=PaymentStatus.SUCCEEDED,
                        processor=PaymentProcessor.AUTHORIZE_NET,
                        amount=payment.amount,
                        currency=payment.currency,
                        created_at=datetime.now(timezone.utc),
                        processor_response={"raw": response_text},
                    )
                else:
                    error_elem = (
                        messages.find("message") if messages is not None else None
                    )
                    error_text = (
                        error_elem.find("text").text
                        if error_elem is not None
                        else "Unknown error"
                    )
                    raise ExternalServiceError(
                        "payment_gateway", f"Authorize.Net error: {error_text}"
                    )
            else:
                error_text = await response.text()
                raise ExternalServiceError(
                    "payment_gateway",
                    f"Authorize.Net API error: {error_text}",
                    response.status,
                )

    async def _create_payment_via_braintree(
        self, payment: PaymentRequest
    ) -> PaymentResponse:
        """Process payment via Braintree"""
        # Note: Braintree typically uses server-side SDK, but this implements the REST API

        # Prepare transaction data
        braintree_data = {
            "transaction": {
                "amount": str(payment.amount),
                "type": "sale" if payment.capture else "authorization",
                "merchantAccountId": self.config.api_secret or "default",
                "orderId": payment.order_id,
                "options": {
                    "submitForSettlement": payment.capture,
                    "storeInVaultOnSuccess": payment.setup_future_usage is not None,
                },
            }
        }

        # Add customer information
        if payment.customer_id:
            braintree_data["transaction"]["customerId"] = payment.customer_id
        elif payment.customer_email or payment.customer_name:
            braintree_data["transaction"]["customer"] = {}
            if payment.customer_email:
                braintree_data["transaction"]["customer"][
                    "email"
                ] = payment.customer_email
            if payment.customer_name:
                braintree_data["transaction"]["customer"][
                    "firstName"
                ] = payment.customer_name.split()[0]
                if len(payment.customer_name.split()) > 1:
                    braintree_data["transaction"]["customer"]["lastName"] = " ".join(
                        payment.customer_name.split()[1:]
                    )

        # Add payment method
        if payment.payment_method_id:
            braintree_data["transaction"][
                "paymentMethodToken"
            ] = payment.payment_method_id
        elif payment.token:
            braintree_data["transaction"]["paymentMethodNonce"] = payment.token
        elif payment.card_details:
            # Create credit card object
            card = payment.card_details
            braintree_data["transaction"]["creditCard"] = {
                "number": card.number,
                "expirationMonth": f"{card.exp_month:02d}",
                "expirationYear": str(card.exp_year),
                "cvv": card.cvc,
            }

            if card.name:
                braintree_data["transaction"]["creditCard"][
                    "cardholderName"
                ] = card.name

            # Add billing address if provided
            if any(
                [
                    card.address_line1,
                    card.address_city,
                    card.address_state,
                    card.address_zip,
                ]
            ):
                billing_address = {}
                if card.address_line1:
                    billing_address["streetAddress"] = card.address_line1
                if card.address_line2:
                    billing_address["extendedAddress"] = card.address_line2
                if card.address_city:
                    billing_address["locality"] = card.address_city
                if card.address_state:
                    billing_address["region"] = card.address_state
                if card.address_zip:
                    billing_address["postalCode"] = card.address_zip
                if card.address_country:
                    billing_address["countryCodeAlpha2"] = card.address_country

                braintree_data["transaction"]["billing"] = billing_address
        else:
            raise ValueError("Payment method required for Braintree transaction")

        # Add metadata as custom fields
        if payment.metadata:
            braintree_data["transaction"]["customFields"] = payment.metadata

        # Add description
        if payment.description:
            braintree_data["transaction"]["descriptor"] = {
                "name": (
                    payment.description[:22]
                    if len(payment.description) > 22
                    else payment.description
                )
            }

        # Add invoice ID if provided
        if payment.invoice_id:
            braintree_data["transaction"]["purchaseOrderNumber"] = payment.invoice_id

        # Make the API request
        try:
            response = await self._make_request(
                method="POST",
                endpoint="/merchants/{merchant_id}/transactions".format(
                    merchant_id=self.config.api_key or "default_merchant"
                ),
                data=braintree_data,
                headers={
                    "Authorization": f"Basic {self._get_braintree_auth_header()}",
                    "Content-Type": "application/json",
                    "Accept": "application/json",
                    "Braintree-Version": "2019-01-01",
                },
            )

            transaction = response.get("transaction", {})

            # Check for processor response
            processor_response_code = transaction.get("processorResponseCode")
            if processor_response_code and processor_response_code != "1000":
                # Non-approved response
                processor_response_text = transaction.get(
                    "processorResponseText", "Unknown error"
                )
                logger.warning(
                    f"Braintree processor declined: {processor_response_text}"
                )

            # Map Braintree status to our status
            status_map = {
                "authorized": PaymentStatus.SUCCEEDED,
                "authorizing": PaymentStatus.PROCESSING,
                "submitted_for_settlement": PaymentStatus.PROCESSING,
                "settling": PaymentStatus.PROCESSING,
                "settlement_pending": PaymentStatus.PROCESSING,
                "settled": PaymentStatus.SUCCEEDED,
                "settlement_confirmed": PaymentStatus.SUCCEEDED,
                "settlement_declined": PaymentStatus.FAILED,
                "failed": PaymentStatus.FAILED,
                "gateway_rejected": PaymentStatus.FAILED,
                "processor_declined": PaymentStatus.FAILED,
                "voided": PaymentStatus.CANCELED,
            }

            braintree_status = transaction.get("status", "").lower()
            our_status = status_map.get(braintree_status, PaymentStatus.PENDING)

            # Parse created_at timestamp
            created_at_str = transaction.get("createdAt")
            if created_at_str:
                try:
                    created_at = datetime.fromisoformat(
                        created_at_str.replace("Z", "+00:00")
                    )
                except (ValueError, AttributeError):
                    created_at = datetime.now(timezone.utc)
            else:
                created_at = datetime.now(timezone.utc)

            # Extract customer ID from response
            customer_id = None
            if "customer" in transaction:
                customer_id = transaction["customer"].get("id")
            elif "customerId" in transaction:
                customer_id = transaction["customerId"]

            # Extract payment method token
            payment_method_id = None
            if "creditCard" in transaction:
                payment_method_id = transaction["creditCard"].get("token")
            elif "paymentMethodToken" in transaction:
                payment_method_id = transaction["paymentMethodToken"]

            # Build error message if failed
            error_message = None
            if our_status == PaymentStatus.FAILED:
                error_message = transaction.get(
                    "processorResponseText"
                ) or transaction.get("gatewayRejectionReason")

            return PaymentResponse(
                payment_id=transaction.get("id", ""),
                status=our_status,
                processor=PaymentProcessor.BRAINTREE,
                amount=payment.amount,
                currency=payment.currency,
                created_at=created_at,
                customer_id=customer_id,
                payment_method_id=payment_method_id,
                requires_action=False,  # Braintree 3D Secure handled differently
                action_url=None,
                error_message=error_message,
                processor_response=response,
            )

        except ExternalServiceError:
            raise
        except Exception as e:
            logger.error(f"Braintree payment processing error: {e}")
            raise ExternalServiceError(
                "payment_gateway", f"Braintree payment failed: {str(e)}"
            )

    async def create_refund(self, refund_request: RefundRequest) -> RefundResponse:
        """Create a refund for a payment"""
        if self.processor == PaymentProcessor.STRIPE:
            return await self._create_refund_via_stripe(refund_request)
        elif self.processor == PaymentProcessor.PAYPAL:
            return await self._create_refund_via_paypal(refund_request)
        elif self.processor == PaymentProcessor.SQUARE:
            return await self._create_refund_via_square(refund_request)
        else:
            # Mock implementation for unsupported processors
            logger.warning(f"Using mock refund for {self.processor.value}")
            return RefundResponse(
                refund_id=f"mock_refund_{int(datetime.now(timezone.utc).timestamp())}",
                payment_id=refund_request.payment_id,
                amount=refund_request.amount or Decimal("0.00"),
                currency=refund_request.currency or Currency.USD,
                status=PaymentStatus.SUCCEEDED,
                processor=self.processor,
                created_at=datetime.now(timezone.utc),
            )

    async def _create_refund_via_stripe(self, refund: RefundRequest) -> RefundResponse:
        """Create refund via Stripe"""
        refund_data = {"payment_intent": refund.payment_id, "metadata": refund.metadata}

        if refund.amount:
            # Convert to cents
            refund_data["amount"] = int(refund.amount * 100)

        if refund.reason:
            refund_data["reason"] = refund.reason

        response = await self._make_request(
            method="POST", endpoint="/v1/refunds", data=refund_data
        )

        return RefundResponse(
            refund_id=response["id"],
            payment_id=refund.payment_id,
            amount=Decimal(response["amount"]) / 100,
            status=PaymentStatus(response["status"]),
            created_at=datetime.fromtimestamp(response["created"]),
            processor_response=response,
        )

    async def get_payment(self, payment_id: str) -> PaymentResponse:
        """Get payment details"""
        if self.processor == PaymentProcessor.STRIPE:
            response = await self._make_request(
                method="GET", endpoint=f"/v1/payment_intents/{payment_id}"
            )

            return PaymentResponse(
                payment_id=response["id"],
                status=PaymentStatus(response["status"]),
                processor=PaymentProcessor.STRIPE,
                amount=Decimal(response["amount"]) / 100,
                currency=Currency(response["currency"]),
                created_at=datetime.fromtimestamp(response["created"]),
                customer_id=response.get("customer"),
                payment_method_id=response.get("payment_method"),
                processor_response=response,
            )
        elif self.processor == PaymentProcessor.PAYPAL:
            return await self._get_payment_via_paypal(payment_id)
        elif self.processor == PaymentProcessor.SQUARE:
            return await self._get_payment_via_square(payment_id)
        else:
            # Mock implementation for unsupported processors
            logger.warning(f"Using mock get_payment for {self.processor.value}")
            return PaymentResponse(
                payment_id=payment_id,
                status=PaymentStatus.SUCCEEDED,
                processor=self.processor,
                amount=Decimal("100.00"),
                currency=Currency.USD,
                created_at=datetime.now(timezone.utc),
            )

    def _get_paypal_auth_header(self) -> str:
        """Get PayPal Basic Auth header"""
        import base64

        auth_string = f"{self.config.api_key}:{self.config.api_secret}"
        return base64.b64encode(auth_string.encode()).decode()

    def _get_braintree_auth_header(self) -> str:
        """Get Braintree auth header"""
        import base64

        # Braintree uses public and private keys
        auth_string = f"{self.config.api_key}:{self.config.api_secret}"
        return base64.b64encode(auth_string.encode()).decode()

    async def create_customer(
        self, email: str, name: Optional[str] = None, metadata: Dict[str, str] = None
    ) -> Dict[str, Any]:
        """Create a customer in the payment processor"""
        if self.processor == PaymentProcessor.STRIPE:
            customer_data = {"email": email, "name": name, "metadata": metadata or {}}

            response = await self._make_request(
                method="POST", endpoint="/v1/customers", data=customer_data
            )

            return {
                "customer_id": response["id"],
                "email": response["email"],
                "name": response.get("name"),
                "processor": PaymentProcessor.STRIPE.value,
                "created_at": datetime.fromtimestamp(response["created"]),
                "processor_response": response,
            }

        elif self.processor == PaymentProcessor.PAYPAL:
            # Get access token first
            auth_response = await self._make_request(
                method="POST",
                endpoint="/v1/oauth2/token",
                data={"grant_type": "client_credentials"},
                headers={
                    "Authorization": f"Basic {self._get_paypal_auth_header()}",
                    "Content-Type": "application/x-www-form-urlencoded",
                },
            )

            access_token = auth_response["access_token"]

            # Create customer (PayPal uses "customer" endpoint for vault)
            customer_data = {
                "email_address": email,
                "name": {
                    "given_name": name.split()[0] if name else "",
                    "surname": (
                        " ".join(name.split()[1:])
                        if name and len(name.split()) > 1
                        else ""
                    ),
                },
                "metadata": metadata or {},
            }

            response = await self._make_request(
                method="POST",
                endpoint="/v2/customer/partners/merchant-integrations/customers",
                data=customer_data,
                headers={"Authorization": f"Bearer {access_token}"},
            )

            return {
                "customer_id": response["customer_id"],
                "email": email,
                "name": name,
                "processor": PaymentProcessor.PAYPAL.value,
                "created_at": datetime.now(timezone.utc),
                "processor_response": response,
            }

        elif self.processor == PaymentProcessor.SQUARE:
            # Square customer creation
            customer_data = {
                "idempotency_key": f"customer_{int(datetime.now(timezone.utc).timestamp())}",
                "email_address": email,
                "given_name": name.split()[0] if name else "",
                "family_name": (
                    " ".join(name.split()[1:]) if name and len(name.split()) > 1 else ""
                ),
                "reference_id": metadata.get("reference_id") if metadata else None,
            }

            response = await self._make_request(
                method="POST",
                endpoint="/v2/customers",
                data=customer_data,
                headers={
                    "Authorization": f"Bearer {self.config.api_key}",
                    "Square-Version": "2023-09-25",
                },
            )

            customer = response.get("customer", {})
            return {
                "customer_id": customer.get("id", ""),
                "email": customer.get("email_address"),
                "name": f"{customer.get('given_name', '')} {customer.get('family_name', '')}".strip(),
                "processor": PaymentProcessor.SQUARE.value,
                "created_at": datetime.fromisoformat(
                    customer.get("created_at", datetime.now(timezone.utc).isoformat())
                ),
                "processor_response": response,
            }

        elif self.processor == PaymentProcessor.AUTHORIZE_NET:
            # Authorize.Net customer profile
            import xml.etree.ElementTree as ET

            root = ET.Element(
                "createCustomerProfileRequest",
                xmlns="AnetApi/xml/v1/schema/AnetApiSchema.xsd",
            )

            merchant_auth = ET.SubElement(root, "merchantAuthentication")
            ET.SubElement(merchant_auth, "name").text = self.config.api_key
            ET.SubElement(merchant_auth, "transactionKey").text = self.config.api_secret

            profile = ET.SubElement(root, "profile")
            ET.SubElement(profile, "merchantCustomerId").text = metadata.get(
                "merchant_customer_id",
                f"cust_{int(datetime.now(timezone.utc).timestamp())}",
            )
            ET.SubElement(profile, "email").text = email
            if name:
                ET.SubElement(profile, "description").text = name

            xml_str = ET.tostring(root, encoding="unicode")

            async with self.session.post(
                self.config.base_url,
                data=xml_str,
                headers={"Content-Type": "text/xml", "Accept": "text/xml"},
            ) as response:
                if response.status == 200:
                    response_text = await response.text()
                    response_xml = ET.fromstring(response_text)

                    messages = response_xml.find(".//messages")
                    result_code = (
                        messages.find("resultCode").text
                        if messages is not None
                        else None
                    )

                    if result_code == "Ok":
                        customer_profile_id = response_xml.find(
                            ".//customerProfileId"
                        ).text

                        return {
                            "customer_id": customer_profile_id,
                            "email": email,
                            "name": name,
                            "processor": PaymentProcessor.AUTHORIZE_NET.value,
                            "created_at": datetime.now(timezone.utc),
                            "processor_response": {"raw": response_text},
                        }
                    else:
                        error_elem = (
                            messages.find("message") if messages is not None else None
                        )
                        error_text = (
                            error_elem.find("text").text
                            if error_elem is not None
                            else "Unknown error"
                        )
                        raise ExternalServiceError(
                            "payment_gateway", f"Authorize.Net error: {error_text}"
                        )
                else:
                    error_text = await response.text()
                    raise ExternalServiceError(
                        "payment_gateway",
                        f"Authorize.Net API error: {error_text}",
                        response.status,
                    )

        elif self.processor == PaymentProcessor.BRAINTREE:
            # Braintree customer creation
            customer_data = {
                "customer": {
                    "email": email,
                }
            }

            if name:
                customer_data["customer"]["firstName"] = name.split()[0]
                if len(name.split()) > 1:
                    customer_data["customer"]["lastName"] = " ".join(name.split()[1:])

            if metadata:
                customer_data["customer"]["customFields"] = metadata

            response = await self._make_request(
                method="POST",
                endpoint=f"/merchants/{self.config.api_key or 'default_merchant'}/customers",
                data=customer_data,
                headers={
                    "Authorization": f"Basic {self._get_braintree_auth_header()}",
                    "Content-Type": "application/json",
                    "Accept": "application/json",
                    "Braintree-Version": "2019-01-01",
                },
            )

            customer = response.get("customer", {})
            created_at_str = customer.get("createdAt")
            if created_at_str:
                try:
                    created_at = datetime.fromisoformat(
                        created_at_str.replace("Z", "+00:00")
                    )
                except (ValueError, AttributeError):
                    created_at = datetime.now(timezone.utc)
            else:
                created_at = datetime.now(timezone.utc)

            return {
                "customer_id": customer.get("id", ""),
                "email": customer.get("email"),
                "name": f"{customer.get('firstName', '')} {customer.get('lastName', '')}".strip(),
                "processor": PaymentProcessor.BRAINTREE.value,
                "created_at": created_at,
                "processor_response": response,
            }

        else:
            # Mock implementation for unsupported processors
            logger.warning(f"Using mock customer creation for {self.processor.value}")
            return {
                "customer_id": f"mock_customer_{int(datetime.now(timezone.utc).timestamp())}",
                "email": email,
                "name": name,
                "processor": self.processor.value,
                "created_at": datetime.now(timezone.utc),
                "processor_response": {"mock": True},
            }
