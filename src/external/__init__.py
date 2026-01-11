# src/external/__init__.py
"""
External services integration module.
Provides interfaces for email, SMS, payment gateway, and other external services.
"""

from .base_service import BaseExternalService, ServiceConfig
from .email_service import EmailAttachment, EmailService, EmailTemplate
from .payment_gateway import PaymentGateway, PaymentProcessor
from .sms_service import SMSProvider, SMSService

__version__ = "1.0.0"
__all__ = [
    "EmailService",
    "EmailTemplate",
    "EmailAttachment",
    "SMSService",
    "SMSProvider",
    "PaymentGateway",
    "PaymentProcessor",
    "BaseExternalService",
    "ServiceConfig",
]
