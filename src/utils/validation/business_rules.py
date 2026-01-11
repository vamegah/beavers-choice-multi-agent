# src/utils/validation/business_rules.py
"""
Business rule validation for Beaver's Choice Paper Company
Implements domain-specific business logic and constraints with comprehensive compliance.
"""
import logging
import re
from abc import ABC, abstractmethod
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from typing import Any, Callable, Dict, List, Optional, Tuple, Union
from uuid import UUID

from sqlalchemy import and_, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from src.config.logging import get_logger
from src.database.core.models import (
    Customer,
    Inventory,
    Order,
    OrderItem,
    OrderStatus,
    Payment,
    Product,
    QuoteStatus,
)
from src.database.repositories.finance_repository import CreditNote, Invoice

logger = get_logger(__name__)


class ComplianceViolation:
    """Represents a compliance violation"""

    def __init__(
        self,
        rule_id: str,
        severity: str,  # 'low', 'medium', 'high', 'critical'
        message: str,
        remedy: str = None,
        regulation: str = None,
    ):
        self.rule_id = rule_id
        self.severity = severity
        self.message = message
        self.remedy = remedy
        self.regulation = regulation
        self.timestamp = datetime.now()

    def to_dict(self) -> Dict[str, Any]:
        return {
            "rule_id": self.rule_id,
            "severity": self.severity,
            "message": self.message,
            "remedy": self.remedy,
            "regulation": self.regulation,
            "timestamp": self.timestamp.isoformat(),
        }


class RegulatoryCompliance:
    """Enhanced regulatory compliance enforcement"""

    # Environmental regulations
    ENVIRONMENTAL_RULES = {
        "forest_stewardship": {
            "name": "FSC (Forest Stewardship Council) Certification",
            "products": ["paper", "cardboard", "wood_pulp"],
            "required_percentage": 70.0,
            "severity": "high",
        },
        "recycled_content": {
            "name": "EPA Recycled Content Standards",
            "min_recycled_percentage": 30.0,
            "products": ["office_paper", "newsprint"],
            "severity": "medium",
        },
        "chemical_emissions": {
            "name": "Clean Air Act Compliance",
            "max_voc_emissions": 15.0,  # mg/m³
            "regulated_chemicals": ["chlorine", "chlorine_dioxide"],
            "severity": "critical",
        },
    }

    # Trade regulations
    TRADE_RULES = {
        "export_controls": {
            "name": "Export Administration Regulations (EAR)",
            "restricted_countries": ["XX", "YY", "ZZ"],  # Example restricted countries
            "dual_use_items": ["specialty_papers", "technical_papers"],
            "severity": "critical",
        },
        "import_duties": {
            "name": "Harmonized Tariff Schedule",
            "tariff_codes": {
                "paper_rolls": "4801.00.00",
                "cut_paper": "4802.20.00",
                "specialty_paper": "4809.90.00",
            },
            "severity": "medium",
        },
    }

    # Safety regulations
    SAFETY_RULES = {
        "chemical_safety": {
            "name": "OSHA Hazard Communication Standard",
            "required_sds": True,
            "regulated_substances": ["formaldehyde", "chlorine"],
            "severity": "high",
        },
        "fire_safety": {
            "name": "NFPA Standards",
            "storage_requirements": {
                "paper_products": "type_3_sprinkler_system",
                "chemicals": "fireproof_cabinet",
            },
            "severity": "high",
        },
    }

    @classmethod
    def check_environmental_compliance(
        cls, product_data: Dict[str, Any]
    ) -> List[ComplianceViolation]:
        """Check environmental regulatory compliance"""
        violations = []

        # FSC Certification check
        fsc_rule = cls.ENVIRONMENTAL_RULES["forest_stewardship"]
        if product_data.get("product_type") in fsc_rule["products"]:
            fsc_percentage = product_data.get("fsc_certified_percentage", 0.0)
            if fsc_percentage < fsc_rule["required_percentage"]:
                violations.append(
                    ComplianceViolation(
                        rule_id="ENV_FSC_001",
                        severity=fsc_rule["severity"],
                        message=f"FSC certification insufficient: {fsc_percentage}% < {fsc_rule['required_percentage']}% required",
                        remedy="Source FSC-certified raw materials or obtain certification",
                        regulation=fsc_rule["name"],
                    )
                )

        # Recycled content check
        recycled_rule = cls.ENVIRONMENTAL_RULES["recycled_content"]
        if product_data.get("product_type") in recycled_rule["products"]:
            recycled_percentage = product_data.get("recycled_content_percentage", 0.0)
            if recycled_percentage < recycled_rule["min_recycled_percentage"]:
                violations.append(
                    ComplianceViolation(
                        rule_id="ENV_REC_001",
                        severity=recycled_rule["severity"],
                        message=f"Recycled content insufficient: {recycled_percentage}% < {recycled_rule['min_recycled_percentage']}% required",
                        remedy="Increase recycled content in manufacturing process",
                        regulation=recycled_rule["name"],
                    )
                )

        # Chemical emissions check
        emissions_rule = cls.ENVIRONMENTAL_RULES["chemical_emissions"]
        voc_emissions = product_data.get("voc_emissions", 0.0)
        if voc_emissions > emissions_rule["max_voc_emissions"]:
            violations.append(
                ComplianceViolation(
                    rule_id="ENV_EMI_001",
                    severity=emissions_rule["severity"],
                    message=f"VOC emissions exceed limit: {voc_emissions} mg/m³ > {emissions_rule['max_voc_emissions']} mg/m³",
                    remedy="Implement emission control technology or modify production process",
                    regulation=emissions_rule["name"],
                )
            )

        return violations

    @classmethod
    def check_trade_compliance(
        cls, order_data: Dict[str, Any]
    ) -> List[ComplianceViolation]:
        """Check international trade compliance"""
        violations = []

        # Export controls check
        export_rule = cls.TRADE_RULES["export_controls"]
        destination_country = order_data.get("destination_country", "").upper()
        product_category = order_data.get("product_category", "")

        if destination_country in export_rule["restricted_countries"]:
            violations.append(
                ComplianceViolation(
                    rule_id="TRD_EXP_001",
                    severity=export_rule["severity"],
                    message=f"Export to {destination_country} requires special license",
                    remedy="Obtain export license or decline shipment",
                    regulation=export_rule["name"],
                )
            )

        if product_category in export_rule["dual_use_items"] and destination_country:
            violations.append(
                ComplianceViolation(
                    rule_id="TRD_EXP_002",
                    severity=export_rule["severity"],
                    message=f"Dual-use item {product_category} requires end-user verification",
                    remedy="Complete end-user certificate and screening",
                    regulation=export_rule["name"],
                )
            )

        return violations

    @classmethod
    def check_safety_compliance(
        cls, facility_data: Dict[str, Any]
    ) -> List[ComplianceViolation]:
        """Check workplace safety compliance"""
        violations = []

        # Chemical safety check
        safety_rule = cls.SAFETY_RULES["chemical_safety"]
        chemicals_used = facility_data.get("chemicals_used", [])
        sds_available = facility_data.get("sds_sheets_available", [])

        for chemical in chemicals_used:
            if chemical in safety_rule["regulated_substances"]:
                if chemical not in sds_available:
                    violations.append(
                        ComplianceViolation(
                            rule_id="SAF_CHM_001",
                            severity=safety_rule["severity"],
                            message=f"Missing Safety Data Sheet for {chemical}",
                            remedy="Obtain and maintain current SDS for all hazardous chemicals",
                            regulation=safety_rule["name"],
                        )
                    )

        return violations


class DataProtectionCompliance:
    """Data protection and privacy compliance"""

    # GDPR compliance
    GDPR_RULES = {
        "data_retention": {
            "customer_data": 7 * 365,  # 7 years
            "marketing_data": 2 * 365,  # 2 years
            "transaction_logs": 6 * 365,  # 6 years
        },
        "consent_required": ["marketing_emails", "data_sharing", "analytics_tracking"],
        "data_subject_rights": [
            "access",
            "rectification",
            "erasure",
            "portability",
            "restrict_processing",
        ],
    }

    # PCI DSS for payment data
    PCI_DSS_RULES = {
        "data_encryption": {
            "card_numbers": "AES-256",
            "cvv": "not_stored",
            "expiry_dates": "encrypted",
        },
        "access_control": {
            "need_to_know_basis": True,
            "two_factor_auth": True,
            "session_timeout": 15,  # minutes
        },
    }

    @classmethod
    def check_gdpr_compliance(
        cls, data_request: Dict[str, Any]
    ) -> List[ComplianceViolation]:
        """Check GDPR compliance for data processing"""
        violations = []

        # Check data retention periods
        data_type = data_request.get("data_type")
        retention_days = data_request.get("retention_days", 0)

        if data_type in cls.GDPR_RULES["data_retention"]:
            max_retention = cls.GDPR_RULES["data_retention"][data_type]
            if retention_days > max_retention:
                violations.append(
                    ComplianceViolation(
                        rule_id="GDP_RET_001",
                        severity="high",
                        message=f"Data retention period exceeds GDPR limits: {retention_days} > {max_retention} days",
                        remedy="Implement data purging process",
                        regulation="GDPR Article 5(1)(e)",
                    )
                )

        # Check consent requirements
        processing_purpose = data_request.get("processing_purpose")
        consent_obtained = data_request.get("consent_obtained", False)

        if (
            processing_purpose in cls.GDPR_RULES["consent_required"]
            and not consent_obtained
        ):
            violations.append(
                ComplianceViolation(
                    rule_id="GDP_CON_001",
                    severity="critical",
                    message=f"GDPR consent required for {processing_purpose}",
                    remedy="Obtain explicit consent from data subject",
                    regulation="GDPR Article 6(1)(a)",
                )
            )

        return violations

    @classmethod
    def check_pci_compliance(
        cls, payment_data: Dict[str, Any]
    ) -> List[ComplianceViolation]:
        """Check PCI DSS compliance for payment processing"""
        violations = []

        # Check data encryption
        stored_fields = payment_data.get("stored_fields", [])
        encryption_status = payment_data.get("encryption_status", {})

        for field in stored_fields:
            if field == "cvv":
                violations.append(
                    ComplianceViolation(
                        rule_id="PCI_ENC_001",
                        severity="critical",
                        message="CVV data must not be stored after authorization",
                        remedy="Remove CVV from storage immediately after transaction",
                        regulation="PCI DSS Requirement 3.2",
                    )
                )
            elif (
                field in ["card_number", "expiry_date"]
                and encryption_status.get(field) != "encrypted"
            ):
                violations.append(
                    ComplianceViolation(
                        rule_id="PCI_ENC_002",
                        severity="critical",
                        message=f"Payment data {field} must be encrypted",
                        remedy="Implement strong encryption for sensitive payment data",
                        regulation="PCI DSS Requirement 3.4",
                    )
                )

        return violations


class BusinessRule(ABC):
    """Abstract base class for business rules"""

    @abstractmethod
    def evaluate(self, context: Dict[str, Any]) -> Tuple[bool, str]:
        """Evaluate rule, return (is_valid, error_message)"""
        pass

    def __call__(self, context: Dict[str, Any]) -> Tuple[bool, str]:
        return self.evaluate(context)


class EnhancedBusinessRuleEngine:
    """Enhanced business rule engine with comprehensive compliance checking"""

    def __init__(self):
        self.regulatory_compliance = RegulatoryCompliance()
        self.data_protection = DataProtectionCompliance()
        self.custom_rules = []

    async def validate_comprehensive_compliance(
        self, context: Dict[str, Any]
    ) -> Tuple[bool, List[ComplianceViolation], Dict[str, Any]]:
        """
        Comprehensive compliance validation covering all regulatory areas

        Args:
            context: Business context including product, order, customer data

        Returns:
            (is_compliant, violations_list, recommendations)
        """
        all_violations = []
        recommendations = {
            "immediate_actions": [],
            "monitoring_required": [],
            "process_improvements": [],
        }

        # Environmental compliance
        if "product_data" in context:
            env_violations = RegulatoryCompliance.check_environmental_compliance(
                context["product_data"]
            )
            all_violations.extend(env_violations)

        # Trade compliance
        if "order_data" in context:
            trade_violations = RegulatoryCompliance.check_trade_compliance(
                context["order_data"]
            )
            all_violations.extend(trade_violations)

        # Safety compliance
        if "facility_data" in context:
            safety_violations = RegulatoryCompliance.check_safety_compliance(
                context["facility_data"]
            )
            all_violations.extend(safety_violations)

        # Data protection compliance
        if "data_request" in context:
            gdpr_violations = DataProtectionCompliance.check_gdpr_compliance(
                context["data_request"]
            )
            all_violations.extend(gdpr_violations)

        if "payment_data" in context:
            pci_violations = DataProtectionCompliance.check_pci_compliance(
                context["payment_data"]
            )
            all_violations.extend(pci_violations)

        # Generate recommendations based on violations
        recommendations = self._generate_compliance_recommendations(all_violations)

        # Overall compliance status
        critical_violations = [v for v in all_violations if v.severity == "critical"]
        is_compliant = len(critical_violations) == 0

        logger.info(
            f"Compliance check completed: {len(all_violations)} violations found, "
            f"{len(critical_violations)} critical",
            violations=len(all_violations),
            critical=len(critical_violations),
        )

        return is_compliant, all_violations, recommendations

    def _generate_compliance_recommendations(
        self, violations: List[ComplianceViolation]
    ) -> Dict[str, Any]:
        """Generate actionable recommendations based on violations"""
        recommendations = {
            "immediate_actions": [],
            "monitoring_required": [],
            "process_improvements": [],
        }

        severity_actions = {
            "critical": "immediate_actions",
            "high": "immediate_actions",
            "medium": "monitoring_required",
            "low": "process_improvements",
        }

        for violation in violations:
            action_category = severity_actions.get(
                violation.severity, "process_improvements"
            )

            recommendation = {
                "rule_id": violation.rule_id,
                "action": violation.remedy or "Review compliance requirements",
                "regulation": violation.regulation,
                "priority": violation.severity,
                "estimated_effort": self._estimate_effort(violation),
            }

            recommendations[action_category].append(recommendation)

        return recommendations

    def _estimate_effort(self, violation: ComplianceViolation) -> str:
        """Estimate effort required to resolve violation"""
        if violation.severity == "critical":
            return "high"
        elif violation.severity == "high":
            return "medium"
        else:
            return "low"


class PricingRules:
    """Pricing-related business rules"""

    @staticmethod
    def validate_minimum_order_value(
        order_total: float, customer_type: str
    ) -> Tuple[bool, str]:
        """Validate minimum order value based on customer type"""
        minimums = {"new": 100.0, "existing": 50.0, "enterprise": 0.0, "premium": 25.0}

        minimum = minimums.get(customer_type, 100.0)

        if order_total < minimum:
            return (
                False,
                f"Minimum order value for {customer_type} customers is ${minimum}",
            )

        return True, ""

    @staticmethod
    def validate_maximum_discount(
        discount_percentage: float, customer_type: str, order_total: float
    ) -> Tuple[bool, str]:
        """Validate maximum discount based on customer type and order value"""
        max_discounts = {
            "new": 5.0,  # 5% max for new customers
            "existing": 10.0,  # 10% max for existing customers
            "enterprise": 20.0,  # 20% max for enterprise
            "premium": 15.0,  # 15% max for premium
        }

        max_allowed = max_discounts.get(customer_type, 5.0)

        # Additional discount for large orders
        if order_total > 10000:
            max_allowed += 5.0
        elif order_total > 5000:
            max_allowed += 2.0

        if discount_percentage > max_allowed:
            return (
                False,
                f"Maximum discount for {customer_type} customers is {max_allowed}%",
            )

        return True, ""

    @staticmethod
    def calculate_bulk_discount(quantity: int, base_price: float) -> Tuple[float, str]:
        """Calculate bulk discount based on quantity"""
        discount_tiers = [
            (1000, 0.15),  # 15% off for 1000+ units
            (500, 0.10),  # 10% off for 500+ units
            (100, 0.05),  # 5% off for 100+ units
            (50, 0.02),  # 2% off for 50+ units
        ]

        discount_percentage = 0.0
        discount_reason = "No bulk discount"

        for min_quantity, discount in discount_tiers:
            if quantity >= min_quantity:
                discount_percentage = discount
                discount_reason = (
                    f"{int(discount * 100)}% bulk discount for {quantity}+ units"
                )
                break

        discounted_price = base_price * (1 - discount_percentage)
        return discounted_price, discount_reason


class InventoryRules:
    """Inventory-related business rules"""

    @staticmethod
    def validate_stock_availability(
        product_code: str,
        requested_quantity: int,
        available_stock: int,
        lead_time_days: int,
    ) -> Tuple[bool, str, Optional[date]]:
        """Validate if requested quantity is available"""
        if available_stock >= requested_quantity:
            return True, "In stock", datetime.now().date()

        # Check if partial fulfillment is possible
        if available_stock > 0:
            message = f"Only {available_stock} units available in stock"
            if lead_time_days > 0:
                restock_date = datetime.now().date() + timedelta(days=lead_time_days)
                message += f", restock expected in {lead_time_days} days"
                return False, message, restock_date
            else:
                return False, message, None

        # No stock available
        if lead_time_days > 0:
            restock_date = datetime.now().date() + timedelta(days=lead_time_days)
            message = f"Out of stock, restock expected in {lead_time_days} days"
            return False, message, restock_date
        else:
            return False, "Out of stock, no restock date available", None

    @staticmethod
    def validate_minimum_order_quantity(
        product_code: str, requested_quantity: int, minimum_order: int
    ) -> Tuple[bool, str]:
        """Validate minimum order quantity"""
        if requested_quantity < minimum_order:
            return (
                False,
                f"Minimum order quantity for {product_code} is {minimum_order} units",
            )
        return True, ""

    @staticmethod
    def get_safety_stock_level(
        average_daily_sales: float, lead_time_days: int, service_level: float = 0.95
    ) -> int:
        """Calculate safety stock level based on sales history and lead time"""
        # Simple safety stock calculation
        safety_factor = 1.65  # For 95% service level
        safety_stock = safety_factor * average_daily_sales * (lead_time_days**0.5)
        return int(round(safety_stock))


class SalesRules:
    """Sales-related business rules"""

    @staticmethod
    def validate_credit_limit(
        customer_id: str,
        order_total: float,
        current_balance: float,
        credit_limit: float,
    ) -> Tuple[bool, str]:
        """Validate customer credit limit"""
        available_credit = credit_limit - current_balance

        if order_total > available_credit:
            return (
                False,
                f"Order total ${order_total:.2f} exceeds available credit ${available_credit:.2f}",
            )

        # Check if order would use more than 80% of available credit
        credit_utilization = (current_balance + order_total) / credit_limit * 100
        if credit_utilization > 80:
            warning = f"Warning: This order will bring credit utilization to {credit_utilization:.1f}%"
            logger.warning(warning)
            return True, warning

        return True, ""

    @staticmethod
    def validate_customer_status(
        customer_id: str, customer_status: str, overdue_invoices: int
    ) -> Tuple[bool, str]:
        """Validate customer status for new orders"""

        if customer_status == "suspended":
            return False, "Customer account is suspended"

        if customer_status == "pending_verification":
            return False, "Customer account pending verification"

        if overdue_invoices > 2:
            return False, f"Customer has {overdue_invoices} overdue invoices"

        if overdue_invoices > 0:
            warning = f"Warning: Customer has {overdue_invoices} overdue invoice(s)"
            logger.warning(warning)
            return True, warning

        return True, ""

    @staticmethod
    def identify_upsell_opportunities(
        order_items: List[Dict[str, Any]], customer_history: Dict[str, Any]
    ) -> List[Dict[str, Any]]:
        """Identify upsell opportunities based on order and customer history"""
        opportunities = []

        # Check for complementary products
        purchased_products = {item["product_code"] for item in order_items}

        # Define product complements (in reality, this would come from a database)
        product_complements = {
            "PAPER-BOND-A4-80GSM-MATTE": [
                "PAPER-ENVELOPE-WHITE-A4",
                "PAPER-LABEL-WHITE-A4",
            ],
            "PAPER-GLOSS-A3-100GSM-GLOSS": [
                "PAPER-CARD-300GSM-GLOSS",
                "PAPER-SLEEVE-GLOSS-A3",
            ],
            "PAPER-RECYCLED-LETTER-100LB-UNCOATED": ["PAPER-ENVELOPE-RECYCLED-LETTER"],
        }

        for product_code in purchased_products:
            complements = product_complements.get(product_code, [])
            for complement in complements:
                opportunities.append(
                    {
                        "type": "complementary_product",
                        "product_code": complement,
                        "reason": f"Complementary to {product_code}",
                        "confidence": 0.8,
                    }
                )

        # Check for volume discounts
        total_quantity = sum(item["quantity"] for item in order_items)
        if total_quantity >= 500:
            opportunities.append(
                {
                    "type": "volume_discount",
                    "product_code": "BULK-DISCOUNT",
                    "reason": f"Order qualifies for bulk discount ({total_quantity} units)",
                    "confidence": 1.0,
                }
            )

        # Check customer history for repeat purchases
        if customer_history and "frequent_products" in customer_history:
            frequent = customer_history["frequent_products"]
            for product in frequent:
                if product not in purchased_products:
                    opportunities.append(
                        {
                            "type": "frequent_purchase",
                            "product_code": product,
                            "reason": f"Customer frequently purchases this product",
                            "confidence": 0.9,
                        }
                    )

        return opportunities


class DiscountRules:
    """Discount-related business rules"""

    @staticmethod
    def apply_first_time_buyer_discount(
        customer_type: str, order_total: float, is_first_order: bool
    ) -> Tuple[float, str]:
        """Apply first-time buyer discount"""
        if customer_type == "new" and is_first_order and order_total >= 200:
            discount = order_total * 0.10  # 10% discount
            return discount, "10% first-time buyer discount"
        return 0.0, ""

    @staticmethod
    def apply_seasonal_discount(
        order_date: date, order_total: float, product_category: str
    ) -> Tuple[float, str]:
        """Apply seasonal discounts"""
        discounts = []

        # Holiday season discount (Nov-Dec)
        if 11 <= order_date.month <= 12:
            discount = order_total * 0.05  # 5% holiday discount
            discounts.append((discount, "5% holiday season discount"))

        # Back-to-school discount (July-August) for certain categories
        if order_date.month in [7, 8] and product_category in ["bond", "recycled"]:
            discount = order_total * 0.03  # 3% back-to-school discount
            discounts.append((discount, "3% back-to-school discount"))

        # Sum all applicable discounts
        total_discount = sum(d[0] for d in discounts)
        reasons = ", ".join(d[1] for d in discounts)

        return total_discount, reasons if reasons else ""

    @staticmethod
    def apply_loyalty_discount(
        customer_since: date, total_purchase_history: float, order_total: float
    ) -> Tuple[float, str]:
        """Apply loyalty discounts"""
        loyalty_years = (datetime.now().date() - customer_since).days / 365.25

        if loyalty_years >= 5:
            discount = order_total * 0.07  # 7% for 5+ years
            return discount, f"7% loyalty discount ({int(loyalty_years)} years)"
        elif loyalty_years >= 3:
            discount = order_total * 0.05  # 5% for 3+ years
            return discount, f"5% loyalty discount ({int(loyalty_years)} years)"
        elif loyalty_years >= 1:
            discount = order_total * 0.02  # 2% for 1+ years
            return discount, f"2% loyalty discount ({int(loyalty_years)} years)"

        return 0.0, ""


class ShippingRules:
    """Shipping-related business rules"""

    @staticmethod
    def calculate_shipping_cost(
        weight_kg: float,
        destination_country: str,
        shipping_method: str,
        order_total: float,
    ) -> Tuple[float, str]:
        """Calculate shipping cost based on weight and destination"""

        # Base shipping rates by method
        base_rates = {
            "standard": 5.0,
            "express": 15.0,
            "overnight": 25.0,
            "freight": 50.0,
        }

        if shipping_method not in base_rates:
            shipping_method = "standard"

        base_cost = base_rates[shipping_method]

        # Weight-based adjustments
        weight_cost = weight_kg * 2.0  # $2 per kg

        # Destination adjustments
        destination_multipliers = {
            "US": 1.0,
            "CA": 1.2,
            "UK": 1.5,
            "EU": 1.4,
            "AU": 1.8,
            "OTHER": 2.0,
        }

        multiplier = destination_multipliers.get(destination_country, 2.0)

        # Calculate total
        total_cost = (base_cost + weight_cost) * multiplier

        # Free shipping for large orders
        if order_total > 500:
            total_cost *= 0.5  # 50% off shipping

        if order_total > 1000:
            total_cost = 0.0  # Free shipping

        # Round to 2 decimal places
        total_cost = round(total_cost, 2)

        explanation = (
            f"{shipping_method.capitalize()} shipping to {destination_country}"
        )
        if order_total > 1000:
            explanation += " (free shipping for orders over $1000)"
        elif order_total > 500:
            explanation += " (50% shipping discount for orders over $500)"

        return total_cost, explanation

    @staticmethod
    def validate_shipping_address(
        address: Dict[str, Any], shipping_method: str
    ) -> Tuple[bool, str]:
        """Validate shipping address for chosen shipping method"""
        country = address.get("country", "").upper()

        # Check for shipping restrictions
        restricted_countries = ["CU", "IR", "KP", "SY", "RU"]  # US export restrictions

        if country in restricted_countries:
            return False, f"Cannot ship to {country} due to export restrictions"

        # Overnight shipping restrictions
        if shipping_method == "overnight":
            overnight_countries = ["US", "CA", "MX"]
            if country not in overnight_countries:
                return False, f"Overnight shipping not available to {country}"

        # PO Box restrictions for certain methods
        if address.get("is_po_box", False) and shipping_method in [
            "express",
            "overnight",
        ]:
            return (
                False,
                f"{shipping_method.capitalize()} shipping not available to PO Boxes",
            )

        return True, ""


class ComplianceRules:
    """Compliance and regulatory business rules"""

    @staticmethod
    def validate_export_compliance(
        product_codes: List[str], destination_country: str, customer_type: str
    ) -> Tuple[bool, str]:
        """Validate export compliance for international orders"""

        # Check for restricted products
        restricted_products = [
            "PAPER-SECURITY-WATERMARK-*",
            "PAPER-CHEMICAL-RESISTANT-*",
            "PAPER-GOVERNMENT-SPEC-*",
        ]

        for product_code in product_codes:
            for restricted_pattern in restricted_products:
                if restricted_pattern.endswith("*"):
                    pattern_base = restricted_pattern[:-1]
                    if product_code.startswith(pattern_base):
                        return False, f"Product {product_code} requires export license"

        # Country-specific restrictions
        high_risk_countries = ["CU", "IR", "KP", "SY"]
        if destination_country in high_risk_countries:
            return (
                False,
                f"Additional due diligence required for shipments to {destination_country}",
            )

        # Customer type restrictions
        if customer_type == "government" and destination_country not in [
            "US",
            "CA",
            "UK",
        ]:
            return (
                False,
                "Government customers require special approval for international shipping",
            )

        return True, ""

    @staticmethod
    def validate_data_privacy(
        customer_data: Dict[str, Any], data_usage: str
    ) -> Tuple[bool, str]:
        """Validate data privacy compliance (GDPR, CCPA, etc.)"""

        # Check for required consents
        required_consents = ["privacy_policy", "terms_of_service"]

        if data_usage == "marketing":
            required_consents.append("marketing_communications")

        for consent in required_consents:
            if not customer_data.get(f"consent_{consent}", False):
                return False, f"Missing required consent: {consent}"

        # Check for data minimization
        sensitive_fields = ["ssn", "passport_number", "driver_license"]
        for field in sensitive_fields:
            if field in customer_data and data_usage not in [
                "verification",
                "compliance",
            ]:
                return (
                    False,
                    f"Sensitive field {field} collected without proper justification",
                )

        # Check data retention
        if "data_retention_consent" not in customer_data:
            logger.warning("Data retention consent not explicitly given")

        return True, ""

    @staticmethod
    def validate_environmental_compliance(
        product_code: str, destination_state: str
    ) -> Tuple[bool, str]:
        """Validate environmental regulations (e.g., California Prop 65)"""

        # Products requiring Prop 65 warnings
        prop65_products = [
            "PAPER-RECYCLED-*",  # May contain trace chemicals from recycling
            "PAPER-COLORED-*",  # Colored inks may contain heavy metals
        ]

        if destination_state == "CA":
            for pattern in prop65_products:
                if pattern.endswith("*"):
                    pattern_base = pattern[:-1]
                    if product_code.startswith(pattern_base):
                        return True, "Prop 65 warning required for California shipment"

        return True, ""


class FinanceValidationRules:
    """Business rules validation for finance operations."""

    async def validate_customer_credit(
        self, db: AsyncSession, customer_id: UUID, amount: Optional[Decimal] = None
    ) -> Dict[str, Any]:
        """
        Validate customer credit for a transaction.

        Rules:
        1. Customer must be active
        2. Customer must have valid credit score (if applicable)
        3. If credit limit exists, transaction must not exceed available credit
        4. Customer must not have excessive overdue invoices
        """
        # Get customer
        customer_query = select(Customer).where(Customer.id == customer_id)
        customer_result = await db.execute(customer_query)
        customer = customer_result.scalar_one_or_none()

        if not customer:
            return {
                "valid": False,
                "code": "CUSTOMER_NOT_FOUND",
                "message": f"Customer not found: {customer_id}",
            }

        # Rule 1: Check customer status
        if customer.status != "active":
            return {
                "valid": False,
                "code": "CUSTOMER_INACTIVE",
                "message": f"Customer is not active: {customer.status}",
            }

        # Rule 2: Check credit score
        if customer.credit_score is not None and customer.credit_score < 600:
            return {
                "valid": False,
                "code": "LOW_CREDIT_SCORE",
                "message": f"Customer credit score too low: {customer.credit_score}",
            }

        if amount is not None:
            # Rule 3: Check credit limit
            if customer.credit_limit is not None:
                # Calculate current credit usage
                usage_query = select(
                    func.sum(Invoice.balance_due).label("current_usage")
                ).where(
                    and_(
                        Invoice.customer_id == customer_id,
                        Invoice.status.not_in(["paid", "cancelled"]),
                        Invoice.balance_due > 0,
                    )
                )

                usage_result = await db.execute(usage_query)
                current_usage = usage_result.scalar() or Decimal("0")

                available_credit = customer.credit_limit - current_usage

                if amount > available_credit:
                    return {
                        "valid": False,
                        "code": "CREDIT_LIMIT_EXCEEDED",
                        "message": f"Amount ${amount} exceeds available credit ${available_credit:.2f}",
                        "available_credit": float(available_credit),
                        "requested_amount": float(amount),
                    }

            # Rule 4: Check for excessive overdue invoices
            overdue_query = select(
                func.sum(Invoice.balance_due).label("overdue_amount"),
                func.count(Invoice.id).label("overdue_count"),
            ).where(
                and_(
                    Invoice.customer_id == customer_id,
                    Invoice.due_date < datetime.now(timezone.utc) - timedelta(days=90),
                    Invoice.status.not_in(["paid", "cancelled"]),
                    Invoice.balance_due > 0,
                )
            )

            overdue_result = await db.execute(overdue_query)
            overdue_stats = overdue_result.first()

            if overdue_stats.overdue_amount and overdue_stats.overdue_amount > Decimal(
                "10000"
            ):
                return {
                    "valid": False,
                    "code": "EXCESSIVE_OVERDUE",
                    "message": f"Customer has excessive overdue amount: ${overdue_stats.overdue_amount:.2f}",
                    "overdue_amount": float(overdue_stats.overdue_amount or 0),
                    "overdue_count": overdue_stats.overdue_count or 0,
                }

        return {
            "valid": True,
            "code": "CREDIT_APPROVED",
            "message": "Customer credit validated successfully",
            "customer_tier": customer.customer_tier,
            "credit_limit": (
                float(customer.credit_limit) if customer.credit_limit else None
            ),
        }

    async def validate_credit_card(
        self, card_number: str, cvv: str, expiration_date: date
    ) -> Dict[str, Any]:
        """
        Validate credit/debit card details.

        Rules:
        1. Card number must pass Luhn check
        2. CVV must be valid length
        3. Expiration date must be in the future
        """

        def luhn_check(card_num: str) -> bool:
            """Perform Luhn algorithm check"""
            digits = [int(d) for d in card_num if d.isdigit()]
            checksum = 0
            parity = len(digits) % 2
            for i, digit in enumerate(digits):
                if i % 2 == parity:
                    digit *= 2
                    if digit > 9:
                        digit -= 9
                checksum += digit
            return checksum % 10 == 0

        # Rule 1: Validate card number
        if not luhn_check(card_number):
            return {
                "valid": False,
                "code": "INVALID_CARD_NUMBER",
                "message": f"Card number failed Luhn check: {card_number}",
            }

        # Rule 2: Validate CVV length
        if not (cvv.isdigit() and len(cvv) in [3, 4]):
            return {
                "valid": False,
                "code": "INVALID_CVV",
                "message": f"CVV must be 3 or 4 digits: {cvv}",
            }

        # Rule 3: Validate expiration date
        today = datetime.now(timezone.utc).date()
        if expiration_date < today:
            return {
                "valid": False,
                "code": "CARD_EXPIRED",
                "message": f"Card expired on {expiration_date}",
                "expiration_date": expiration_date.isoformat(),
            }

        return {
            "valid": True,
            "code": "CARD_VALID",
            "message": "Card details validated successfully",
            "expiration_date": expiration_date.isoformat(),
        }

    async def validate_payment(
        self, db: AsyncSession, invoice_id: UUID, amount: Decimal, payment_method: str
    ) -> Dict[str, Any]:
        """
        Validate a payment before processing.

        Rules:
        1. Invoice must exist and be payable
        2. Payment amount must not exceed invoice balance
        3. Payment method must be valid
        4. Invoice must not be overdue beyond threshold (optional)
        """
        # Get invoice
        invoice_query = select(Invoice).where(Invoice.id == invoice_id)
        invoice_result = await db.execute(invoice_query)
        invoice = invoice_result.scalar_one_or_none()

        if not invoice:
            return {
                "valid": False,
                "code": "INVOICE_NOT_FOUND",
                "message": f"Invoice not found: {invoice_id}",
            }

        # Rule 1: Check invoice status
        if invoice.status in ["paid", "cancelled"]:
            return {
                "valid": False,
                "code": "INVOICE_NOT_PAYABLE",
                "message": f"Invoice status is {invoice.status}",
                "invoice_status": invoice.status,
            }

        # Rule 2: Check amount
        if amount <= 0:
            return {
                "valid": False,
                "code": "INVALID_AMOUNT",
                "message": f"Payment amount must be positive: {amount}",
                "amount": float(amount),
            }

        if amount > invoice.balance_due:
            return {
                "valid": False,
                "code": "AMOUNT_EXCEEDS_BALANCE",
                "message": f"Payment amount ${amount:.2f} exceeds invoice balance ${invoice.balance_due:.2f}",
                "invoice_balance": float(invoice.balance_due),
                "payment_amount": float(amount),
            }

        # Rule 3: Validate payment method
        valid_methods = [
            "credit_card",
            "debit_card",
            "bank_transfer",
            "check",
            "cash",
            "paypal",
        ]
        if payment_method not in valid_methods:
            return {
                "valid": False,
                "code": "INVALID_PAYMENT_METHOD",
                "message": f"Invalid payment method: {payment_method}",
                "valid_methods": valid_methods,
            }

        # Rule 4: Check if invoice is severely overdue (optional)
        if invoice.due_date and invoice.due_date < datetime.now(
            timezone.utc
        ) - timedelta(days=180):
            return {
                "valid": False,
                "code": "INVOICE_SERVERELY_OVERDUE",
                "message": f"Invoice is over 180 days overdue",
                "days_overdue": (datetime.now(timezone.utc) - invoice.due_date).days,
                "requires_manual_review": True,
            }

        # Additional validation for large payments
        if amount > Decimal("10000"):
            return {
                "valid": True,
                "code": "PAYMENT_VALID_LARGE",
                "message": "Large payment validated, may require additional verification",
                "requires_verification": True,
                "verification_level": "high",
            }

        return {
            "valid": True,
            "code": "PAYMENT_VALID",
            "message": "Payment validated successfully",
            "invoice_number": invoice.invoice_number,
            "invoice_balance": float(invoice.balance_due),
            "payment_amount": float(amount),
        }

    async def validate_card_expiration(
        self, card_number: str, expiration_date: date
    ) -> Dict[str, Any]:
        """
        Validate credit/debit card expiration.

        Rules:
        1. Card must not be expired
        2. Expiration date must be in valid format
        """
        today = datetime.now(timezone.utc).date()

        # Rule 2: Check expiration date format
        if not isinstance(expiration_date, date):
            return {
                "valid": False,
                "code": "INVALID_EXPIRATION_DATE",
                "message": f"Expiration date is not a valid date: {expiration_date}",
            }

        # Rule 1: Check if card is expired
        if expiration_date < today:
            return {
                "valid": False,
                "code": "CARD_EXPIRED",
                "message": f"Card expired on {expiration_date}",
                "expiration_date": expiration_date.isoformat(),
            }

        return {
            "valid": True,
            "code": "CARD_VALID",
            "message": "Card expiration validated successfully",
            "expiration_date": expiration_date.isoformat(),
        }

    async def validate_refund(
        self, db: AsyncSession, order_id: UUID, refund_amount: Decimal, reason: str
    ) -> Dict[str, Any]:
        """
        Validate a refund request.

        Rules:
        1. Order must exist and be eligible for refund
        2. Refund amount must not exceed order total
        3. Order must not be too old (based on return policy)
        4. Reason must be valid
        """
        # Get order
        order_query = select(Order).where(Order.id == order_id)
        order_result = await db.execute(order_query)
        order = order_result.scalar_one_or_none()

        if not order:
            return {
                "valid": False,
                "code": "ORDER_NOT_FOUND",
                "message": f"Order not found: {order_id}",
            }

        # Rule 1: Check order status
        if order.status not in ["delivered", "shipped"]:
            return {
                "valid": False,
                "code": "ORDER_NOT_REFUNDABLE",
                "message": f"Order status {order.status} is not eligible for refund",
                "order_status": order.status.value,
            }

        # Rule 2: Check amount
        if refund_amount <= 0:
            return {
                "valid": False,
                "code": "INVALID_REFUND_AMOUNT",
                "message": f"Refund amount must be positive: {refund_amount}",
                "amount": float(refund_amount),
            }

        if refund_amount > order.total_amount:
            return {
                "valid": False,
                "code": "REFUND_EXCEEDS_ORDER",
                "message": f"Refund amount ${refund_amount:.2f} exceeds order total ${order.total_amount:.2f}",
                "order_total": float(order.total_amount),
                "refund_amount": float(refund_amount),
            }

        # Rule 3: Check order age
        days_since_order = (datetime.now(timezone.utc) - order.order_date).days

        # Different policies based on customer tier
        customer_query = select(Customer).where(Customer.id == order.customer_id)
        customer_result = await db.execute(customer_query)
        customer = customer_result.scalar_one_or_none()

        max_refund_days = 30  # Standard policy

        if customer:
            if customer.customer_tier == "premium":
                max_refund_days = 60
            elif customer.customer_tier == "enterprise":
                max_refund_days = 90

        if days_since_order > max_refund_days:
            return {
                "valid": False,
                "code": "REFUND_WINDOW_EXPIRED",
                "message": f"Refund window expired. Order is {days_since_order} days old (max: {max_refund_days})",
                "days_since_order": days_since_order,
                "max_refund_days": max_refund_days,
            }

        # Rule 4: Validate reason
        valid_reasons = [
            "defective_product",
            "wrong_item",
            "late_delivery",
            "customer_dissatisfaction",
            "price_error",
            "other",
        ]

        if reason not in valid_reasons:
            return {
                "valid": False,
                "code": "INVALID_REFUND_REASON",
                "message": f"Invalid refund reason: {reason}",
                "valid_reasons": valid_reasons,
            }

        # Check if order has already been refunded
        refund_query = select(func.sum(Payment.amount).label("total_refunded")).where(
            and_(
                Payment.order_id == order_id,
                Payment.payment_method == "refund",
                Payment.status == "completed",
            )
        )

        refund_result = await db.execute(refund_query)
        total_refunded = refund_result.scalar() or Decimal("0")

        if total_refunded + refund_amount > order.total_amount:
            return {
                "valid": False,
                "code": "REFUND_LIMIT_EXCEEDED",
                "message": f"Total refunds would exceed order total. Already refunded: ${total_refunded:.2f}",
                "already_refunded": float(total_refunded),
                "new_refund": float(refund_amount),
                "order_total": float(order.total_amount),
            }

        return {
            "valid": True,
            "code": "REFUND_VALID",
            "message": "Refund validated successfully",
            "order_number": order.order_number,
            "order_total": float(order.total_amount),
            "refund_amount": float(refund_amount),
            "remaining_balance": float(
                order.total_amount - total_refunded - refund_amount
            ),
        }

    async def validate_credit_note(
        self, db: AsyncSession, customer_id: UUID, amount: Decimal, reason: str
    ) -> Dict[str, Any]:
        """
        Validate a credit note creation.

        Rules:
        1. Customer must exist and be active
        2. Amount must be positive
        3. Reason must be valid
        4. Customer must not have excessive credit notes
        """
        # Rule 1: Check customer
        customer_query = select(Customer).where(Customer.id == customer_id)
        customer_result = await db.execute(customer_query)
        customer = customer_result.scalar_one_or_none()

        if not customer:
            return {
                "valid": False,
                "code": "CUSTOMER_NOT_FOUND",
                "message": f"Customer not found: {customer_id}",
            }

        if customer.status != "active":
            return {
                "valid": False,
                "code": "CUSTOMER_INACTIVE",
                "message": f"Customer is not active: {customer.status}",
            }

        # Rule 2: Check amount
        if amount <= 0:
            return {
                "valid": False,
                "code": "INVALID_CREDIT_AMOUNT",
                "message": f"Credit amount must be positive: {amount}",
                "amount": float(amount),
            }

        # Rule 3: Validate reason
        valid_reasons = [
            "return",
            "discount",
            "adjustment",
            "error",
            "promotion",
            "goodwill",
        ]

        if reason not in valid_reasons:
            return {
                "valid": False,
                "code": "INVALID_CREDIT_REASON",
                "message": f"Invalid credit reason: {reason}",
                "valid_reasons": valid_reasons,
            }

        # Rule 4: Check for excessive credit notes
        credit_query = select(
            func.count(CreditNote.id).label("credit_count"),
            func.sum(CreditNote.total_amount).label("total_credit"),
        ).where(
            and_(
                CreditNote.customer_id == customer_id,
                CreditNote.status == "issued",
                CreditNote.issue_date
                >= datetime.now(timezone.utc) - timedelta(days=365),
            )
        )

        credit_result = await db.execute(credit_query)
        credit_stats = credit_result.first()

        if credit_stats.credit_count and credit_stats.credit_count > 10:
            return {
                "valid": False,
                "code": "EXCESSIVE_CREDITS",
                "message": f"Customer has {credit_stats.credit_count} credit notes in the last year (max: 10)",
                "credit_count": credit_stats.credit_count,
                "requires_approval": True,
            }

        # Check amount against customer's annual spend
        spend_query = (
            select(func.sum(Payment.amount).label("annual_spend"))
            .join(Invoice)
            .where(
                and_(
                    Invoice.customer_id == customer_id,
                    Payment.payment_date
                    >= datetime.now(timezone.utc) - timedelta(days=365),
                    Payment.status == "completed",
                )
            )
        )

        spend_result = await db.execute(spend_query)
        annual_spend = spend_result.scalar() or Decimal("0")

        if annual_spend > 0 and amount > annual_spend * Decimal(
            "0.1"
        ):  # More than 10% of annual spend
            return {
                "valid": False,
                "code": "CREDIT_AMOUNT_EXCESSIVE",
                "message": f"Credit amount ${amount:.2f} exceeds 10% of annual spend ${annual_spend:.2f}",
                "annual_spend": float(annual_spend),
                "credit_amount": float(amount),
                "requires_approval": True,
                "approval_level": "manager",
            }

        return {
            "valid": True,
            "code": "CREDIT_NOTE_VALID",
            "message": "Credit note validated successfully",
            "customer_name": customer.full_name,
            "customer_tier": customer.customer_tier,
            "credit_amount": float(amount),
            "requires_approval": amount
            > Decimal("1000"),  # Large credits require approval
        }


class SalesValidationRules:
    """Business rules validation for sales operations."""

    async def validate_order(
        self, db: AsyncSession, customer_id: UUID, items: List[Dict[str, Any]]
    ) -> Dict[str, Any]:
        """
        Validate an order before creation.

        Rules:
        1. Customer must be active
        2. All products must exist and be active
        3. Quantities must be positive
        4. Products must be in stock (optional based on customer tier)
        5. Order must meet minimum order value
        """
        validation_errors = []
        warnings = []

        # Rule 1: Check customer
        customer_query = select(Customer).where(Customer.id == customer_id)
        customer_result = await db.execute(customer_query)
        customer = customer_result.scalar_one_or_none()

        if not customer:
            validation_errors.append(
                {
                    "code": "CUSTOMER_NOT_FOUND",
                    "message": f"Customer not found: {customer_id}",
                    "field": "customer_id",
                }
            )
        elif customer.status != "active":
            validation_errors.append(
                {
                    "code": "CUSTOMER_INACTIVE",
                    "message": f"Customer is not active: {customer.status}",
                    "field": "customer_id",
                }
            )

        # Calculate order total and validate items
        order_total = Decimal("0")

        for i, item in enumerate(items):
            product_id = item.get("product_id")
            quantity = item.get("quantity", 1)

            # Rule 2: Check product exists and is active
            product_query = select(Product).where(Product.id == product_id)
            product_result = await db.execute(product_query)
            product = product_result.scalar_one_or_none()

            if not product:
                validation_errors.append(
                    {
                        "code": "PRODUCT_NOT_FOUND",
                        "message": f"Product not found: {product_id}",
                        "field": f"items[{i}].product_id",
                        "item_index": i,
                    }
                )
                continue

            if product.status != "active":
                validation_errors.append(
                    {
                        "code": "PRODUCT_INACTIVE",
                        "message": f"Product is not active: {product.status}",
                        "field": f"items[{i}].product_id",
                        "item_index": i,
                    }
                )

            # Rule 3: Check quantity
            if quantity <= 0:
                validation_errors.append(
                    {
                        "code": "INVALID_QUANTITY",
                        "message": f"Quantity must be positive: {quantity}",
                        "field": f"items[{i}].quantity",
                        "item_index": i,
                    }
                )

            # Rule 4: Check stock availability
            if (
                customer and customer.customer_tier != "enterprise"
            ):  # Enterprise customers can backorder
                inventory_query = select(
                    func.sum(Inventory.quantity_available).label("total_available")
                ).where(Inventory.product_id == product_id)

                inventory_result = await db.execute(inventory_query)
                total_available = inventory_result.scalar() or 0

                if total_available < quantity:
                    validation_errors.append(
                        {
                            "code": "INSUFFICIENT_STOCK",
                            "message": f"Insufficient stock for {product.sku}. Available: {total_available}, Requested: {quantity}",
                            "field": f"items[{i}].quantity",
                            "item_index": i,
                            "available": total_available,
                            "requested": quantity,
                        }
                    )
                elif total_available - quantity < 10:  # Low stock warning
                    warnings.append(
                        {
                            "code": "LOW_STOCK_WARNING",
                            "message": f"Low stock for {product.sku}. Only {total_available - quantity} units will remain",
                            "product_sku": product.sku,
                            "remaining_stock": total_available - quantity,
                        }
                    )

            # Calculate item total
            unit_price = item.get("unit_price", product.base_price)
            discount = item.get("discount_percentage", 0)
            item_total = unit_price * quantity * (1 - discount / 100)
            order_total += item_total

        # Rule 5: Minimum order value
        min_order_value = Decimal("50.00")  # Default minimum

        if customer:
            if customer.customer_tier == "enterprise":
                min_order_value = Decimal("0.00")  # No minimum for enterprise
            elif customer.customer_tier == "premium":
                min_order_value = Decimal("25.00")

        if order_total < min_order_value:
            validation_errors.append(
                {
                    "code": "MINIMUM_ORDER_VALUE",
                    "message": f"Order total ${order_total:.2f} is below minimum ${min_order_value:.2f}",
                    "field": "items",
                    "order_total": float(order_total),
                    "minimum_value": float(min_order_value),
                }
            )

        if validation_errors:
            return {
                "valid": False,
                "code": "ORDER_VALIDATION_FAILED",
                "message": "Order validation failed",
                "errors": validation_errors,
                "warnings": warnings if warnings else None,
            }

        return {
            "valid": True,
            "code": "ORDER_VALID",
            "message": "Order validated successfully",
            "order_total": float(order_total),
            "item_count": len(items),
            "warnings": warnings if warnings else None,
        }

    async def validate_quote(
        self, db: AsyncSession, customer_id: UUID, items: List[Dict[str, Any]]
    ) -> Dict[str, Any]:
        """
        Validate a quote before creation.

        Rules:
        1. Customer must exist
        2. All products must exist
        3. Discounts must be within allowed limits
        4. Quote must be profitable
        """
        validation_errors = []

        # Rule 1: Check customer
        customer_query = select(Customer).where(Customer.id == customer_id)
        customer_result = await db.execute(customer_query)
        customer = customer_result.scalar_one_or_none()

        if not customer:
            validation_errors.append(
                {
                    "code": "CUSTOMER_NOT_FOUND",
                    "message": f"Customer not found: {customer_id}",
                    "field": "customer_id",
                }
            )

        # Calculate quote totals
        subtotal = Decimal("0")
        cost_total = Decimal("0")

        for i, item in enumerate(items):
            product_id = item.get("product_id")
            quantity = item.get("quantity", 1)
            discount = item.get("discount_percentage", 0)

            # Rule 2: Check product exists
            product_query = select(Product).where(Product.id == product_id)
            product_result = await db.execute(product_query)
            product = product_result.scalar_one_or_none()

            if not product:
                validation_errors.append(
                    {
                        "code": "PRODUCT_NOT_FOUND",
                        "message": f"Product not found: {product_id}",
                        "field": f"items[{i}].product_id",
                        "item_index": i,
                    }
                )
                continue

            # Rule 3: Validate discount
            max_discount = self._get_max_discount(customer)

            if discount > max_discount:
                validation_errors.append(
                    {
                        "code": "DISCOUNT_EXCEEDS_LIMIT",
                        "message": f'Discount {discount}% exceeds maximum {max_discount}% for customer tier {customer.customer_tier if customer else "unknown"}',
                        "field": f"items[{i}].discount_percentage",
                        "item_index": i,
                        "applied_discount": discount,
                        "max_discount": max_discount,
                    }
                )

            # Calculate costs
            unit_price = item.get("unit_price", product.base_price)
            item_total = unit_price * quantity * (1 - discount / 100)
            subtotal += item_total

            cost_price = product.cost_price or product.base_price * Decimal("0.6")
            item_cost = cost_price * quantity
            cost_total += item_cost

        # Rule 4: Check profitability
        if subtotal > 0:
            profit_margin = (subtotal - cost_total) / subtotal * 100

            min_margin = Decimal("15.00")  # Minimum 15% margin

            if profit_margin < min_margin:
                validation_errors.append(
                    {
                        "code": "INSUFFICIENT_MARGIN",
                        "message": f"Profit margin {profit_margin:.2f}% is below minimum {min_margin}%",
                        "field": "items",
                        "profit_margin": float(profit_margin),
                        "minimum_margin": float(min_margin),
                        "requires_approval": True,
                    }
                )

        if validation_errors:
            return {
                "valid": False,
                "code": "QUOTE_VALIDATION_FAILED",
                "message": "Quote validation failed",
                "errors": validation_errors,
            }

        return {
            "valid": True,
            "code": "QUOTE_VALID",
            "message": "Quote validated successfully",
            "subtotal": float(subtotal),
            "cost_total": float(cost_total),
            "profit_margin": float(profit_margin) if subtotal > 0 else 0,
            "item_count": len(items),
        }

    def _get_max_discount(self, customer: Optional[Customer]) -> Decimal:
        """Get maximum allowed discount based on customer tier."""
        if not customer:
            return Decimal("10.00")  # Default for new customers

        tier_discounts = {
            "standard": Decimal("15.00"),
            "premium": Decimal("20.00"),
            "enterprise": Decimal("25.00"),
            "vip": Decimal("30.00"),
        }

        return tier_discounts.get(customer.customer_tier, Decimal("10.00"))


class InventoryValidationRules:
    """Business rules validation for inventory operations."""

    async def validate_inventory_adjustment(
        self,
        db: AsyncSession,
        product_id: UUID,
        warehouse_id: str,
        adjustment: int,
        adjustment_type: str,
    ) -> Dict[str, Any]:
        """
        Validate an inventory adjustment.

        Rules:
        1. Product must exist
        2. Warehouse must exist (or be creatable)
        3. Adjustment must not result in negative inventory
        4. Adjustment type must be valid
        5. Large adjustments require approval
        """
        validation_errors = []
        warnings = []

        # Rule 1: Check product exists
        product_query = select(Product).where(Product.id == product_id)
        product_result = await db.execute(product_query)
        product = product_result.scalar_one_or_none()

        if not product:
            validation_errors.append(
                {
                    "code": "PRODUCT_NOT_FOUND",
                    "message": f"Product not found: {product_id}",
                    "field": "product_id",
                }
            )
            return {
                "valid": False,
                "code": "ADJUSTMENT_VALIDATION_FAILED",
                "message": "Inventory adjustment validation failed",
                "errors": validation_errors,
            }

        # Rule 2: Check current inventory
        inventory_query = select(Inventory).where(
            and_(
                Inventory.product_id == product_id,
                Inventory.warehouse_id == warehouse_id,
            )
        )

        inventory_result = await db.execute(inventory_query)
        inventory = inventory_result.scalar_one_or_none()

        current_quantity = inventory.quantity_available if inventory else 0

        # Rule 3: Check for negative inventory
        new_quantity = current_quantity + adjustment

        if new_quantity < 0:
            validation_errors.append(
                {
                    "code": "NEGATIVE_INVENTORY",
                    "message": f"Adjustment would result in negative inventory. Current: {current_quantity}, Adjustment: {adjustment}",
                    "field": "adjustment",
                    "current_quantity": current_quantity,
                    "adjustment": adjustment,
                    "new_quantity": new_quantity,
                }
            )

        # Rule 4: Validate adjustment type
        valid_types = ["receipt", "adjustment", "damage", "return", "correction"]

        if adjustment_type not in valid_types:
            validation_errors.append(
                {
                    "code": "INVALID_ADJUSTMENT_TYPE",
                    "message": f"Invalid adjustment type: {adjustment_type}",
                    "field": "adjustment_type",
                    "valid_types": valid_types,
                }
            )

        # Rule 5: Check for large adjustments
        abs_adjustment = abs(adjustment)

        if abs_adjustment > 100:
            warnings.append(
                {
                    "code": "LARGE_ADJUSTMENT_WARNING",
                    "message": f"Large inventory adjustment: {adjustment} units",
                    "adjustment": adjustment,
                    "requires_review": True,
                    "review_level": "supervisor",
                }
            )

        # Check for suspicious patterns
        if adjustment_type == "damage" and abs_adjustment > 10:
            warnings.append(
                {
                    "code": "HIGH_DAMAGE_WARNING",
                    "message": f"High damage reported: {adjustment} units",
                    "adjustment": adjustment,
                    "requires_investigation": True,
                }
            )

        if validation_errors:
            return {
                "valid": False,
                "code": "ADJUSTMENT_VALIDATION_FAILED",
                "message": "Inventory adjustment validation failed",
                "errors": validation_errors,
                "warnings": warnings if warnings else None,
            }

        return {
            "valid": True,
            "code": "ADJUSTMENT_VALID",
            "message": "Inventory adjustment validated successfully",
            "product_sku": product.sku,
            "warehouse_id": warehouse_id,
            "current_quantity": current_quantity,
            "adjustment": adjustment,
            "new_quantity": new_quantity,
            "warnings": warnings if warnings else None,
            "requires_approval": abs_adjustment
            > 500,  # Large adjustments need approval
        }

    async def validate_reorder(
        self, db: AsyncSession, product_id: UUID, reorder_quantity: int
    ) -> Dict[str, Any]:
        """
        Validate a reorder request.

        Rules:
        1. Product must exist and be active
        2. Reorder quantity must be positive
        3. Must not exceed maximum order quantity
        4. Must meet minimum order quantity
        5. Must align with supplier lead times
        """
        validation_errors = []

        # Rule 1: Check product
        product_query = select(Product).where(Product.id == product_id)
        product_result = await db.execute(product_query)
        product = product_result.scalar_one_or_none()

        if not product:
            validation_errors.append(
                {
                    "code": "PRODUCT_NOT_FOUND",
                    "message": f"Product not found: {product_id}",
                    "field": "product_id",
                }
            )
            return {
                "valid": False,
                "code": "REORDER_VALIDATION_FAILED",
                "message": "Reorder validation failed",
                "errors": validation_errors,
            }

        if product.status != "active":
            validation_errors.append(
                {
                    "code": "PRODUCT_INACTIVE",
                    "message": f"Product is not active: {product.status}",
                    "field": "product_id",
                }
            )

        # Rule 2: Check quantity
        if reorder_quantity <= 0:
            validation_errors.append(
                {
                    "code": "INVALID_REORDER_QUANTITY",
                    "message": f"Reorder quantity must be positive: {reorder_quantity}",
                    "field": "reorder_quantity",
                }
            )

        # Rule 3: Check maximum order quantity
        max_order_quantity = 1000  # Default maximum

        if reorder_quantity > max_order_quantity:
            validation_errors.append(
                {
                    "code": "EXCEEDS_MAX_ORDER",
                    "message": f"Reorder quantity {reorder_quantity} exceeds maximum {max_order_quantity}",
                    "field": "reorder_quantity",
                    "reorder_quantity": reorder_quantity,
                    "max_order_quantity": max_order_quantity,
                }
            )

        # Rule 4: Check minimum order quantity
        min_order_quantity = 10  # Default minimum

        if reorder_quantity < min_order_quantity:
            validation_errors.append(
                {
                    "code": "BELOW_MIN_ORDER",
                    "message": f"Reorder quantity {reorder_quantity} is below minimum {min_order_quantity}",
                    "field": "reorder_quantity",
                    "reorder_quantity": reorder_quantity,
                    "min_order_quantity": min_order_quantity,
                }
            )

        # Rule 5: Check supplier lead time
        if product.lead_time_days and product.lead_time_days > 30:
            # Check if we have enough safety stock
            inventory_query = select(
                func.sum(Inventory.quantity_available).label("total_available")
            ).where(Inventory.product_id == product_id)

            inventory_result = await db.execute(inventory_query)
            total_available = inventory_result.scalar() or 0

            # Estimate daily sales
            daily_sales_query = (
                select(func.sum(OrderItem.quantity).label("total_sold"))
                .join(Order)
                .where(
                    and_(
                        OrderItem.product_id == product_id,
                        Order.order_date
                        >= datetime.now(timezone.utc) - timedelta(days=30),
                        Order.status.not_in(["cancelled", "refunded"]),
                    )
                )
            )

            daily_sales_result = await db.execute(daily_sales_query)
            monthly_sales = daily_sales_result.scalar() or 0
            estimated_daily_sales = monthly_sales / 30

            days_of_coverage = (
                total_available / estimated_daily_sales
                if estimated_daily_sales > 0
                else 999
            )

            if days_of_coverage < product.lead_time_days:
                # Warning but not an error
                pass  # This would be a warning in production

        if validation_errors:
            return {
                "valid": False,
                "code": "REORDER_VALIDATION_FAILED",
                "message": "Reorder validation failed",
                "errors": validation_errors,
            }

        return {
            "valid": True,
            "code": "REORDER_VALID",
            "message": "Reorder validated successfully",
            "product_sku": product.sku,
            "reorder_quantity": reorder_quantity,
            "supplier": product.supplier_name,
            "lead_time_days": product.lead_time_days,
            "estimated_cost": (
                float(product.cost_price * reorder_quantity)
                if product.cost_price
                else None
            ),
        }


class CustomerValidationRules:
    """Business rules validation for customer operations."""

    async def validate_customer_creation(
        self,
        db: AsyncSession,
        email: str,
        company_data: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        """
        Validate a new customer creation.

        Rules:
        1. Email must be unique
        2. Email must be valid format
        3. Company data must be complete if provided
        4. Credit application must be valid if requested
        """
        validation_errors = []

        # Rule 1: Check email uniqueness
        existing_query = select(Customer).where(Customer.email == email)
        existing_result = await db.execute(existing_query)
        existing_customer = existing_result.scalar_one_or_none()

        if existing_customer:
            validation_errors.append(
                {
                    "code": "EMAIL_EXISTS",
                    "message": f"Customer with email {email} already exists",
                    "field": "email",
                    "existing_customer_id": str(existing_customer.id),
                }
            )

        # Rule 2: Validate email format (simplified)
        if "@" not in email or "." not in email.split("@")[-1]:
            validation_errors.append(
                {
                    "code": "INVALID_EMAIL",
                    "message": f"Invalid email format: {email}",
                    "field": "email",
                }
            )

        # Rule 3: Validate company data
        if company_data:
            required_fields = ["company_name", "industry"]

            for field in required_fields:
                if not company_data.get(field):
                    validation_errors.append(
                        {
                            "code": "MISSING_COMPANY_FIELD",
                            "message": f"Missing required company field: {field}",
                            "field": f"company.{field}",
                        }
                    )

        if validation_errors:
            return {
                "valid": False,
                "code": "CUSTOMER_VALIDATION_FAILED",
                "message": "Customer creation validation failed",
                "errors": validation_errors,
            }

        return {
            "valid": True,
            "code": "CUSTOMER_VALID",
            "message": "Customer creation validated successfully",
            "email": email,
            "requires_credit_check": company_data is not None,
        }

    async def validate_customer_update(
        self, db: AsyncSession, customer_id: UUID, update_data: Dict[str, Any]
    ) -> Dict[str, Any]:
        """
        Validate customer update.

        Rules:
        1. Customer must exist
        2. Email must remain unique if changed
        3. Credit limit changes require approval
        4. Tier changes must follow promotion rules
        """
        validation_errors = []
        warnings = []

        # Rule 1: Check customer exists
        customer_query = select(Customer).where(Customer.id == customer_id)
        customer_result = await db.execute(customer_query)
        customer = customer_result.scalar_one_or_none()

        if not customer:
            validation_errors.append(
                {
                    "code": "CUSTOMER_NOT_FOUND",
                    "message": f"Customer not found: {customer_id}",
                    "field": "customer_id",
                }
            )
            return {
                "valid": False,
                "code": "UPDATE_VALIDATION_FAILED",
                "message": "Customer update validation failed",
                "errors": validation_errors,
            }

        # Rule 2: Check email uniqueness if changed
        if "email" in update_data and update_data["email"] != customer.email:
            existing_query = select(Customer).where(
                and_(Customer.email == update_data["email"], Customer.id != customer_id)
            )
            existing_result = await db.execute(existing_query)
            existing_customer = existing_result.scalar_one_or_none()

            if existing_customer:
                validation_errors.append(
                    {
                        "code": "EMAIL_EXISTS",
                        "message": f'Another customer with email {update_data["email"]} already exists',
                        "field": "email",
                    }
                )

        # Rule 3: Credit limit changes
        if "credit_limit" in update_data:
            old_limit = customer.credit_limit or Decimal("0")
            new_limit = update_data["credit_limit"]

            # More than 50% increase
            if new_limit > old_limit * Decimal("1.5"):
                warnings.append(
                    {
                        "code": "CREDIT_LIMIT_INCREASE",
                        "message": f"Credit limit increase from ${old_limit:.2f} to ${new_limit:.2f} requires approval",
                        "old_limit": float(old_limit),
                        "new_limit": float(new_limit),
                        "increase_percent": (
                            float((new_limit - old_limit) / old_limit * 100)
                            if old_limit > 0
                            else 100
                        ),
                        "requires_approval": True,
                        "approval_level": "manager",
                    }
                )

        # Rule 4: Tier changes
        if (
            "customer_tier" in update_data
            and update_data["customer_tier"] != customer.customer_tier
        ):
            old_tier = customer.customer_tier
            new_tier = update_data["customer_tier"]

            # Define tier hierarchy
            tier_hierarchy = ["standard", "premium", "enterprise", "vip"]

            old_index = (
                tier_hierarchy.index(old_tier) if old_tier in tier_hierarchy else -1
            )
            new_index = (
                tier_hierarchy.index(new_tier) if new_tier in tier_hierarchy else -1
            )

            if new_index > old_index:  # Upgrade
                # Check if customer qualifies for upgrade
                qualifies = await self._customer_qualifies_for_upgrade(
                    db, customer_id, new_tier
                )

                if not qualifies["qualified"]:
                    validation_errors.append(
                        {
                            "code": "TIER_UPGRADE_DENIED",
                            "message": f'Customer does not qualify for {new_tier} tier: {qualifies["reason"]}',
                            "field": "customer_tier",
                            "current_tier": old_tier,
                            "requested_tier": new_tier,
                            "reason": qualifies["reason"],
                        }
                    )
            elif new_index < old_index:  # Downgrade
                warnings.append(
                    {
                        "code": "TIER_DOWNGRADE_WARNING",
                        "message": f"Downgrading customer from {old_tier} to {new_tier} tier",
                        "current_tier": old_tier,
                        "new_tier": new_tier,
                        "requires_confirmation": True,
                    }
                )

        if validation_errors:
            return {
                "valid": False,
                "code": "UPDATE_VALIDATION_FAILED",
                "message": "Customer update validation failed",
                "errors": validation_errors,
                "warnings": warnings if warnings else None,
            }

        return {
            "valid": True,
            "code": "UPDATE_VALID",
            "message": "Customer update validated successfully",
            "warnings": warnings if warnings else None,
            "requires_approval": any(
                w.get("requires_approval", False) for w in warnings
            ),
        }

    async def _customer_qualifies_for_upgrade(
        self, db: AsyncSession, customer_id: UUID, target_tier: str
    ) -> Dict[str, Any]:
        """Check if customer qualifies for tier upgrade."""
        # Get customer order history
        order_query = select(
            func.count(Order.id).label("order_count"),
            func.sum(Order.total_amount).label("total_spent"),
            func.min(Order.order_date).label("first_order"),
        ).where(
            and_(
                Order.customer_id == customer_id,
                Order.status.not_in(["cancelled", "refunded"]),
            )
        )

        order_result = await db.execute(order_query)
        order_stats = order_result.first()

        # Define tier requirements
        tier_requirements = {
            "premium": {
                "min_orders": 5,
                "min_revenue": Decimal("5000"),
                "min_months": 3,
            },
            "enterprise": {
                "min_orders": 20,
                "min_revenue": Decimal("25000"),
                "min_months": 6,
            },
            "vip": {
                "min_orders": 50,
                "min_revenue": Decimal("100000"),
                "min_months": 12,
            },
        }

        requirements = tier_requirements.get(target_tier)

        if not requirements:
            return {"qualified": False, "reason": f"Unknown tier: {target_tier}"}

        # Check requirements
        failures = []

        if order_stats.order_count < requirements["min_orders"]:
            failures.append(
                f'Minimum orders: {requirements["min_orders"]}, Actual: {order_stats.order_count}'
            )

        if (order_stats.total_spent or Decimal("0")) < requirements["min_revenue"]:
            failures.append(
                f'Minimum revenue: ${requirements["min_revenue"]}, Actual: ${order_stats.total_spent or 0:.2f}'
            )

        if order_stats.first_order:
            months_active = (
                datetime.now(timezone.utc) - order_stats.first_order
            ).days / 30.44
            if months_active < requirements["min_months"]:
                failures.append(
                    f'Minimum months active: {requirements["min_months"]}, Actual: {months_active:.1f}'
                )

        if failures:
            return {"qualified": False, "reason": "; ".join(failures)}

        return {"qualified": True, "reason": "All requirements met"}


class PolicyValidator:
    """
    Centralized policy validator for business rules.
    Manages and applies multiple validation rules.
    """

    def __init__(self):
        self.finance_rules = FinanceValidationRules()
        self.sales_rules = SalesValidationRules()
        self.inventory_rules = InventoryValidationRules()
        self.customer_rules = CustomerValidationRules()
        logger.info("PolicyValidator initialized")

    async def validate_transaction(
        self,
        db: AsyncSession,
        transaction_type: str,
        context: Dict[str, Any],
    ) -> Dict[str, Any]:
        """
        Validate a transaction based on type and context.

        Args:
            db: Database session
            transaction_type: Type of transaction (order, payment, refund, etc.)
            context: Transaction context data

        Returns:
            Validation result with status and details
        """
        try:
            if transaction_type == "order":
                return await self.sales_rules.validate_order(
                    db, context["customer_id"], context["items"]
                )
            elif transaction_type == "payment":
                return await self.finance_rules.validate_payment(
                    db,
                    context["invoice_id"],
                    context["amount"],
                    context["payment_method"],
                )
            elif transaction_type == "refund":
                return await self.finance_rules.validate_refund(
                    db,
                    context["order_id"],
                    context["refund_amount"],
                    context["reason"],
                )
            elif transaction_type == "credit_note":
                return await self.finance_rules.validate_credit_note(
                    db,
                    context["customer_id"],
                    context["amount"],
                    context["reason"],
                )
            elif transaction_type == "quote":
                return await self.sales_rules.validate_quote(
                    db, context["customer_id"], context["items"]
                )
            elif transaction_type == "inventory_adjustment":
                return await self.inventory_rules.validate_inventory_adjustment(
                    db,
                    context["product_id"],
                    context["warehouse_id"],
                    context["adjustment"],
                    context["adjustment_type"],
                )
            elif transaction_type == "reorder":
                return await self.inventory_rules.validate_reorder(
                    db, context["product_id"], context["reorder_quantity"]
                )
            elif transaction_type == "customer_creation":
                return await self.customer_rules.validate_customer_creation(
                    db, context["email"], context.get("company_data")
                )
            elif transaction_type == "customer_update":
                return await self.customer_rules.validate_customer_update(
                    db, context["customer_id"], context["update_data"]
                )
            else:
                return {
                    "valid": False,
                    "code": "UNKNOWN_TRANSACTION_TYPE",
                    "message": f"Unknown transaction type: {transaction_type}",
                }

        except Exception as e:
            logger.error(f"Error validating {transaction_type} transaction: {str(e)}")
            return {
                "valid": False,
                "code": "VALIDATION_ERROR",
                "message": f"Validation error: {str(e)}",
            }

    def validate_business_rule(
        self, rule: BusinessRule, context: Dict[str, Any]
    ) -> Tuple[bool, str]:
        """
        Validate a single business rule.

        Args:
            rule: Business rule to validate
            context: Rule context data

        Returns:
            Tuple of (is_valid, error_message)
        """
        try:
            return rule.evaluate(context)
        except Exception as e:
            logger.error(f"Error evaluating business rule: {str(e)}")
            return False, f"Rule evaluation error: {str(e)}"

    def validate_multiple_rules(
        self, rules: List[BusinessRule], context: Dict[str, Any]
    ) -> Dict[str, Any]:
        """
        Validate multiple business rules.

        Args:
            rules: List of business rules to validate
            context: Rule context data

        Returns:
            Validation result with all rule outcomes
        """
        results = []
        all_valid = True

        for i, rule in enumerate(rules):
            is_valid, message = self.validate_business_rule(rule, context)
            results.append(
                {
                    "rule_index": i,
                    "rule_name": rule.__class__.__name__,
                    "valid": is_valid,
                    "message": message,
                }
            )

            if not is_valid:
                all_valid = False

        return {
            "valid": all_valid,
            "code": "ALL_RULES_PASSED" if all_valid else "RULE_VIOLATIONS",
            "message": (
                "All rules passed"
                if all_valid
                else f"{sum(1 for r in results if not r['valid'])} rule(s) failed"
            ),
            "rule_results": results,
        }

    async def check_authorization(
        self,
        db: AsyncSession,
        user_id: UUID,
        action: str,
        resource_type: str,
        resource_id: Optional[UUID] = None,
    ) -> Dict[str, Any]:
        """
        Check if user is authorized to perform an action.

        Args:
            db: Database session
            user_id: User ID
            action: Action to perform (create, read, update, delete, approve)
            resource_type: Type of resource (order, invoice, customer, etc.)
            resource_id: Specific resource ID (optional)

        Returns:
            Authorization result
        """
        # This is a simplified authorization check
        # In production, this would integrate with a proper RBAC system

        try:
            # Define action permissions by resource type
            permissions = {
                "order": ["create", "read", "update", "cancel"],
                "invoice": ["create", "read", "update", "void", "approve"],
                "payment": ["create", "read", "process", "refund"],
                "customer": ["create", "read", "update", "delete"],
                "product": ["create", "read", "update", "delete"],
                "inventory": ["read", "adjust", "transfer"],
                "quote": ["create", "read", "update", "convert"],
                "credit_note": ["create", "read", "approve", "void"],
            }

            # Check if resource type is valid
            if resource_type not in permissions:
                return {
                    "authorized": False,
                    "code": "UNKNOWN_RESOURCE_TYPE",
                    "message": f"Unknown resource type: {resource_type}",
                }

            # Check if action is valid for resource type
            if action not in permissions[resource_type]:
                return {
                    "authorized": False,
                    "code": "INVALID_ACTION",
                    "message": f"Action {action} not allowed on {resource_type}",
                    "allowed_actions": permissions[resource_type],
                }

            # In production, check user roles and permissions from database
            # For now, return authorized
            return {
                "authorized": True,
                "code": "AUTHORIZED",
                "message": f"User authorized to {action} {resource_type}",
                "user_id": str(user_id),
                "action": action,
                "resource_type": resource_type,
            }

        except Exception as e:
            logger.error(f"Error checking authorization: {str(e)}")
            return {
                "authorized": False,
                "code": "AUTHORIZATION_ERROR",
                "message": f"Authorization check error: {str(e)}",
            }

    def apply_policy(self, policy_name: str, context: Dict[str, Any]) -> Dict[str, Any]:
        """
        Apply a named business policy.

        Args:
            policy_name: Name of the policy to apply
            context: Policy context data

        Returns:
            Policy application result
        """
        policies = {
            "minimum_order_value": self._apply_minimum_order_policy,
            "discount_limit": self._apply_discount_limit_policy,
            "credit_limit": self._apply_credit_limit_policy,
            "stock_availability": self._apply_stock_availability_policy,
            "shipping_restriction": self._apply_shipping_restriction_policy,
        }

        if policy_name not in policies:
            return {
                "valid": False,
                "code": "UNKNOWN_POLICY",
                "message": f"Unknown policy: {policy_name}",
            }

        try:
            return policies[policy_name](context)
        except Exception as e:
            logger.error(f"Error applying policy {policy_name}: {str(e)}")
            return {
                "valid": False,
                "code": "POLICY_ERROR",
                "message": f"Error applying policy: {str(e)}",
            }

    def _apply_minimum_order_policy(self, context: Dict[str, Any]) -> Dict[str, Any]:
        """Apply minimum order value policy."""
        is_valid, message = PricingRules.validate_minimum_order_value(
            context["order_total"], context["customer_type"]
        )
        return {
            "valid": is_valid,
            "code": "MINIMUM_ORDER_CHECK",
            "message": message if not is_valid else "Order meets minimum value",
        }

    def _apply_discount_limit_policy(self, context: Dict[str, Any]) -> Dict[str, Any]:
        """Apply discount limit policy."""
        is_valid, message = PricingRules.validate_maximum_discount(
            context["discount_percentage"],
            context["customer_type"],
            context["order_total"],
        )
        return {
            "valid": is_valid,
            "code": "DISCOUNT_LIMIT_CHECK",
            "message": message if not is_valid else "Discount within limits",
        }

    def _apply_credit_limit_policy(self, context: Dict[str, Any]) -> Dict[str, Any]:
        """Apply credit limit policy."""
        is_valid, message = SalesRules.validate_credit_limit(
            context["customer_id"],
            context["order_total"],
            context["current_balance"],
            context["credit_limit"],
        )
        return {
            "valid": is_valid,
            "code": "CREDIT_LIMIT_CHECK",
            "message": message if not is_valid else "Credit limit validated",
        }

    def _apply_stock_availability_policy(
        self, context: Dict[str, Any]
    ) -> Dict[str, Any]:
        """Apply stock availability policy."""
        is_valid, message, restock_date = InventoryRules.validate_stock_availability(
            context["product_code"],
            context["requested_quantity"],
            context["available_stock"],
            context["lead_time_days"],
        )
        return {
            "valid": is_valid,
            "code": "STOCK_AVAILABILITY_CHECK",
            "message": message,
            "restock_date": restock_date.isoformat() if restock_date else None,
        }

    def _apply_shipping_restriction_policy(
        self, context: Dict[str, Any]
    ) -> Dict[str, Any]:
        """Apply shipping restriction policy."""
        is_valid, message = ShippingRules.validate_shipping_address(
            context["address"], context["shipping_method"]
        )
        return {
            "valid": is_valid,
            "code": "SHIPPING_RESTRICTION_CHECK",
            "message": message if not is_valid else "Shipping address validated",
        }


# Export the validation classes
__all__ = [
    "FinanceValidationRules",
    "SalesValidationRules",
    "InventoryValidationRules",
    "CustomerValidationRules",
]
