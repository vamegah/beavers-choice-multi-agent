# src/agents/tools/validation_tools.py
import email.utils
import ipaddress
import json
import re
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from typing import Any, Dict, List, Optional, Tuple, Union
from urllib.parse import urlparse

import phonenumbers

from src.core.exceptions import FormatError, ValidationError

from ...config.logging import get_logger

logger = get_logger(__name__)


class ValidationTools:
    """Comprehensive validation tools for data, formats, and business rules"""

    def __init__(self):
        # Common regex patterns
        self.patterns = {
            "email": r"^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$",
            "phone_us": r"^\+1\d{10}$",
            "zip_us": r"^\d{5}(-\d{4})?$",
            "zip_ca": r"^[A-Za-z]\d[A-Za-z] \d[A-Za-z]\d$",
            "credit_card": r"^\d{13,19}$",
            "ssn": r"^\d{3}-\d{2}-\d{4}$",
            "url": r"^(https?|ftp)://[^\s/$.?#].[^\s]*$",
            "ipv4": r"^\d{1,3}\.\d{1,3}\.\d{1,3}\.\d{1,3}$",
            "uuid": r"^[0-9a-f]{8}-[0-9a-f]{4}-[1-5][0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$",
        }

        # Business validation rules
        self.business_rules = self._initialize_business_rules()

    def _initialize_business_rules(self) -> Dict[str, Any]:
        """Initialize business validation rules"""
        return {
            "order": {
                "min_amount": 10.0,
                "max_amount": 100000.0,
                "max_items": 50,
                "allowed_statuses": [
                    "pending",
                    "processing",
                    "shipped",
                    "delivered",
                    "cancelled",
                ],
            },
            "customer": {
                "min_age": 18,
                "allowed_types": ["individual", "corporate", "government", "nonprofit"],
                "max_credit_limit": 50000.0,
            },
            "product": {
                "min_price": 0.01,
                "max_price": 10000.0,
                "allowed_categories": [
                    "office",
                    "specialty",
                    "eco-friendly",
                    "custom",
                    "packaging",
                ],
                "weight_units": ["g", "kg", "lb", "oz"],
            },
            "shipping": {
                "max_weight_kg": 100.0,
                "max_dimension_cm": 200.0,
                "allowed_carriers": ["ups", "fedex", "usps", "dhl"],
                "max_distance_km": 5000.0,
            },
        }

    async def validate_email(self, email_address: str) -> Dict[str, Any]:
        """Validate email address format and domain"""
        try:
            # Basic format validation
            if not re.match(self.patterns["email"], email_address):
                return {
                    "valid": False,
                    "email": email_address,
                    "error": "Invalid email format",
                }

            # Parse email
            parsed_email = email.utils.parseaddr(email_address)
            if not parsed_email[1]:  # No email address found
                return {
                    "valid": False,
                    "email": email_address,
                    "error": "Could not parse email address",
                }

            # Extract domain
            domain = email_address.split("@")[1]

            # Check for common disposable email domains
            disposable_domains = {
                "tempmail.com",
                "mailinator.com",
                "guerrillamail.com",
                "10minutemail.com",
                "throwawaymail.com",
                "yopmail.com",
            }

            is_disposable = domain.lower() in disposable_domains

            # Check domain format
            domain_parts = domain.split(".")
            if len(domain_parts) < 2:
                return {
                    "valid": False,
                    "email": email_address,
                    "error": "Invalid domain format",
                }

            # MX record check (would require DNS lookup in production)
            has_mx = True  # Placeholder

            return {
                "valid": True,
                "email": email_address,
                "domain": domain,
                "local_part": email_address.split("@")[0],
                "is_disposable": is_disposable,
                "has_mx_records": has_mx,
                "normalized": email_address.lower().strip(),
            }

        except Exception as e:
            logger.error(f"Email validation failed for {email_address}: {e}")
            return {
                "valid": False,
                "email": email_address,
                "error": f"Validation error: {str(e)}",
            }

    async def validate_phone(
        self, phone_number: str, country_code: str = "US"
    ) -> Dict[str, Any]:
        """Validate phone number using phonenumbers library"""
        try:
            # Parse phone number
            parsed_number = phonenumbers.parse(phone_number, country_code)

            # Check if number is valid
            is_valid = phonenumbers.is_valid_number(parsed_number)

            # Check if number is possible
            is_possible = phonenumbers.is_possible_number(parsed_number)

            # Get number type
            number_type = phonenumbers.number_type(parsed_number)
            type_mapping = {
                0: "fixed_line",
                1: "mobile",
                2: "fixed_line_or_mobile",
                3: "toll_free",
                4: "premium_rate",
                5: "shared_cost",
                6: "voip",
                7: "personal_number",
                8: "pager",
                9: "uan",
                10: "voicemail",
                27: "unknown",
            }
            phone_type = type_mapping.get(number_type, "unknown")

            # Format in E.164 format
            e164_format = phonenumbers.format_number(
                parsed_number, phonenumbers.PhoneNumberFormat.E164
            )

            # Format for national display
            national_format = phonenumbers.format_number(
                parsed_number, phonenumbers.PhoneNumberFormat.NATIONAL
            )

            # Format for international display
            international_format = phonenumbers.format_number(
                parsed_number, phonenumbers.PhoneNumberFormat.INTERNATIONAL
            )

            # Get country
            region_code = phonenumbers.region_code_for_number(parsed_number)

            return {
                "valid": is_valid,
                "possible": is_possible,
                "phone_number": phone_number,
                "e164": e164_format,
                "national_format": national_format,
                "international_format": international_format,
                "country_code": region_code or country_code,
                "type": phone_type,
                "country_calling_code": parsed_number.country_code,
                "national_number": parsed_number.national_number,
            }

        except phonenumbers.NumberParseException as e:
            return {
                "valid": False,
                "phone_number": phone_number,
                "error": f"Parse error: {str(e)}",
            }
        except Exception as e:
            logger.error(f"Phone validation failed for {phone_number}: {e}")
            return {
                "valid": False,
                "phone_number": phone_number,
                "error": f"Validation error: {str(e)}",
            }

    async def validate_address(self, address: Dict[str, Any]) -> Dict[str, Any]:
        """Validate postal address"""
        try:
            required_fields = ["street", "city", "country"]
            missing_fields = [
                field for field in required_fields if field not in address
            ]

            if missing_fields:
                return {
                    "valid": False,
                    "address": address,
                    "error": f"Missing required fields: {', '.join(missing_fields)}",
                }

            street = address.get("street", "").strip()
            city = address.get("city", "").strip()
            state = address.get("state", "").strip()
            postal_code = address.get("postal_code", "").strip()
            country = address.get("country", "").strip().upper()

            # Validate street
            if len(street) < 5:
                return {
                    "valid": False,
                    "address": address,
                    "error": "Street address too short",
                }

            # Validate city
            if len(city) < 2:
                return {
                    "valid": False,
                    "address": address,
                    "error": "City name too short",
                }

            # Country-specific validations
            validation_result = {
                "valid": True,
                "address": address,
                "country": country,
                "normalized": {
                    "street": street,
                    "city": city.title(),
                    "state": state.upper() if state else "",
                    "postal_code": postal_code.upper(),
                    "country": country,
                },
            }

            # US address validation
            if country == "US":
                if state and len(state) != 2:
                    validation_result["warnings"] = ["State should be 2-letter code"]

                if postal_code:
                    if not re.match(self.patterns["zip_us"], postal_code):
                        validation_result["warnings"] = ["Invalid US ZIP code format"]

            # Canada address validation
            elif country == "CA":
                if state and len(state) != 2:
                    validation_result["warnings"] = ["Province should be 2-letter code"]

                if postal_code:
                    if not re.match(
                        self.patterns["zip_ca"], postal_code, re.IGNORECASE
                    ):
                        validation_result["warnings"] = [
                            "Invalid Canadian postal code format"
                        ]
                    else:
                        # Format postal code properly
                        validation_result["normalized"][
                            "postal_code"
                        ] = postal_code.upper()

            return validation_result

        except Exception as e:
            logger.error(f"Address validation failed: {e}")
            return {
                "valid": False,
                "address": address,
                "error": f"Validation error: {str(e)}",
            }

    async def validate_credit_card(
        self, card_number: str, card_type: str = None
    ) -> Dict[str, Any]:
        """Validate credit card number using Luhn algorithm"""
        try:
            # Remove spaces and dashes
            clean_number = re.sub(r"[\s-]", "", card_number)

            # Check basic format
            if not re.match(self.patterns["credit_card"], clean_number):
                return {
                    "valid": False,
                    "card_number": card_number,
                    "error": "Invalid card number format",
                }

            # Luhn algorithm validation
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

            is_luhn_valid = luhn_checksum(clean_number) == 0

            if not is_luhn_valid:
                return {
                    "valid": False,
                    "card_number": card_number,
                    "error": "Failed Luhn algorithm check",
                }

            # Determine card type if not provided
            if not card_type:
                card_type = self._detect_card_type(clean_number)

            # Validate length based on card type
            valid_lengths = {
                "visa": [13, 16, 19],
                "mastercard": [16],
                "amex": [15],
                "discover": [16, 19],
                "diners": [14, 16, 19],
                "jcb": [16, 17, 18, 19],
            }

            if card_type in valid_lengths:
                if len(clean_number) not in valid_lengths[card_type]:
                    return {
                        "valid": False,
                        "card_number": card_number,
                        "detected_type": card_type,
                        "error": f"Invalid length for {card_type} card",
                    }

            # Mask card number for security
            masked_number = (
                clean_number[:4] + "*" * (len(clean_number) - 8) + clean_number[-4:]
            )

            return {
                "valid": True,
                "card_number": card_number,
                "clean_number": clean_number,
                "masked_number": masked_number,
                "card_type": card_type,
                "length": len(clean_number),
                "iin": clean_number[:6],  # Issuer Identification Number
                "last_four": clean_number[-4:],
            }

        except Exception as e:
            logger.error(f"Credit card validation failed: {e}")
            return {
                "valid": False,
                "card_number": card_number,
                "error": f"Validation error: {str(e)}",
            }

    def _detect_card_type(self, card_number: str) -> str:
        """Detect credit card type from number"""
        # IIN ranges for different card types
        iin_ranges = {
            "visa": ["4"],
            "mastercard": ["51", "52", "53", "54", "55", "2221", "2720"],
            "amex": ["34", "37"],
            "discover": ["6011", "65", "644", "645", "646", "647", "648", "649", "622"],
            "diners": ["300", "301", "302", "303", "304", "305", "36", "38"],
            "jcb": ["35"],
        }

        for card_type, prefixes in iin_ranges.items():
            for prefix in prefixes:
                if card_number.startswith(prefix):
                    return card_type

        return "unknown"

    async def validate_date(
        self,
        date_str: str,
        date_format: str = "%Y-%m-%d",
        min_date: str = None,
        max_date: str = None,
    ) -> Dict[str, Any]:
        """Validate date string and check range constraints"""
        try:
            # Parse date
            parsed_date = datetime.strptime(date_str, date_format).date()

            # Check minimum date
            if min_date:
                min_date_obj = datetime.strptime(min_date, date_format).date()
                if parsed_date < min_date_obj:
                    return {
                        "valid": False,
                        "date": date_str,
                        "parsed_date": parsed_date.isoformat(),
                        "error": f"Date must be on or after {min_date}",
                    }

            # Check maximum date
            if max_date:
                max_date_obj = datetime.strptime(max_date, date_format).date()
                if parsed_date > max_date_obj:
                    return {
                        "valid": False,
                        "date": date_str,
                        "parsed_date": parsed_date.isoformat(),
                        "error": f"Date must be on or before {max_date}",
                    }

            # Additional validations
            is_future = parsed_date > date.today()
            is_past = parsed_date < date.today()
            is_today = parsed_date == date.today()

            # Calculate age if it's a birth date
            if min_date and "birth" in date_format.lower():
                today = date.today()
                age = today.year - parsed_date.year
                if (today.month, today.day) < (parsed_date.month, parsed_date.day):
                    age -= 1

            return {
                "valid": True,
                "date": date_str,
                "parsed_date": parsed_date.isoformat(),
                "iso_format": parsed_date.isoformat(),
                "is_future": is_future,
                "is_past": is_past,
                "is_today": is_today,
                "day_of_week": parsed_date.strftime("%A"),
                "month": parsed_date.strftime("%B"),
                "year": parsed_date.year,
            }

        except ValueError as e:
            return {
                "valid": False,
                "date": date_str,
                "error": f"Invalid date format: {str(e)}",
            }
        except Exception as e:
            logger.error(f"Date validation failed for {date_str}: {e}")
            return {
                "valid": False,
                "date": date_str,
                "error": f"Validation error: {str(e)}",
            }

    async def validate_url(
        self, url: str, check_accessible: bool = False
    ) -> Dict[str, Any]:
        """Validate URL format and optionally check accessibility"""
        try:
            # Parse URL
            parsed = urlparse(url)

            # Check scheme
            if parsed.scheme not in ["http", "https", "ftp"]:
                return {
                    "valid": False,
                    "url": url,
                    "error": f"Unsupported scheme: {parsed.scheme}",
                }

            # Check netloc (domain)
            if not parsed.netloc:
                return {"valid": False, "url": url, "error": "Missing domain"}

            # Check for common issues
            warnings = []

            if parsed.scheme == "http":
                warnings.append("Using HTTP instead of HTTPS")

            if "@" in parsed.netloc:
                warnings.append("URL contains credentials in domain")

            # Validate format with regex
            if not re.match(self.patterns["url"], url):
                warnings.append("URL format may be invalid")

            # Optional accessibility check
            is_accessible = None
            if check_accessible:
                import aiohttp

                try:
                    async with aiohttp.ClientSession() as session:
                        async with session.head(url, timeout=5) as response:
                            is_accessible = response.status < 400
                except:
                    is_accessible = False
                    warnings.append("URL accessibility check failed")

            return {
                "valid": True,
                "url": url,
                "parsed": {
                    "scheme": parsed.scheme,
                    "netloc": parsed.netloc,
                    "path": parsed.path,
                    "params": parsed.params,
                    "query": parsed.query,
                    "fragment": parsed.fragment,
                },
                "domain": parsed.netloc,
                "is_accessible": is_accessible,
                "warnings": warnings if warnings else None,
            }

        except Exception as e:
            logger.error(f"URL validation failed for {url}: {e}")
            return {"valid": False, "url": url, "error": f"Validation error: {str(e)}"}

    async def validate_ip_address(self, ip_address: str) -> Dict[str, Any]:
        """Validate IP address (IPv4 or IPv6)"""
        try:
            # Try IPv4
            try:
                ipv4 = ipaddress.IPv4Address(ip_address)
                return {
                    "valid": True,
                    "ip_address": ip_address,
                    "version": 4,
                    "is_private": ipv4.is_private,
                    "is_global": ipv4.is_global,
                    "is_multicast": ipv4.is_multicast,
                    "is_loopback": ipv4.is_loopback,
                    "is_reserved": ipv4.is_reserved,
                    "is_unspecified": ipaddress.IPv4Address(ip_address).is_unspecified,
                    "exploded": ipv4.exploded,
                    "compressed": ipv4.compressed,
                }
            except ipaddress.AddressValueError:
                pass

            # Try IPv6
            try:
                ipv6 = ipaddress.IPv6Address(ip_address)
                return {
                    "valid": True,
                    "ip_address": ip_address,
                    "version": 6,
                    "is_private": ipv6.is_private,
                    "is_global": ipv6.is_global,
                    "is_multicast": ipv6.is_multicast,
                    "is_loopback": ipv6.is_loopback,
                    "is_reserved": ipv6.is_reserved,
                    "is_unspecified": ipaddress.IPv6Address(ip_address).is_unspecified,
                    "exploded": ipv6.exploded,
                    "compressed": ipv6.compressed,
                }
            except ipaddress.AddressValueError:
                pass

            return {
                "valid": False,
                "ip_address": ip_address,
                "error": "Invalid IP address format",
            }

        except Exception as e:
            logger.error(f"IP address validation failed for {ip_address}: {e}")
            return {
                "valid": False,
                "ip_address": ip_address,
                "error": f"Validation error: {str(e)}",
            }

    async def validate_json(
        self, json_str: str, schema: Dict[str, Any] = None
    ) -> Dict[str, Any]:
        """Validate JSON string and optionally against schema"""
        try:
            # Parse JSON
            parsed_json = json.loads(json_str)

            result = {
                "valid": True,
                "json_string": json_str,
                "parsed": parsed_json,
                "size_bytes": len(json_str),
                "depth": self._calculate_json_depth(parsed_json),
            }

            # Validate against schema if provided
            if schema:
                schema_validation = await self._validate_json_schema(
                    parsed_json, schema
                )
                result["schema_validation"] = schema_validation
                if not schema_validation.get("valid", True):
                    result["valid"] = False
                    result["error"] = "Failed schema validation"

            return result

        except json.JSONDecodeError as e:
            return {
                "valid": False,
                "json_string": json_str,
                "error": f"JSON parse error: {str(e)}",
                "position": e.pos,
                "line": e.lineno,
                "column": e.colno,
            }
        except Exception as e:
            logger.error(f"JSON validation failed: {e}")
            return {
                "valid": False,
                "json_string": json_str,
                "error": f"Validation error: {str(e)}",
            }

    def _calculate_json_depth(self, obj, depth=0):
        """Calculate maximum depth of JSON structure"""
        if isinstance(obj, dict):
            if obj:
                return max(
                    self._calculate_json_depth(v, depth + 1) for v in obj.values()
                )
            else:
                return depth + 1
        elif isinstance(obj, list):
            if obj:
                return max(self._calculate_json_depth(item, depth + 1) for item in obj)
            else:
                return depth + 1
        else:
            return depth

    async def _validate_json_schema(
        self, data: Any, schema: Dict[str, Any]
    ) -> Dict[str, Any]:
        """Simple JSON schema validation"""
        # This is a simplified schema validation
        # In production, use a proper JSON schema validator like jsonschema

        errors = []

        def validate_required(obj, required_fields):
            if isinstance(obj, dict):
                missing = [field for field in required_fields if field not in obj]
                if missing:
                    errors.append(f"Missing required fields: {', '.join(missing)}")

        def validate_type(obj, expected_type):
            type_mapping = {
                "string": str,
                "number": (int, float, Decimal),
                "integer": int,
                "boolean": bool,
                "array": list,
                "object": dict,
                "null": type(None),
            }

            if expected_type in type_mapping:
                expected = type_mapping[expected_type]
                if not isinstance(obj, expected):
                    errors.append(
                        f"Expected type {expected_type}, got {type(obj).__name__}"
                    )

        # Check required fields
        if "required" in schema and isinstance(data, dict):
            validate_required(data, schema["required"])

        # Check type
        if "type" in schema:
            validate_type(data, schema["type"])

        # Check properties for objects
        if (
            schema.get("type") == "object"
            and "properties" in schema
            and isinstance(data, dict)
        ):
            for prop_name, prop_schema in schema["properties"].items():
                if prop_name in data:
                    prop_errors = await self._validate_json_schema(
                        data[prop_name], prop_schema
                    )
                    if prop_errors.get("errors"):
                        errors.extend(
                            [f"{prop_name}: {e}" for e in prop_errors["errors"]]
                        )

        # Check items for arrays
        if (
            schema.get("type") == "array"
            and "items" in schema
            and isinstance(data, list)
        ):
            for i, item in enumerate(data):
                item_errors = await self._validate_json_schema(item, schema["items"])
                if item_errors.get("errors"):
                    errors.extend([f"[{i}]: {e}" for e in item_errors["errors"]])

        return {"valid": len(errors) == 0, "errors": errors if errors else None}

    async def validate_business_rule(
        self, rule_type: str, data: Dict[str, Any]
    ) -> Dict[str, Any]:
        """Validate data against business rules"""
        try:
            if rule_type not in self.business_rules:
                return {
                    "valid": False,
                    "rule_type": rule_type,
                    "error": f"Unknown rule type: {rule_type}",
                }

            rules = self.business_rules[rule_type]
            violations = []
            warnings = []

            if rule_type == "order":
                # Validate order amount
                amount = data.get("total_amount", 0)
                if amount < rules["min_amount"]:
                    violations.append(
                        f"Order amount ${amount} below minimum ${rules['min_amount']}"
                    )
                if amount > rules["max_amount"]:
                    violations.append(
                        f"Order amount ${amount} above maximum ${rules['max_amount']}"
                    )

                # Validate item count
                item_count = len(data.get("items", []))
                if item_count > rules["max_items"]:
                    violations.append(
                        f"Item count {item_count} exceeds maximum {rules['max_items']}"
                    )

                # Validate status
                status = data.get("status", "")
                if status and status not in rules["allowed_statuses"]:
                    violations.append(f"Invalid status: {status}")

            elif rule_type == "customer":
                # Validate customer type
                customer_type = data.get("customer_type", "")
                if customer_type and customer_type not in rules["allowed_types"]:
                    violations.append(f"Invalid customer type: {customer_type}")

                # Validate credit limit
                credit_limit = data.get("credit_limit", 0)
                if credit_limit > rules["max_credit_limit"]:
                    warnings.append(
                        f"Credit limit ${credit_limit} above recommended maximum"
                    )

            elif rule_type == "product":
                # Validate price
                price = data.get("price", 0)
                if price < rules["min_price"]:
                    violations.append(
                        f"Price ${price} below minimum ${rules['min_price']}"
                    )
                if price > rules["max_price"]:
                    warnings.append(
                        f"Price ${price} above maximum ${rules['max_price']}"
                    )

                # Validate category
                category = data.get("category", "")
                if category and category not in rules["allowed_categories"]:
                    violations.append(f"Invalid category: {category}")

            elif rule_type == "shipping":
                # Validate weight
                weight = data.get("weight_kg", 0)
                if weight > rules["max_weight_kg"]:
                    violations.append(
                        f"Weight {weight}kg exceeds maximum {rules['max_weight_kg']}kg"
                    )

                # Validate carrier
                carrier = data.get("carrier", "")
                if carrier and carrier.lower() not in rules["allowed_carriers"]:
                    violations.append(f"Unsupported carrier: {carrier}")

            return {
                "valid": len(violations) == 0,
                "rule_type": rule_type,
                "data_validated": {
                    k: v for k, v in data.items() if k in ["id", "name", "type"]
                },
                "violations": violations if violations else None,
                "warnings": warnings if warnings else None,
                "rules_applied": list(rules.keys()),
            }

        except Exception as e:
            logger.error(f"Business rule validation failed for {rule_type}: {e}")
            return {
                "valid": False,
                "rule_type": rule_type,
                "error": f"Validation error: {str(e)}",
            }

    async def validate_data_quality(
        self, data: Dict[str, Any], required_fields: List[str] = None
    ) -> Dict[str, Any]:
        """Comprehensive data quality validation"""
        try:
            quality_score = 100
            issues = []
            metrics = {}

            # Check required fields
            if required_fields:
                missing_fields = [
                    field for field in required_fields if field not in data
                ]
                if missing_fields:
                    missing_count = len(missing_fields)
                    quality_score -= missing_count * 10
                    issues.append(
                        f"Missing required fields: {', '.join(missing_fields)}"
                    )
                metrics["required_fields_present"] = len(required_fields) - len(
                    missing_fields
                )

            # Check field completeness
            total_fields = len(data)
            empty_fields = [k for k, v in data.items() if v in [None, "", [], {}]]
            empty_count = len(empty_fields)

            if empty_count > 0:
                completeness = ((total_fields - empty_count) / total_fields) * 100
                quality_score -= (100 - completeness) / 2
                issues.append(
                    f"Empty fields: {', '.join(empty_fields[:5])}{'...' if len(empty_fields) > 5 else ''}"
                )
                metrics["completeness_percentage"] = round(completeness, 2)
                metrics["empty_field_count"] = empty_count

            # Check data types
            type_issues = []
            for field, value in data.items():
                if value is not None:
                    # Check for common type issues
                    if field.endswith("_date") or field.endswith("_at"):
                        if isinstance(value, str):
                            try:
                                datetime.fromisoformat(value.replace("Z", "+00:00"))
                            except:
                                type_issues.append(f"Invalid date format in {field}")

                    elif field.endswith("_amount") or field.endswith("_price"):
                        try:
                            float(value)
                        except:
                            type_issues.append(f"Invalid number in {field}")

            if type_issues:
                quality_score -= len(type_issues) * 5
                issues.extend(type_issues[:3])  # Show only first 3 type issues
                metrics["type_issue_count"] = len(type_issues)

            # Check for duplicates in lists
            for field, value in data.items():
                if isinstance(value, list) and len(value) > 1:
                    unique_count = len(set(str(v) for v in value))
                    if unique_count < len(value):
                        duplicate_count = len(value) - unique_count
                        quality_score -= duplicate_count * 2
                        issues.append(
                            f"Duplicate values in {field} ({duplicate_count} duplicates)"
                        )
                        metrics[f"{field}_duplicates"] = duplicate_count

            # Normalize quality score
            quality_score = max(0, min(100, quality_score))

            # Determine quality level
            if quality_score >= 90:
                quality_level = "Excellent"
            elif quality_score >= 75:
                quality_level = "Good"
            elif quality_score >= 60:
                quality_level = "Fair"
            else:
                quality_level = "Poor"

            return {
                "quality_score": round(quality_score, 2),
                "quality_level": quality_level,
                "total_fields": total_fields,
                "issues": issues if issues else None,
                "metrics": metrics,
                "timestamp": datetime.now().isoformat(),
            }

        except Exception as e:
            logger.error(f"Data quality validation failed: {e}")
            return {"quality_score": 0, "quality_level": "Error", "error": str(e)}

    async def health_check(self) -> Dict[str, Any]:
        """Perform health check on validation tools"""
        try:
            # Run test validations
            email_test = await self.validate_email("test@example.com")
            phone_test = await self.validate_phone("+12345678901", "US")
            date_test = await self.validate_date("2024-01-01")
            url_test = await self.validate_url("https://example.com")

            tests_passed = all(
                [
                    email_test["valid"],
                    phone_test["valid"],
                    date_test["valid"],
                    url_test["valid"],
                ]
            )

            return {
                "status": "healthy" if tests_passed else "unhealthy",
                "tests_passed": tests_passed,
                "pattern_count": len(self.patterns),
                "business_rule_sets": list(self.business_rules.keys()),
                "timestamp": datetime.now().isoformat(),
            }

        except Exception as e:
            return {
                "status": "unhealthy",
                "error": str(e),
                "timestamp": datetime.now().isoformat(),
            }
