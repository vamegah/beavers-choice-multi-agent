# config/external_services_config.py
"""
Configuration for external services.
"""

from typing import Any, Dict

from src.external.base_service import ServiceConfig
from src.external.email_service import EmailProvider
from src.external.payment_gateway import PaymentProcessor
from src.external.sms_service import SMSProvider

# Email Service Configuration
EMAIL_CONFIG = ServiceConfig(
    base_url="https://api.sendgrid.com",
    api_key="your_sendgrid_api_key_here",
    timeout=30,
    max_retries=3,
)

# SMS Service Configuration
SMS_CONFIG = ServiceConfig(
    base_url="https://api.twilio.com/2010-04-01",
    api_key="your_twilio_account_sid",
    api_secret="your_twilio_auth_token",
    timeout=15,
    max_retries=2,
)

# Payment Gateway Configuration
PAYMENT_CONFIG = ServiceConfig(
    base_url="https://api.stripe.com",
    api_key="your_stripe_secret_key",
    timeout=30,
    max_retries=3,
)

# Service providers with fallbacks
SERVICE_PROVIDERS = {
    "email": {
        "primary": EmailProvider.SENDGRID,
        "fallbacks": [EmailProvider.MAILGUN, EmailProvider.RESEND],
    },
    "sms": {
        "primary": SMSProvider.TWILIO,
        "fallbacks": [SMSProvider.VONAGE, SMSProvider.PLIVO],
    },
    "payment": {
        "primary": PaymentProcessor.STRIPE,
        "fallbacks": [PaymentProcessor.PAYPAL, PaymentProcessor.SQUARE],
    },
}

# Template configurations
EMAIL_TEMPLATES = {
    "welcome": {
        "subject": "Welcome to Beaver's Choice Paper Company!",
        "html_file": "templates/email/welcome.html",
        "text_file": "templates/email/welcome.txt",
    },
    "order_confirmation": {
        "subject": "Order Confirmation #{order_id}",
        "html_file": "templates/email/order_confirmation.html",
        "text_file": "templates/email/order_confirmation.txt",
    },
}

SMS_TEMPLATES = {
    "order_confirmation": "Your order #{order_id} has been confirmed. Total: ${total}",
    "shipment_notification": "Your order #{order_id} has shipped! Track: {tracking_url}",
}

# Rate limiting configuration
RATE_LIMITS = {
    "email": {"max_per_minute": 100, "max_per_hour": 1000},
    "sms": {"max_per_minute": 10, "max_per_day": 100},
    "payment": {"max_per_minute": 50, "max_per_hour": 500},
}
