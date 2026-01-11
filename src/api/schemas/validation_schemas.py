"""
Validation schemas and functions
"""

import re
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from typing import Any, Dict, Optional

import phonenumbers
from email_validator import EmailNotValidError
from email_validator import validate_email as validate_email_address


def validate_email(email: str) -> Dict[str, Any]:
    """
    Validate email address
    """
    try:
        valid = validate_email_address(email)
        return {
            "valid": True,
            "email": valid.email,
            "normalized": valid.normalized,
            "domain": valid.domain,
        }
    except EmailNotValidError as e:
        return {"valid": False, "error": str(e), "email": email}


def validate_phone(phone_number: str, country_code: str = "US") -> Dict[str, Any]:
    """
    Validate phone number
    """
    try:
        parsed_number = phonenumbers.parse(phone_number, country_code)

        return {
            "valid": phonenumbers.is_valid_number(parsed_number),
            "phone_number": phonenumbers.format_number(
                parsed_number, phonenumbers.PhoneNumberFormat.E164
            ),
            "country_code": phonenumbers.region_code_for_number(parsed_number),
            "type": phonenumbers.number_type(parsed_number),
            "is_possible": phonenumbers.is_possible_number(parsed_number),
            "is_valid": phonenumbers.is_valid_number(parsed_number),
        }
    except phonenumbers.NumberParseException as e:
        return {"valid": False, "error": str(e), "phone_number": phone_number}


def validate_currency(amount: str, currency_code: str = "USD") -> Dict[str, Any]:
    """
    Validate currency amount
    """
    try:
        # Remove currency symbols and thousands separators
        clean_amount = re.sub(r"[^\d.-]", "", amount)
        decimal_amount = Decimal(clean_amount)

        # Validate decimal places
        if decimal_amount.as_tuple().exponent < -2:
            return {
                "valid": False,
                "error": f"Amount cannot have more than 2 decimal places",
                "amount": amount,
            }

        # Validate range
        if decimal_amount < 0:
            return {
                "valid": False,
                "error": "Amount cannot be negative",
                "amount": amount,
            }

        return {
            "valid": True,
            "amount": float(decimal_amount),
            "decimal_amount": decimal_amount,
            "currency_code": currency_code,
            "formatted": f"{currency_code} {decimal_amount:,.2f}",
        }
    except (ValueError, InvalidOperation) as e:
        return {"valid": False, "error": str(e), "amount": amount}


def validate_date_range(
    start_date: date, end_date: date, max_range_days: Optional[int] = None
) -> Dict[str, Any]:
    """
    Validate date range
    """
    if start_date > end_date:
        return {
            "valid": False,
            "error": "Start date cannot be after end date",
            "start_date": start_date,
            "end_date": end_date,
        }

    if max_range_days:
        days_diff = (end_date - start_date).days
        if days_diff > max_range_days:
            return {
                "valid": False,
                "error": f"Date range cannot exceed {max_range_days} days",
                "start_date": start_date,
                "end_date": end_date,
                "actual_days": days_diff,
            }

    return {
        "valid": True,
        "start_date": start_date,
        "end_date": end_date,
        "days": (end_date - start_date).days,
    }


def validate_postal_code(postal_code: str, country: str = "US") -> Dict[str, Any]:
    """
    Validate postal/zip code
    """
    patterns = {
        "US": r"^\d{5}(-\d{4})?$",
        "CA": r"^[A-Za-z]\d[A-Za-z] \d[A-Za-z]\d$",
        "UK": r"^[A-Z]{1,2}\d[A-Z\d]? ?\d[A-Z]{2}$",
        "AU": r"^\d{4}$",
        "DE": r"^\d{5}$",
        "FR": r"^\d{5}$",
        "JP": r"^\d{3}-\d{4}$",
    }

    pattern = patterns.get(country.upper())
    if not pattern:
        return {
            "valid": True,  # No validation for unknown country
            "postal_code": postal_code,
            "country": country,
            "note": "No validation pattern for this country",
        }

    if re.match(pattern, postal_code.strip()):
        return {
            "valid": True,
            "postal_code": postal_code,
            "country": country,
            "normalized": postal_code.strip().upper(),
        }
    else:
        return {
            "valid": False,
            "error": f"Invalid postal code format for {country}",
            "postal_code": postal_code,
            "country": country,
            "expected_pattern": pattern,
        }


def validate_url(url: str) -> Dict[str, Any]:
    """
    Validate URL
    """
    pattern = (
        r"^https?://(?:[-\w.]|(?:%[\da-fA-F]{2}))+(?:[/?#][-\w.~!$&\'()*+,;=:@%?#]*)?$"
    )

    if re.match(pattern, url):
        return {"valid": True, "url": url, "scheme": url.split("://")[0]}
    else:
        return {"valid": False, "error": "Invalid URL format", "url": url}


def validate_percentage(value: float) -> Dict[str, Any]:
    """
    Validate percentage value (0-100)
    """
    if 0 <= value <= 100:
        return {"valid": True, "value": value, "formatted": f"{value:.2f}%"}
    else:
        return {
            "valid": False,
            "error": "Percentage must be between 0 and 100",
            "value": value,
        }


def validate_agent_config(config: Dict[str, Any]) -> Dict[str, Any]:
    """
    Validate agent configuration
    """
    required_fields = ["agent_type", "name"]
    errors = []

    # Check required fields
    for field in required_fields:
        if field not in config:
            errors.append(f"Missing required field: {field}")

    # Validate agent_type
    if "agent_type" in config:
        valid_types = ["sales", "support", "operations", "finance", "rag", "management"]
        if config["agent_type"] not in valid_types:
            errors.append(f"Invalid agent_type. Must be one of: {valid_types}")

    # Validate configuration structure
    if "config" in config and not isinstance(config["config"], dict):
        errors.append("config must be a dictionary")

    # Validate timeout if present
    if "timeout" in config:
        try:
            timeout = float(config["timeout"])
            if timeout <= 0:
                errors.append("timeout must be positive")
        except (ValueError, TypeError):
            errors.append("timeout must be a number")

    if errors:
        return {"valid": False, "errors": errors, "config": config}

    return {"valid": True, "config": config, "validated_fields": list(config.keys())}
