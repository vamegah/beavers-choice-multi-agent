# src/external/email_service.py
"""
Email service integration for sending transactional and marketing emails.
Supports multiple email providers with fallback strategy.
"""

import asyncio
import base64
import mimetypes
from datetime import datetime, timezone
from enum import Enum
from pathlib import Path
from typing import Any, Dict, List, Optional, Union

import aiofiles
import aiohttp
import jinja2
from pydantic import BaseModel, EmailStr, Field, validator

from ..config import logging
from .base_service import BaseExternalService, ExternalServiceError, ServiceConfig

logger = logging.get_logger("email_service")


class EmailProvider(str, Enum):
    """Supported email providers"""

    SENDGRID = "sendgrid"
    MAILGUN = "mailgun"
    SMTP = "smtp"
    RESEND = "resend"


class EmailPriority(str, Enum):
    """Email priority levels"""

    HIGH = "high"
    NORMAL = "normal"
    LOW = "low"


class EmailAttachment(BaseModel):
    """Email attachment model"""

    filename: str
    content: bytes
    content_type: Optional[str] = None

    @classmethod
    async def from_file(cls, filepath: Union[str, Path]) -> "EmailAttachment":
        """Create attachment from file"""
        path = Path(filepath)
        async with aiofiles.open(path, "rb") as f:
            content = await f.read()

        content_type = mimetypes.guess_type(str(path))[0] or "application/octet-stream"

        return cls(filename=path.name, content=content, content_type=content_type)


class EmailTemplate(BaseModel):
    """Email template model"""

    name: str
    subject: str
    html_body: str
    text_body: Optional[str] = None
    variables: Dict[str, Any] = Field(default_factory=dict)

    @validator("html_body")
    def validate_html_body(cls, v):
        """Validate HTML body contains required placeholders"""
        if "{{" in v and "}}" in v:
            # Basic template validation
            try:
                jinja2.Template(v)
            except jinja2.exceptions.TemplateSyntaxError as e:
                raise ValueError(f"Invalid template syntax: {e}")
        return v

    def render(self, context: Dict[str, Any] = None) -> "EmailTemplate":
        """Render template with context"""
        if not context:
            context = self.variables

        jinja_env = jinja2.Environment(autoescape=True)

        # Render subject
        subject_template = jinja_env.from_string(self.subject)
        rendered_subject = subject_template.render(**context)

        # Render HTML body
        html_template = jinja_env.from_string(self.html_body)
        rendered_html = html_template.render(**context)

        # Render text body if exists
        rendered_text = None
        if self.text_body:
            text_template = jinja_env.from_string(self.text_body)
            rendered_text = text_template.render(**context)

        return EmailTemplate(
            name=self.name,
            subject=rendered_subject,
            html_body=rendered_html,
            text_body=rendered_text,
            variables=context,
        )


class EmailRequest(BaseModel):
    """Email request model"""

    to: List[EmailStr]
    cc: List[EmailStr] = Field(default_factory=list)
    bcc: List[EmailStr] = Field(default_factory=list)
    subject: str
    html_body: str
    text_body: Optional[str] = None
    from_email: EmailStr = Field(default="sales@beaverschoice.com")
    from_name: str = Field(default="Beaver's Choice Paper Company")
    reply_to: Optional[EmailStr] = None
    attachments: List[EmailAttachment] = Field(default_factory=list)
    priority: EmailPriority = EmailPriority.NORMAL
    tracking_enabled: bool = True
    category: Optional[str] = None
    custom_args: Dict[str, str] = Field(default_factory=dict)
    scheduled_at: Optional[datetime] = None

    @validator("to", "cc", "bcc")
    def validate_recipients(cls, v):
        """Validate recipient lists"""
        if len(v) > 100:
            raise ValueError("Maximum 100 recipients allowed")
        return v


class EmailResponse(BaseModel):
    """Email response model"""

    message_id: str
    status: str
    provider: EmailProvider
    sent_at: datetime
    recipients: List[str]
    provider_response: Optional[Dict[str, Any]] = None


class EmailService(BaseExternalService[EmailRequest]):
    """
    Email service with support for multiple providers and fallback strategy.
    """

    def __init__(self, config: ServiceConfig, provider: EmailProvider = None):
        super().__init__(config, "email_service")
        self.provider = provider or EmailProvider.SENDGRID
        self.fallback_providers = []
        self.templates: Dict[str, EmailTemplate] = {}
        self._initialize_templates()

    def _initialize_templates(self):
        """Initialize default email templates"""
        default_templates = {
            "welcome": EmailTemplate(
                name="welcome",
                subject="Welcome to Beaver's Choice Paper Company!",
                html_body="""
                <html>
                <body>
                    <h1>Welcome {{customer_name}}!</h1>
                    <p>Thank you for choosing Beaver's Choice Paper Company.</p>
                    <p>Your account has been successfully created.</p>
                    <p>Your account ID: <strong>{{account_id}}</strong></p>
                    <br>
                    <p>Best regards,<br>
                    Beaver's Choice Sales Team</p>
                </body>
                </html>
                """,
                text_body="Welcome {{customer_name}}! Thank you for choosing Beaver's Choice.",
            ),
            "order_confirmation": EmailTemplate(
                name="order_confirmation",
                subject="Order Confirmation #{{order_id}}",
                html_body="""
                <html>
                <body>
                    <h1>Order Confirmation</h1>
                    <p>Dear {{customer_name}},</p>
                    <p>Thank you for your order!</p>
                    <h2>Order Details:</h2>
                    <table>
                        <tr><td><strong>Order ID:</strong></td><td>{{order_id}}</td></tr>
                        <tr><td><strong>Date:</strong></td><td>{{order_date}}</td></tr>
                        <tr><td><strong>Total:</strong></td><td>${{order_total}}</td></tr>
                    </table>
                    <h2>Items:</h2>
                    {{order_items}}
                    <br>
                    <p>We'll notify you when your order ships.</p>
                    <p>Best regards,<br>
                    Beaver's Choice Sales Team</p>
                </body>
                </html>
                """,
            ),
            "quote_proposal": EmailTemplate(
                name="quote_proposal",
                subject="Custom Quote Proposal for {{product_name}}",
                html_body="""
                <html>
                <body>
                    <h1>Custom Quote Proposal</h1>
                    <p>Dear {{client_name}},</p>
                    <p>As per our discussion, here's your custom quote for {{product_name}}:</p>
                    <h2>Quote Details:</h2>
                    <table>
                        <tr><td><strong>Quote ID:</strong></td><td>{{quote_id}}</td></tr>
                        <tr><td><strong>Valid Until:</strong></td><td>{{valid_until}}</td></tr>
                        <tr><td><strong>Total Amount:</strong></td><td>${{quote_amount}}</td></tr>
                        <tr><td><strong>Discount:</strong></td><td>{{discount}}%</td></tr>
                    </table>
                    <h2>Specifications:</h2>
                    <ul>
                        {{specifications}}
                    </ul>
                    <p>Please let us know if you have any questions.</p>
                    <p>Best regards,<br>
                    {{sales_agent_name}}<br>
                    Beaver's Choice Sales Team</p>
                </body>
                </html>
                """,
            ),
        }

        self.templates.update(default_templates)

    def add_template(self, template: EmailTemplate):
        """Add or update email template"""
        self.templates[template.name] = template
        logger.info(f"Added/updated template: {template.name}")

    def get_template(self, name: str) -> Optional[EmailTemplate]:
        """Get email template by name"""
        return self.templates.get(name)

    def set_fallback_providers(self, providers: List[EmailProvider]):
        """Set fallback email providers"""
        self.fallback_providers = providers
        logger.info(f"Set fallback providers: {[p.value for p in providers]}")

    async def send_email(self, email_request: EmailRequest) -> EmailResponse:
        """
        Send email using primary provider with fallback to alternatives.
        """
        providers_to_try = [self.provider] + self.fallback_providers

        for provider in providers_to_try:
            try:
                logger.info(f"Attempting to send email via {provider.value}")

                if provider == EmailProvider.SENDGRID:
                    return await self._send_via_sendgrid(email_request)
                elif provider == EmailProvider.MAILGUN:
                    return await self._send_via_mailgun(email_request)
                elif provider == EmailProvider.RESEND:
                    return await self._send_via_resend(email_request)
                elif provider == EmailProvider.SMTP:
                    return await self._send_via_smtp(email_request)

            except Exception as e:
                logger.warning(f"Failed to send via {provider.value}: {e}")
                if provider == providers_to_try[-1]:
                    raise ExternalServiceError(
                        "email_service", f"All email providers failed: {e}"
                    )
                continue

        raise ExternalServiceError("email_service", "No email providers available")

    async def _send_via_sendgrid(self, email: EmailRequest) -> EmailResponse:
        """Send email via SendGrid API"""
        sendgrid_data = {
            "personalizations": [
                {
                    "to": [{"email": addr} for addr in email.to],
                    "cc": [{"email": addr} for addr in email.cc] if email.cc else None,
                    "bcc": (
                        [{"email": addr} for addr in email.bcc] if email.bcc else None
                    ),
                    "custom_args": email.custom_args,
                }
            ],
            "from": {"email": email.from_email, "name": email.from_name},
            "reply_to": {"email": email.reply_to} if email.reply_to else None,
            "subject": email.subject,
            "content": [
                {
                    "type": "text/plain",
                    "value": email.text_body or self._html_to_text(email.html_body),
                },
                {"type": "text/html", "value": email.html_body},
            ],
            "attachments": (
                [
                    {
                        "content": base64.b64encode(attachment.content).decode("utf-8"),
                        "type": attachment.content_type or "application/octet-stream",
                        "filename": attachment.filename,
                        "disposition": "attachment",
                    }
                    for attachment in email.attachments
                ]
                if email.attachments
                else []
            ),
            "tracking_settings": {
                "click_tracking": {"enable": email.tracking_enabled},
                "open_tracking": {"enable": email.tracking_enabled},
            },
            "categories": [email.category] if email.category else None,
        }

        # Remove None values
        sendgrid_data = {k: v for k, v in sendgrid_data.items() if v is not None}
        for personalization in sendgrid_data.get("personalizations", []):
            personalization = {
                k: v for k, v in personalization.items() if v is not None
            }

        response = await self._make_request(
            method="POST", endpoint="/v3/mail/send", data=sendgrid_data
        )

        return EmailResponse(
            message_id=response["id"],
            status="sent",
            provider=EmailProvider.SENDGRID,
            sent_at=datetime.now(timezone.utc),
            recipients=email.to + email.cc + email.bcc,
            provider_response=response,
        )

    async def _send_via_mailgun(self, email: EmailRequest) -> EmailResponse:
        """Send email via Mailgun API"""
        # Mailgun expects form-data, not JSON
        data = aiohttp.FormData()

        data.add_field("from", f"{email.from_name} <{email.from_email}>")

        for addr in email.to:
            data.add_field("to", addr)
        for addr in email.cc:
            data.add_field("cc", addr)
        for addr in email.bcc:
            data.add_field("bcc", addr)

        data.add_field("subject", email.subject)
        data.add_field("html", email.html_body)
        if email.text_body:
            data.add_field("text", email.text_body)

        if email.reply_to:
            data.add_field("h:Reply-To", email.reply_to)

        # Add attachments
        for attachment in email.attachments:
            data.add_field(
                "attachment",
                attachment.content,
                filename=attachment.filename,
                content_type=attachment.content_type,
            )

        # Custom headers/variables
        for key, value in email.custom_args.items():
            data.add_field(f"v:{key}", str(value))

        # Mailgun uses different endpoint format
        domain = self.config.base_url.split("//")[1].split("/")[0]
        endpoint = f"/{domain}/messages"

        async with self.session.post(
            f"{self.config.base_url}{endpoint}",
            data=data,
            auth=aiohttp.BasicAuth("api", self.config.api_key),
        ) as response:
            if response.status == 200:
                response_data = await response.json()
                return EmailResponse(
                    message_id=response_data["id"],
                    status="sent",
                    provider=EmailProvider.MAILGUN,
                    sent_at=datetime.now(timezone.utc),
                    recipients=email.to + email.cc + email.bcc,
                    provider_response=response_data,
                )
            else:
                error_text = await response.text()
                raise ExternalServiceError(
                    "email_service", f"Mailgun error: {error_text}", response.status
                )

    async def _send_via_resend(self, email: EmailRequest) -> EmailResponse:
        """Send email via Resend API"""
        resend_data = {
            "from": f"{email.from_name} <{email.from_email}>",
            "to": email.to,
            "cc": email.cc if email.cc else None,
            "bcc": email.bcc if email.bcc else None,
            "reply_to": email.reply_to,
            "subject": email.subject,
            "html": email.html_body,
            "text": email.text_body,
            "attachments": [
                {
                    "content": base64.b64encode(attachment.content).decode("utf-8"),
                    "filename": attachment.filename,
                }
                for attachment in email.attachments
            ],
        }

        response = await self._make_request(
            method="POST",
            endpoint="/emails",
            data={k: v for k, v in resend_data.items() if v is not None},
        )

        return EmailResponse(
            message_id=response["id"],
            status=response.get("status", "sent"),
            provider=EmailProvider.RESEND,
            sent_at=datetime.now(timezone.utc),
            recipients=email.to + email.cc + email.bcc,
            provider_response=response,
        )

    async def _send_via_smtp(self, email: EmailRequest) -> EmailResponse:
        """Send email via SMTP (fallback method)"""
        import re
        from email import encoders
        from email.mime.base import MIMEBase
        from email.mime.multipart import MIMEMultipart
        from email.mime.text import MIMEText

        import aiosmtplib

        # Extract SMTP config from base_url
        # Format: smtp://username:password@host:port or smtps://...
        match = re.match(
            r"smtps?://([^:]+):([^@]+)@([^:]+):(\d+)", self.config.base_url
        )
        if not match:
            raise ValueError(
                f"Invalid SMTP URL format. Expected: smtp://user:pass@host:port"
            )

        username, password, host, port = match.groups()
        use_tls = self.config.base_url.startswith("smtps://")

        # Create message
        msg = MIMEMultipart("alternative")
        msg["From"] = f"{email.from_name} <{email.from_email}>"
        msg["To"] = ", ".join(email.to)

        if email.cc:
            msg["Cc"] = ", ".join(email.cc)

        if email.reply_to:
            msg["Reply-To"] = email.reply_to

        msg["Subject"] = email.subject
        msg["Date"] = datetime.now(timezone.utc).strftime("%a, %d %b %Y %H:%M:%S %z")
        msg["Message-ID"] = f"<{datetime.now(timezone.utc).timestamp()}@{host}>"

        # Add priority header
        if email.priority == EmailPriority.HIGH:
            msg["X-Priority"] = "1"
            msg["Importance"] = "high"
        elif email.priority == EmailPriority.LOW:
            msg["X-Priority"] = "5"
            msg["Importance"] = "low"

        # Add custom headers
        for key, value in email.custom_args.items():
            msg[f"X-Custom-{key}"] = str(value)

        if email.category:
            msg["X-Category"] = email.category

        # Add body parts
        if email.text_body:
            msg.attach(MIMEText(email.text_body, "plain", "utf-8"))
        else:
            # Generate plain text from HTML if not provided
            plain_text = self._html_to_text(email.html_body)
            msg.attach(MIMEText(plain_text, "plain", "utf-8"))

        msg.attach(MIMEText(email.html_body, "html", "utf-8"))

        # Add attachments
        for attachment in email.attachments:
            part = MIMEBase("application", "octet-stream")
            part.set_payload(attachment.content)
            encoders.encode_base64(part)

            content_type = attachment.content_type or "application/octet-stream"
            maintype, subtype = (
                content_type.split("/", 1)
                if "/" in content_type
                else ("application", "octet-stream")
            )

            part.add_header(
                "Content-Disposition",
                f'attachment; filename="{attachment.filename}"',
            )
            part.add_header("Content-Type", content_type)
            msg.attach(part)

        # Prepare recipient list
        all_recipients = list(email.to) + list(email.cc) + list(email.bcc)

        try:
            # Create SMTP client
            smtp_client = aiosmtplib.SMTP(
                hostname=host,
                port=int(port),
                timeout=self.config.timeout,
                use_tls=use_tls,
            )

            # Connect and send
            await smtp_client.connect()

            if not use_tls:
                # Start TLS if not already using SSL
                await smtp_client.starttls()

            await smtp_client.login(username, password)

            send_errors = await smtp_client.send_message(
                msg,
                sender=email.from_email,
                recipients=all_recipients,
            )

            await smtp_client.quit()

            # Check for send errors
            if send_errors:
                failed_recipients = ", ".join(send_errors.keys())
                logger.warning(
                    f"Failed to send to some recipients: {failed_recipients}"
                )

            message_id = msg["Message-ID"].strip("<>")

            return EmailResponse(
                message_id=message_id,
                status="sent" if not send_errors else "partial",
                provider=EmailProvider.SMTP,
                sent_at=datetime.now(timezone.utc),
                recipients=all_recipients,
                provider_response={
                    "send_errors": send_errors if send_errors else None,
                    "host": host,
                    "port": port,
                },
            )

        except aiosmtplib.SMTPException as e:
            raise ExternalServiceError(
                "email_service", f"SMTP error: {str(e)}", status_code=500
            )
        except Exception as e:
            raise ExternalServiceError(
                "email_service",
                f"Failed to send email via SMTP: {str(e)}",
                status_code=500,
            )

    def _html_to_text(self, html: str) -> str:
        """Convert HTML to plain text (simplified)"""
        import re

        # Remove HTML tags
        text = re.sub(r"<[^>]+>", " ", html)

        # Replace common HTML entities
        text = text.replace("&nbsp;", " ")
        text = text.replace("&amp;", "&")
        text = text.replace("&lt;", "<")
        text = text.replace("&gt;", ">")

        # Collapse multiple spaces
        text = re.sub(r"\s+", " ", text).strip()

        return text

    async def send_template(
        self, template_name: str, to: List[str], context: Dict[str, Any], **kwargs
    ) -> EmailResponse:
        """Send email using a template"""
        template = self.get_template(template_name)
        if not template:
            raise ValueError(f"Template not found: {template_name}")

        rendered = template.render(context)

        email_request = EmailRequest(
            to=to,
            subject=rendered.subject,
            html_body=rendered.html_body,
            text_body=rendered.text_body,
            **kwargs,
        )

        return await self.send_email(email_request)

    async def get_delivery_status(self, message_id: str) -> Dict[str, Any]:
        """Get email delivery status"""
        if self.provider == EmailProvider.SENDGRID:
            endpoint = f"/v3/messages/{message_id}"
            return await self._make_request("GET", endpoint)
        elif self.provider == EmailProvider.SMTP:
            # Mock implementation for SMTP (no tracking available)
            logger.warning("SMTP provider has limited delivery tracking")
            return {
                "message_id": message_id,
                "status": "delivered",  # Assume delivered for SMTP
                "delivered_at": datetime.now(timezone.utc).isoformat(),
                "provider": "smtp",
                "tracking_available": False,
            }
        else:
            # Mock implementation for other providers
            logger.warning(f"Using mock delivery status for {self.provider.value}")
            return {
                "message_id": message_id,
                "status": "delivered",
                "delivered_at": datetime.now(timezone.utc).isoformat(),
                "provider": self.provider.value,
                "tracking_available": False,
            }
