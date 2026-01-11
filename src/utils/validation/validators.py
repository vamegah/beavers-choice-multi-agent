# src/utils/validation/validators.py
"""
Data validators for various input types
"""
import logging
import re
from abc import ABC, abstractmethod
from datetime import date, datetime
from typing import Any, Dict, List, Optional, Tuple

logger = logging.getLogger(__name__)


class Validator(ABC):
    """Abstract base class for validators"""

    @abstractmethod
    def validate(self, value: Any) -> Tuple[bool, str]:
        """Validate value, return (is_valid, error_message)"""
        pass

    def __call__(self, value: Any) -> Tuple[bool, str]:
        return self.validate(value)


class EmailValidator(Validator):
    """Email address validator"""

    def __init__(self):
        # RFC 5322 compliant regex (simplified)
        self.pattern = r"^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$"

    def validate(self, value: str) -> Tuple[bool, str]:
        if not value:
            return False, "Email cannot be empty"

        if not isinstance(value, str):
            return False, "Email must be a string"

        if not re.match(self.pattern, value):
            return False, f"Invalid email format: {value}"

        # Additional checks
        if len(value) > 254:
            return False, "Email too long (max 254 characters)"

        # Check for common disposable email domains
        disposable_domains = [
            "tempmail.com",
            "mailinator.com",
            "guerrillamail.com",
            "10minutemail.com",
            "trashmail.com",
            "throwawaymail.com",
        ]

        domain = value.split("@")[1].lower()
        if any(disposable in domain for disposable in disposable_domains):
            return False, "Disposable email addresses are not allowed"

        return True, ""


class PhoneValidator(Validator):
    """Phone number validator"""

    def __init__(self, country_code: str = "US"):
        self.country_code = country_code
        self.patterns = {
            "US": r"^\+1\d{10}$|^\(?\d{3}\)?[-.\s]?\d{3}[-.\s]?\d{4}$",
            "UK": r"^\+44\d{10}$|^0\d{10}$",
            "EU": r"^\+[1-9]\d{1,14}$",  # Simplified international format
        }

    def validate(self, value: str) -> Tuple[bool, str]:
        if not value:
            return False, "Phone number cannot be empty"

        if not isinstance(value, str):
            return False, "Phone number must be a string"

        # Clean the phone number
        cleaned = re.sub(r"[^\d+]", "", value)

        # Check pattern based on country
        pattern = self.patterns.get(self.country_code, self.patterns["EU"])

        if not re.match(pattern, cleaned):
            return (
                False,
                f"Invalid phone number format for {self.country_code}: {value}",
            )

        # Additional validation
        if len(cleaned) < 10:
            return False, "Phone number too short"

        if len(cleaned) > 15:
            return False, "Phone number too long"

        return True, ""


class CreditCardValidator(Validator):
    """Credit card validator with Luhn check"""

    def __init__(self):
        self.card_patterns = {
            "VISA": r"^4[0-9]{12}(?:[0-9]{3})?$",
            "MASTERCARD": r"^5[1-5][0-9]{14}$",
            "AMEX": r"^3[47][0-9]{13}$",
            "DISCOVER": r"^6(?:011|5[0-9]{2})[0-9]{12}$",
        }

    def validate(self, value: str) -> Tuple[bool, str]:
        if not value:
            return False, "Credit card number cannot be empty"

        # Remove spaces and dashes
        cleaned = re.sub(r"[\s-]", "", value)

        if not cleaned.isdigit():
            return False, "Credit card must contain only digits"

        # Check length
        if len(cleaned) < 13 or len(cleaned) > 19:
            return False, "Invalid credit card length"

        # Luhn algorithm check
        if not self._luhn_check(cleaned):
            return False, "Invalid credit card number (failed Luhn check)"

        # Identify card type
        card_type = self._identify_card_type(cleaned)
        if not card_type:
            return False, "Unsupported card type"

        return True, card_type

    def _luhn_check(self, card_number: str) -> bool:
        """Luhn algorithm implementation"""
        total = 0
        reverse_digits = card_number[::-1]

        for i, digit in enumerate(reverse_digits):
            n = int(digit)
            if i % 2 == 1:
                n *= 2
                if n > 9:
                    n -= 9
            total += n

        return total % 10 == 0

    def _identify_card_type(self, card_number: str) -> Optional[str]:
        """Identify credit card type"""
        for card_type, pattern in self.card_patterns.items():
            if re.match(pattern, card_number):
                return card_type
        return None


class AddressValidator(Validator):
    """Address validator for Beaver's Choice Paper Company shipping addresses"""

    def validate(self, address: Dict[str, Any]) -> Tuple[bool, str]:
        required_fields = ["street", "city", "state", "postal_code", "country"]

        # Check required fields
        for field in required_fields:
            if field not in address:
                return False, f"Missing required field: {field}"

            if not address[field] or not str(address[field]).strip():
                return False, f"Field cannot be empty: {field}"

        # Validate postal code based on country
        country = address["country"].upper()
        postal_code = str(address["postal_code"]).strip()

        if country == "US":
            if not re.match(r"^\d{5}(-\d{4})?$", postal_code):
                return False, "Invalid US ZIP code format"
        elif country == "CA":
            if not re.match(r"^[A-Z]\d[A-Z] \d[A-Z]\d$", postal_code, re.IGNORECASE):
                return False, "Invalid Canadian postal code format"
        elif country == "UK":
            if not re.match(
                r"^[A-Z]{1,2}\d[A-Z\d]? \d[A-Z]{2}$", postal_code, re.IGNORECASE
            ):
                return False, "Invalid UK postcode format"

        # Validate state/province
        state = address["state"].strip()
        if len(state) < 2:
            return False, "State/province must be at least 2 characters"

        return True, ""


class ProductCodeValidator(Validator):
    """Validator for Beaver's Choice product codes"""

    def __init__(self):
        # Product code format: PAPER-{type}-{grade}-{size}-{finish}
        # Example: PAPER-BOND-A4-80GSM-GLOSS
        self.pattern = r"^PAPER-[A-Z]+-\w+-\d+[A-Z]+-\w+$"

    def validate(self, product_code: str) -> Tuple[bool, str]:
        if not product_code:
            return False, "Product code cannot be empty"

        if not isinstance(product_code, str):
            return False, "Product code must be a string"

        # Check format
        if not re.match(self.pattern, product_code):
            return False, f"Invalid product code format: {product_code}"

        # Parse and validate components
        parts = product_code.split("-")
        if len(parts) != 5:
            return False, "Product code must have 5 parts separated by hyphens"

        # Validate each part
        paper_type = parts[1]
        if paper_type not in ["BOND", "RECYCLED", "GLOSS", "MATTE", "CARD"]:
            return False, f"Invalid paper type: {paper_type}"

        # Validate grade (size format like A4, LETTER, LEGAL)
        grade = parts[2]
        if not re.match(r"^[A-Z0-9]+$", grade):
            return False, f"Invalid grade format: {grade}"

        # Validate weight/size (e.g., 80GSM, 100LB)
        weight = parts[3]
        if not re.match(r"^\d+[A-Z]+$", weight):
            return False, f"Invalid weight format: {weight}"

        # Validate finish
        finish = parts[4]
        if finish not in ["GLOSS", "MATTE", "UNCOATED", "EMBOSSED"]:
            return False, f"Invalid finish: {finish}"

        return True, ""


class OrderValidator(Validator):
    """Order validation for Beaver's Choice Paper Company"""

    def validate(self, order: Dict[str, Any]) -> Tuple[bool, str]:
        required_fields = [
            "customer_id",
            "items",
            "shipping_address",
            "billing_address",
            "payment_method",
        ]

        # Check required fields
        for field in required_fields:
            if field not in order:
                return False, f"Missing required field: {field}"

        # Validate customer_id
        if not isinstance(order["customer_id"], (str, int)):
            return False, "customer_id must be string or integer"

        # Validate items
        items = order.get("items", [])
        if not isinstance(items, list):
            return False, "items must be a list"

        if len(items) == 0:
            return False, "Order must contain at least one item"

        for item in items:
            item_valid, item_error = self._validate_order_item(item)
            if not item_valid:
                return False, f"Invalid item: {item_error}"

        # Validate addresses
        address_validator = AddressValidator()

        shipping_valid, shipping_error = address_validator(order["shipping_address"])
        if not shipping_valid:
            return False, f"Invalid shipping address: {shipping_error}"

        billing_valid, billing_error = address_validator(order["billing_address"])
        if not billing_valid:
            return False, f"Invalid billing address: {billing_error}"

        # Validate payment method
        payment_method = order["payment_method"]
        valid_methods = ["credit_card", "invoice", "bank_transfer", "paypal"]
        if payment_method not in valid_methods:
            return False, f"Invalid payment method: {payment_method}"

        # Validate order total
        if "total_amount" in order:
            try:
                total = float(order["total_amount"])
                if total <= 0:
                    return False, "Total amount must be positive"

                # Calculate expected total from items
                calculated_total = sum(
                    float(item.get("unit_price", 0)) * int(item.get("quantity", 0))
                    for item in items
                )

                # Allow small rounding differences
                if abs(total - calculated_total) > 0.01:
                    return (
                        False,
                        f"Total amount mismatch: {total} vs {calculated_total}",
                    )

            except (ValueError, TypeError):
                return False, "Invalid total amount format"

        return True, ""

    def _validate_order_item(self, item: Dict[str, Any]) -> Tuple[bool, str]:
        """Validate individual order item"""
        required_item_fields = ["product_code", "quantity", "unit_price"]

        for field in required_item_fields:
            if field not in item:
                return False, f"Missing item field: {field}"

        # Validate product code
        code_validator = ProductCodeValidator()
        code_valid, code_error = code_validator(item["product_code"])
        if not code_valid:
            return False, code_error

        # Validate quantity
        try:
            quantity = int(item["quantity"])
            if quantity <= 0:
                return False, "Quantity must be positive"
            if quantity > 1000:  # Reasonable limit
                return False, "Quantity exceeds maximum allowed"
        except (ValueError, TypeError):
            return False, "Invalid quantity format"

        # Validate unit price
        try:
            price = float(item["unit_price"])
            if price <= 0:
                return False, "Unit price must be positive"
            if price > 10000:  # Reasonable limit for paper products
                return False, "Unit price exceeds maximum allowed"
        except (ValueError, TypeError):
            return False, "Invalid unit price format"

        return True, ""
