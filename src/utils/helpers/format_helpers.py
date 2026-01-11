# src/utils/helpers/format_helpers.py
"""
Formatting utilities for Beaver's Choice Paper Company
"""
import locale
import logging
import re
from decimal import ROUND_HALF_UP, Decimal
from typing import Any, Dict, List, Optional, Tuple, Union

logger = logging.getLogger(__name__)


class FormatHelper:
    """Base formatting helper with common utilities"""

    @staticmethod
    def truncate_string(text: str, max_length: int, suffix: str = "...") -> str:
        """Truncate string to maximum length"""
        if len(text) <= max_length:
            return text

        if max_length <= len(suffix):
            return suffix[:max_length]

        return text[: max_length - len(suffix)] + suffix

    @staticmethod
    def slugify(text: str, separator: str = "-") -> str:
        """Convert string to URL-friendly slug"""
        # Convert to lowercase
        text = text.lower()

        # Remove special characters
        text = re.sub(r"[^a-z0-9]+", separator, text)

        # Remove leading/trailing separators
        text = text.strip(separator)

        return text

    @staticmethod
    def format_list(items: List[Any], conjunction: str = "and") -> str:
        """Format list as natural language"""
        if not items:
            return ""

        if len(items) == 1:
            return str(items[0])

        if len(items) == 2:
            return f"{items[0]} {conjunction} {items[1]}"

        # Oxford comma style
        return (
            f"{', '.join(str(item) for item in items[:-1])}, {conjunction} {items[-1]}"
        )

    @staticmethod
    def pluralize(count: int, singular: str, plural: Optional[str] = None) -> str:
        """Pluralize word based on count"""
        if count == 1:
            return singular

        if plural is None:
            # Simple English pluralization
            if singular.endswith("y"):
                plural = singular[:-1] + "ies"
            elif singular.endswith(("s", "x", "z", "ch", "sh")):
                plural = singular + "es"
            else:
                plural = singular + "s"

        return plural

    @staticmethod
    def format_bytes(size_bytes: int) -> str:
        """Format bytes to human-readable string"""
        for unit in ["B", "KB", "MB", "GB", "TB"]:
            if size_bytes < 1024.0:
                return f"{size_bytes:.1f} {unit}"
            size_bytes /= 1024.0
        return f"{size_bytes:.1f} PB"


class CurrencyFormatter:
    """Currency formatting utilities"""

    def __init__(self, currency_code: str = "USD", locale_str: str = "en_US"):
        self.currency_code = currency_code
        self.locale_str = locale_str

        try:
            locale.setlocale(locale.LC_ALL, locale_str)
        except locale.Error:
            logger.warning(f"Locale {locale_str} not available, using default")
            locale.setlocale(locale.LC_ALL, "")

    def format_amount(
        self, amount: Union[float, Decimal, str], include_symbol: bool = True
    ) -> str:
        """Format currency amount"""
        # Convert to Decimal for precise arithmetic
        if isinstance(amount, str):
            amount = Decimal(amount)
        elif isinstance(amount, float):
            amount = Decimal(str(amount))
        elif not isinstance(amount, Decimal):
            amount = Decimal(str(amount))

        # Round to 2 decimal places
        amount = amount.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)

        if include_symbol:
            if self.currency_code == "USD":
                if amount >= 0:
                    return f"${amount:,.2f}"
                else:
                    return f"-${abs(amount):,.2f}"
            elif self.currency_code == "EUR":
                return f"€{amount:,.2f}"
            elif self.currency_code == "GBP":
                return f"£{amount:,.2f}"
            else:
                return f"{amount:,.2f} {self.currency_code}"
        else:
            return f"{amount:,.2f}"

    def parse_amount(self, amount_str: str) -> Decimal:
        """Parse currency string to Decimal"""
        # Remove currency symbols and thousands separators
        cleaned = re.sub(r"[^\d.-]", "", amount_str)

        try:
            return Decimal(cleaned)
        except Exception as e:
            logger.error(f"Failed to parse currency amount '{amount_str}': {e}")
            raise ValueError(f"Invalid currency format: {amount_str}")

    def format_range(self, min_amount: Decimal, max_amount: Decimal) -> str:
        """Format a currency range"""
        if min_amount == max_amount:
            return self.format_amount(min_amount)

        return f"{self.format_amount(min_amount)} - {self.format_amount(max_amount)}"

    def format_percentage(self, percentage: float, decimal_places: int = 2) -> str:
        """Format percentage"""
        if decimal_places == 0:
            return f"{int(round(percentage))}%"

        format_str = f"{{:.{decimal_places}f}}%"
        return format_str.format(percentage)


class PhoneFormatter:
    """Phone number formatting utilities"""

    @staticmethod
    def format_us_phone(phone_number: str) -> str:
        """Format US phone number to (XXX) XXX-XXXX"""
        # Remove all non-digits
        digits = re.sub(r"\D", "", phone_number)

        if len(digits) == 10:
            return f"({digits[:3]}) {digits[3:6]}-{digits[6:]}"
        elif len(digits) == 11 and digits[0] == "1":
            return f"+1 ({digits[1:4]}) {digits[4:7]}-{digits[7:]}"
        else:
            # Return original if can't format
            return phone_number

    @staticmethod
    def format_international(phone_number: str, country_code: str = "US") -> str:
        """Format international phone number"""
        # Remove all non-digits and plus sign
        digits = re.sub(r"[^\d+]", "", phone_number)

        if country_code == "US":
            return PhoneFormatter.format_us_phone(digits)
        elif country_code == "UK":
            if digits.startswith("0"):
                digits = "+44" + digits[1:]
            if digits.startswith("+44"):
                return f"+44 {digits[3:6]} {digits[6:]}"
        elif country_code == "CA":
            if len(digits) == 10:
                return f"({digits[:3]}) {digits[3:6]}-{digits[6:]}"

        # Generic international format
        return digits

    @staticmethod
    def extract_country_code(phone_number: str) -> Optional[str]:
        """Extract country code from phone number"""
        # Match country code patterns
        patterns = {
            r"^\+1": "US",
            r"^\+44": "UK",
            r"^\+61": "AU",
            r"^\+49": "DE",
            r"^\+33": "FR",
            r"^\+81": "JP",
        }

        for pattern, country in patterns.items():
            if re.match(pattern, phone_number):
                return country

        return None


class AddressFormatter:
    """Address formatting utilities"""

    @staticmethod
    def format_us_address(address: Dict[str, Any]) -> str:
        """Format US address"""
        lines = []

        # Name/Company
        if address.get("name"):
            lines.append(address["name"])
        if address.get("company"):
            lines.append(address["company"])

        # Street address
        street = address.get("street", "")
        if address.get("street2"):
            street += f"\n{address['street2']}"
        lines.append(street)

        # City, State, ZIP
        city_state_zip = []
        if address.get("city"):
            city_state_zip.append(address["city"])
        if address.get("state"):
            city_state_zip.append(address["state"])
        if address.get("postal_code"):
            city_state_zip.append(address["postal_code"])

        if city_state_zip:
            lines.append(", ".join(city_state_zip))

        # Country (if not US)
        country = address.get("country", "US").upper()
        if country != "US":
            lines.append(country)

        return "\n".join(lines)

    @staticmethod
    def format_international_address(address: Dict[str, Any]) -> str:
        """Format international address"""
        lines = []

        # Name/Company
        if address.get("name"):
            lines.append(address["name"])
        if address.get("company"):
            lines.append(address["company"])

        # Street address
        street = address.get("street", "")
        if address.get("street2"):
            street += f"\n{address['street2']}"
        lines.append(street)

        # Locality (city/town)
        locality_parts = []
        if address.get("city"):
            locality_parts.append(address["city"])
        if address.get("state_province"):
            locality_parts.append(address["state_province"])
        if address.get("postal_code"):
            locality_parts.append(address["postal_code"])

        if locality_parts:
            lines.append(", ".join(locality_parts))

        # Country
        if address.get("country"):
            lines.append(address["country"].upper())

        return "\n".join(lines)

    @staticmethod
    def normalize_address(address: Dict[str, Any]) -> Dict[str, str]:
        """Normalize address fields"""
        normalized = {}

        # Standardize field names
        field_mapping = {
            "street_address": "street",
            "address_line1": "street",
            "addr1": "street",
            "address_line2": "street2",
            "addr2": "street2",
            "city_town": "city",
            "state_province_region": "state",
            "zip_postal_code": "postal_code",
            "zip_code": "postal_code",
            "postcode": "postal_code",
            "country_code": "country",
        }

        for key, value in address.items():
            if value is None:
                continue

            norm_key = field_mapping.get(key.lower(), key.lower())
            if isinstance(value, str):
                normalized[norm_key] = value.strip()
            else:
                normalized[norm_key] = str(value).strip()

        # Ensure required fields
        required = ["street", "city", "country"]
        for field in required:
            if field not in normalized:
                normalized[field] = ""

        return normalized

    @staticmethod
    def validate_address_format(address: Dict[str, Any]) -> Tuple[bool, List[str]]:
        """Validate address format and return errors"""
        errors = []

        # Check required fields
        required_fields = ["street", "city", "country"]
        for field in required_fields:
            if not address.get(field):
                errors.append(f"Missing required field: {field}")

        # Validate postal code based on country
        country = address.get("country", "").upper()
        postal_code = address.get("postal_code", "")

        if postal_code:
            if country == "US":
                if not re.match(r"^\d{5}(-\d{4})?$", postal_code):
                    errors.append("Invalid US ZIP code format")
            elif country == "CA":
                if not re.match(
                    r"^[A-Z]\d[A-Z] \d[A-Z]\d$", postal_code, re.IGNORECASE
                ):
                    errors.append("Invalid Canadian postal code format")
            elif country == "UK":
                if not re.match(
                    r"^[A-Z]{1,2}\d[A-Z\d]? \d[A-Z]{2}$", postal_code, re.IGNORECASE
                ):
                    errors.append("Invalid UK postcode format")

        return len(errors) == 0, errors
