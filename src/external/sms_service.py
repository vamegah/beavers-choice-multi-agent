# src/external/sms_service.py
"""
SMS service integration for sending text messages to customers.
Supports multiple SMS providers with fallback strategy.
"""

import logging
from datetime import datetime, timezone
from enum import Enum
from typing import Any, Dict, List, Optional

import aiohttp
import phonenumbers
from pydantic import BaseModel, Field, field_validator

from .base_service import BaseExternalService, ExternalServiceError, ServiceConfig

logger = logging.getLogger(__name__)


class SMSProvider(str, Enum):
    """Supported SMS providers"""

    TWILIO = "twilio"
    VONAGE = "vonage"
    AWS_SNS = "aws_sns"
    PLIVO = "plivo"


class SMSStatus(str, Enum):
    """SMS delivery status"""

    SENT = "sent"
    DELIVERED = "delivered"
    FAILED = "failed"
    UNDELIVERED = "undelivered"
    QUEUED = "queued"


class SMSRequest(BaseModel):
    """SMS request model"""

    to_numbers: List[str]
    message: str
    from_number: Optional[str] = None  # Provider-specific or default
    media_urls: List[str] = Field(default_factory=list)  # For MMS
    status_callback: Optional[str] = None
    max_price: Optional[float] = None  # Max price per message
    validity_period: Optional[int] = None  # In minutes
    schedule_at: Optional[datetime] = None

    @field_validator("to_numbers", mode="before")
    def validate_phone_number(cls, v):
        """Validate phone number format"""
        validated_numbers = []
        for number in v:
            try:
                parsed = phonenumbers.parse(number, None)
                if not phonenumbers.is_valid_number(parsed):
                    raise ValueError("Invalid phone number")
                validated_numbers.append(
                    phonenumbers.format_number(
                        parsed, phonenumbers.PhoneNumberFormat.E164
                    )
                )
            except phonenumbers.NumberParseException:
                raise ValueError(f"Invalid phone number format: {number}")
        return validated_numbers

    @field_validator("message")
    def validate_message_length(cls, v):
        """Validate message length"""
        if len(v) > 1600:  # SMS max length
            raise ValueError("Message too long (max 1600 characters)")
        return v


class SMSResponse(BaseModel):
    """SMS response model"""

    message_id: str
    status: SMSStatus
    provider: SMSProvider
    sent_at: datetime
    to_number: str
    price: Optional[float] = None
    price_unit: Optional[str] = None
    segments: int = 1
    provider_response: Optional[Dict[str, Any]] = None


class SMSService(BaseExternalService[SMSRequest]):
    """
    SMS service with support for multiple providers.
    """

    def __init__(self, config: ServiceConfig, provider: SMSProvider = None):
        super().__init__(config, "sms_service")
        self.provider = provider or SMSProvider.TWILIO
        self.fallback_providers = []
        self.message_templates: Dict[str, str] = {}
        self._initialize_templates()

    def _initialize_templates(self):
        """Initialize default SMS templates"""
        self.message_templates = {
            "order_confirmation": "Your order #{order_id} has been confirmed. Total: ${total}. We'll notify you when it ships.",
            "shipment_notification": "Good news! Your order #{order_id} has shipped. Tracking: {tracking_url}",
            "delivery_reminder": "Your Beaver's Choice delivery is scheduled for tomorrow between {time_window}.",
            "payment_reminder": "Reminder: Invoice #{invoice_id} for ${amount} is due on {due_date}.",
            "appointment_reminder": "Reminder: Your appointment with {agent_name} is tomorrow at {time}.",
            "security_alert": "Security alert: New login to your Beaver's Choice account from {location}.",
            "quote_ready": "Your custom quote #{quote_id} is ready. View it at: {quote_url}",
        }

    def add_template(self, name: str, template: str):
        """Add SMS template"""
        self.message_templates[name] = template
        logger.info(f"Added SMS template: {name}")

    def get_template(self, name: str) -> Optional[str]:
        """Get SMS template by name"""
        return self.message_templates.get(name)

    async def send_email(self, sms_request: SMSRequest) -> List[SMSResponse]:
        """
        Send SMS to multiple recipients.
        Returns list of responses for each recipient.
        """
        responses = []

        for to_number in sms_request.to_numbers:
            response = await self._send_single(
                to_number=to_number,
                message=sms_request.message,
                from_number=sms_request.from_number,
                media_urls=sms_request.media_urls,
                status_callback=sms_request.status_callback,
            )
            responses.append(response)

        return responses

    async def _send_single(
        self,
        to_number: str,
        message: str,
        from_number: Optional[str] = None,
        media_urls: List[str] = None,
        status_callback: Optional[str] = None,
    ) -> SMSResponse:
        """Send SMS to a single recipient"""
        providers_to_try = [self.provider] + self.fallback_providers

        for provider in providers_to_try:
            try:
                logger.info(f"Attempting to send SMS via {provider.value}")

                if provider == SMSProvider.TWILIO:
                    return await self._send_via_twilio(
                        to_number, message, from_number, media_urls, status_callback
                    )
                elif provider == SMSProvider.VONAGE:
                    return await self._send_via_vonage(to_number, message, from_number)
                elif provider == SMSProvider.AWS_SNS:
                    return await self._send_via_aws_sns(to_number, message)
                elif provider == SMSProvider.PLIVO:
                    return await self._send_via_plivo(to_number, message, from_number)

            except Exception as e:
                logger.warning(f"Failed to send via {provider.value}: {e}")
                if provider == providers_to_try[-1]:
                    raise ExternalServiceError(
                        "sms_service", f"All SMS providers failed: {e}"
                    )
                continue

        raise ExternalServiceError("sms_service", "No SMS providers available")

    async def _send_via_twilio(
        self,
        to_number: str,
        message: str,
        from_number: Optional[str] = None,
        media_urls: List[str] = None,
        status_callback: Optional[str] = None,
    ) -> SMSResponse:
        """Send SMS via Twilio API"""
        if not from_number:
            # Try to get from number from config or use default
            from_number = self.config.api_secret or "+15005550006"  # Twilio test number

        data = {
            "To": to_number,
            "From": from_number,
            "Body": message,
            "StatusCallback": status_callback,
            "MediaUrl": media_urls if media_urls else None,
        }

        # Remove None values
        data = {k: v for k, v in data.items() if v is not None}

        # Twilio uses basic auth with Account SID and Auth Token
        auth = aiohttp.BasicAuth(
            self.config.api_key, self.config.api_secret  # Account SID  # Auth Token
        )

        async with self.session.post(
            f"{self.config.base_url}/Accounts/{self.config.api_key}/Messages.json",
            data=data,
            auth=auth,
        ) as response:
            if response.status in [200, 201]:
                response_data = await response.json()

                return SMSResponse(
                    message_id=response_data["sid"],
                    status=SMSStatus(response_data.get("status", "queued")),
                    provider=SMSProvider.TWILIO,
                    sent_at=datetime.now(timezone.utc),
                    to_number=to_number,
                    price=float(response_data.get("price", 0)),
                    price_unit=response_data.get("price_unit", "USD"),
                    segments=int(response_data.get("num_segments", 1)),
                    provider_response=response_data,
                )
            else:
                error_text = await response.text()
                raise ExternalServiceError(
                    "sms_service", f"Twilio error: {error_text}", response.status
                )

    async def _send_via_vonage(
        self, to_number: str, message: str, from_number: Optional[str] = None
    ) -> SMSResponse:
        """Send SMS via Vonage (Nexmo) API"""
        data = {
            "api_key": self.config.api_key,
            "api_secret": self.config.api_secret,
            "to": to_number,
            "from": from_number or "BeaversChoice",
            "text": message,
            "type": "unicode",  # Supports all characters
        }

        async with self.session.post(
            f"{self.config.base_url}/sms/json", data=data
        ) as response:
            if response.status == 200:
                response_data = await response.json()

                if response_data["messages"][0]["status"] == "0":
                    message_data = response_data["messages"][0]

                    return SMSResponse(
                        message_id=message_data["message-id"],
                        status=SMSStatus.SENT,
                        provider=SMSProvider.VONAGE,
                        sent_at=datetime.now(timezone.utc),
                        to_number=to_number,
                        price=float(message_data.get("message-price", 0)),
                        price_unit=message_data.get("price-unit", "EUR"),
                        provider_response=response_data,
                    )
                else:
                    error_text = response_data["messages"][0]["error-text"]
                    raise ExternalServiceError(
                        "sms_service", f"Vonage error: {error_text}"
                    )
            else:
                error_text = await response.text()
                raise ExternalServiceError(
                    "sms_service", f"Vonage API error: {error_text}", response.status
                )

    async def _send_via_aws_sns(self, to_number: str, message: str) -> SMSResponse:
        """Send SMS via AWS SNS"""
        import hashlib
        import hmac
        from urllib.parse import quote

        # AWS SNS requires AWS Signature Version 4
        # For production, use boto3 library instead

        timestamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        date_stamp = datetime.now(timezone.utc).strftime("%Y%m%d")

        # Build the canonical request
        service = "sns"
        region = self.config.api_secret or "us-east-1"  # Store region in api_secret

        params = {
            "Action": "Publish",
            "PhoneNumber": to_number,
            "Message": message,
            "MessageAttributes.entry.1.Name": "AWS.SNS.SMS.SenderID",
            "MessageAttributes.entry.1.Value.DataType": "String",
            "MessageAttributes.entry.1.Value.StringValue": "BeaversChoice",
            "MessageAttributes.entry.2.Name": "AWS.SNS.SMS.SMSType",
            "MessageAttributes.entry.2.Value.DataType": "String",
            "MessageAttributes.entry.2.Value.StringValue": "Transactional",
        }

        # Sort parameters
        canonical_querystring = "&".join(
            f"{quote(k, safe='')}={quote(str(v), safe='')}"
            for k, v in sorted(params.items())
        )

        canonical_headers = f'host:{self.config.base_url.replace("https://", "")}\nx-amz-date:{timestamp}\n'
        signed_headers = "host;x-amz-date"
        payload_hash = hashlib.sha256(b"").hexdigest()

        canonical_request = f"POST\n/\n{canonical_querystring}\n{canonical_headers}\n{signed_headers}\n{payload_hash}"

        # Create string to sign
        algorithm = "AWS4-HMAC-SHA256"
        credential_scope = f"{date_stamp}/{region}/{service}/aws4_request"
        string_to_sign = f"{algorithm}\n{timestamp}\n{credential_scope}\n{hashlib.sha256(canonical_request.encode()).hexdigest()}"

        # Calculate signature
        def sign(key, msg):
            return hmac.new(key, msg.encode("utf-8"), hashlib.sha256).digest()

        k_secret = ("AWS4" + self.config.api_key).encode("utf-8")  # Secret access key
        k_date = sign(k_secret, date_stamp)
        k_region = sign(k_date, region)
        k_service = sign(k_region, service)
        k_signing = sign(k_service, "aws4_request")
        signature = hmac.new(
            k_signing, string_to_sign.encode("utf-8"), hashlib.sha256
        ).hexdigest()

        # Build authorization header
        authorization_header = f"{algorithm} Credential={self.config.api_key}/{credential_scope}, SignedHeaders={signed_headers}, Signature={signature}"

        headers = {
            "Authorization": authorization_header,
            "X-Amz-Date": timestamp,
            "Content-Type": "application/x-www-form-urlencoded",
        }

        async with self.session.post(
            self.config.base_url,
            data=canonical_querystring,
            headers=headers,
        ) as response:
            if response.status == 200:
                response_text = await response.text()

                import xml.etree.ElementTree as ET

                root = ET.fromstring(response_text)

                ns = {"sns": "http://sns.amazonaws.com/doc/2010-03-31/"}
                message_id_elem = root.find(".//sns:MessageId", ns)

                return SMSResponse(
                    message_id=message_id_elem.text
                    if message_id_elem is not None
                    else "unknown",
                    status=SMSStatus.SENT,
                    provider=SMSProvider.AWS_SNS,
                    sent_at=datetime.now(timezone.utc),
                    to_number=to_number,
                    provider_response={"raw": response_text},
                )
            else:
                error_text = await response.text()
                raise ExternalServiceError(
                    "sms_service", f"AWS SNS error: {error_text}", response.status
                )

        # AWS Signature Version 4 would be required here
        # Simplified for example

        async with self.session.post(
            self.config.base_url,
            data=data,
            headers={
                "Authorization": f"AWS4-HMAC-SHA256 Credential={self.config.api_key}/..."
            },
        ) as response:
            if response.status == 200:
                # Parse AWS XML response
                response_text = await response.text()
                # Extract message ID from XML
                import xml.etree.ElementTree as ET

                root = ET.fromstring(response_text)
                message_id = root.find(
                    ".//{http://sns.amazonaws.com/doc/2010-03-31/}MessageId"
                )

                return SMSResponse(
                    message_id=message_id.text if message_id else "unknown",
                    status=SMSStatus.SENT,
                    provider=SMSProvider.AWS_SNS,
                    sent_at=datetime.now(timezone.utc),
                    to_number=to_number,
                    provider_response={"raw": response_text},
                )
            else:
                error_text = await response.text()
                raise ExternalServiceError(
                    "sms_service", f"AWS SNS error: {error_text}", response.status
                )

    async def _send_via_plivo(
        self, to_number: str, message: str, from_number: Optional[str] = None
    ) -> SMSResponse:
        """Send SMS via Plivo API"""
        data = {
            "src": from_number or self.config.api_secret,  # Plivo phone number
            "dst": to_number,
            "text": message,
            "type": "sms",
            "url": "https://api.plivo.com/status_callback",  # Optional callback
            "method": "POST",
        }

        auth = aiohttp.BasicAuth(
            self.config.api_key, self.config.api_secret  # Auth ID  # Auth Token
        )

        async with self.session.post(
            f"{self.config.base_url}/Account/{self.config.api_key}/Message/",
            json=data,
            auth=auth,
        ) as response:
            if response.status == 202:
                response_data = await response.json()

                return SMSResponse(
                    message_id=response_data["message_uuid"][0],
                    status=SMSStatus.QUEUED,
                    provider=SMSProvider.PLIVO,
                    sent_at=datetime.now(timezone.utc),
                    to_number=to_number,
                    provider_response=response_data,
                )
            else:
                error_text = await response.text()
                raise ExternalServiceError(
                    "sms_service", f"Plivo error: {error_text}", response.status
                )

    async def send_template(
        self,
        template_name: str,
        to_numbers: List[str],
        context: Dict[str, Any],
        **kwargs,
    ) -> List[SMSResponse]:
        """Send SMS using a template"""
        template = self.get_template(template_name)
        if not template:
            raise ValueError(f"Template not found: {template_name}")

        # Format message with context
        message = template.format(**context)

        sms_request = SMSRequest(to_numbers=to_numbers, message=message, **kwargs)

        return await self.send_email(sms_request)

    async def get_message_status(self, message_id: str) -> Dict[str, Any]:
        """Get SMS message status"""
        if self.provider == SMSProvider.TWILIO:
            endpoint = f"/Accounts/{self.config.api_key}/Messages/{message_id}.json"

            auth = aiohttp.BasicAuth(self.config.api_key, self.config.api_secret)

            async with self.session.get(
                f"{self.config.base_url}{endpoint}", auth=auth
            ) as response:
                if response.status == 200:
                    return await response.json()
                else:
                    error_text = await response.text()
                    raise ExternalServiceError(
                        "sms_service",
                        f"Failed to get status: {error_text}",
                        response.status,
                    )
        elif self.provider == SMSProvider.VONAGE:
            # Mock implementation for Vonage
            logger.warning("Using mock status for Vonage SMS provider")
            return {
                "message_id": message_id,
                "status": "delivered",
                "delivered_at": datetime.now(timezone.utc).isoformat(),
                "provider": "vonage",
            }
        else:
            # Mock implementation for other providers
            logger.warning(f"Using mock SMS status for {self.provider.value}")
            return {
                "message_id": message_id,
                "status": "delivered",
                "delivered_at": datetime.now(timezone.utc).isoformat(),
                "provider": self.provider.value,
            }
