# src/database/repositories/compliance_repository.py
"""
Compliance repository for managing compliance-related database operations.
"""
import json
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional, Tuple, Union
from uuid import UUID

from sqlalchemy import Integer, and_, asc, delete, desc, func, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import joinedload, selectinload

from src.config.logging import get_logger
from src.core.exceptions import DatabaseError, ValidationError
from src.database.core.models import (
    ComplianceAuditLog,
    ComplianceDocument,
    ComplianceRecord,
    ComplianceReport,
    ComplianceRule,
    ComplianceStatus,
    ComplianceType,
    Customer,
    CustomerCompliance,
    Order,
    OrderCompliance,
    OrderItem,
    Product,
    ProductCompliance,
    Region,
    SeverityLevel,
)

logger = get_logger(__name__)


class ComplianceRepository:
    """
    Repository for managing compliance-related operations.
    Provides methods for checking, recording, and managing compliance across products, customers, and orders.
    """

    def __init__(self, session: AsyncSession):
        self.session = session

    # Compliance Rules Management
    async def create_compliance_rule(self, rule_data: Dict[str, Any]) -> ComplianceRule:
        """Create a new compliance rule"""
        try:
            # Validate required fields
            required_fields = [
                "rule_code",
                "name",
                "compliance_type",
                "region",
                "requirements",
                "applies_to",
            ]
            for field in required_fields:
                if field not in rule_data:
                    raise ValidationError(f"Missing required field: {field}")

            # Create rule
            rule = ComplianceRule(**rule_data)
            self.session.add(rule)
            await self.session.flush()

            # Log the creation
            await self.log_compliance_action(
                action_type="create_rule",
                entity_type="compliance_rule",
                entity_id=rule.id,
                performed_by=rule_data.get("created_by", "system"),
                description=f"Created compliance rule: {rule.name}",
            )

            logger.info(f"Created compliance rule: {rule.rule_code}")
            return rule

        except Exception as e:
            logger.error(f"Failed to create compliance rule: {e}")
            raise DatabaseError(f"Failed to create compliance rule: {e}")

    async def get_compliance_rule(self, rule_id: UUID) -> Optional[ComplianceRule]:
        """Get compliance rule by ID"""
        try:
            stmt = select(ComplianceRule).where(ComplianceRule.id == rule_id)
            result = await self.session.execute(stmt)
            return result.scalar_one_or_none()
        except Exception as e:
            logger.error(f"Failed to get compliance rule {rule_id}: {e}")
            return None

    async def get_compliance_rule_by_code(
        self, rule_code: str
    ) -> Optional[ComplianceRule]:
        """Get compliance rule by code"""
        try:
            stmt = select(ComplianceRule).where(ComplianceRule.rule_code == rule_code)
            result = await self.session.execute(stmt)
            return result.scalar_one_or_none()
        except Exception as e:
            logger.error(f"Failed to get compliance rule by code {rule_code}: {e}")
            return None

    async def update_compliance_rule(
        self, rule_id: UUID, updates: Dict[str, Any]
    ) -> bool:
        """Update compliance rule"""
        try:
            # Get current rule
            stmt = select(ComplianceRule).where(ComplianceRule.id == rule_id)
            result = await self.session.execute(stmt)
            rule = result.scalar_one_or_none()

            if not rule:
                raise ValidationError(f"Compliance rule {rule_id} not found")

            # Store previous state for audit
            previous_state = {
                "name": rule.name,
                "is_active": rule.is_active,
                "requirements": rule.requirements,
            }

            # Apply updates
            for key, value in updates.items():
                if hasattr(rule, key):
                    setattr(rule, key, value)

            rule.updated_at = datetime.now(timezone.utc)

            # Log the update
            await self.log_compliance_action(
                action_type="update_rule",
                entity_type="compliance_rule",
                entity_id=rule_id,
                performed_by=updates.get("updated_by", "system"),
                description=f"Updated compliance rule: {rule.name}",
                previous_state=previous_state,
                new_state={
                    "name": rule.name,
                    "is_active": rule.is_active,
                    "requirements": rule.requirements,
                },
            )

            logger.info(f"Updated compliance rule: {rule.rule_code}")
            return True

        except Exception as e:
            logger.error(f"Failed to update compliance rule {rule_id}: {e}")
            return False

    async def delete_compliance_rule(
        self, rule_id: UUID, deleted_by: str = "system"
    ) -> bool:
        """Delete compliance rule (soft delete)"""
        try:
            # Get rule first for audit logging
            stmt = select(ComplianceRule).where(ComplianceRule.id == rule_id)
            result = await self.session.execute(stmt)
            rule = result.scalar_one_or_none()

            if not rule:
                raise ValidationError(f"Compliance rule {rule_id} not found")

            # Soft delete by marking as inactive
            stmt = (
                update(ComplianceRule)
                .where(ComplianceRule.id == rule_id)
                .values(is_active=False, updated_at=datetime.now(timezone.utc))
            )
            await self.session.execute(stmt)

            # Log the deletion
            await self.log_compliance_action(
                action_type="delete_rule",
                entity_type="compliance_rule",
                entity_id=rule_id,
                performed_by=deleted_by,
                description=f"Deleted compliance rule: {rule.name}",
                previous_state={"is_active": True},
            )

            logger.info(f"Deleted compliance rule: {rule.rule_code}")
            return True

        except Exception as e:
            logger.error(f"Failed to delete compliance rule {rule_id}: {e}")
            return False

    async def list_compliance_rules(
        self,
        compliance_type: Optional[ComplianceType] = None,
        region: Optional[Region] = None,
        is_active: bool = True,
        page: int = 1,
        page_size: int = 20,
    ) -> Tuple[List[ComplianceRule], int]:
        """List compliance rules with filtering and pagination"""
        try:
            # Build query
            query = select(ComplianceRule)

            # Apply filters
            conditions = []
            if compliance_type:
                conditions.append(ComplianceRule.compliance_type == compliance_type)
            if region:
                conditions.append(ComplianceRule.region == region)
            if is_active is not None:
                conditions.append(ComplianceRule.is_active == is_active)

            if conditions:
                query = query.where(and_(*conditions))

            # Count total
            count_query = select(func.count()).select_from(ComplianceRule)
            if conditions:
                count_query = count_query.where(and_(*conditions))

            count_result = await self.session.execute(count_query)
            total = count_result.scalar()

            # Apply pagination
            offset = (page - 1) * page_size
            query = (
                query.order_by(desc(ComplianceRule.created_at))
                .offset(offset)
                .limit(page_size)
            )

            # Execute query
            result = await self.session.execute(query)
            rules = result.scalars().all()

            return list(rules), total

        except Exception as e:
            logger.error(f"Failed to list compliance rules: {e}")
            return [], 0

    # Compliance Records Management
    async def create_compliance_record(
        self, record_data: Dict[str, Any]
    ) -> ComplianceRecord:
        """Create a new compliance check record"""
        try:
            # Validate required fields
            required_fields = ["entity_type", "entity_id", "rule_id"]
            for field in required_fields:
                if field not in record_data:
                    raise ValidationError(f"Missing required field: {field}")

            # Generate record number
            if "record_number" not in record_data:
                timestamp = datetime.now(timezone.utc).strftime("%Y%m%d")
                # Get count for today
                count_query = select(func.count()).where(
                    ComplianceRecord.record_number.like(f"COMP-{timestamp}-%")
                )
                count_result = await self.session.execute(count_query)
                count = count_result.scalar() + 1
                record_data["record_number"] = f"COMP-{timestamp}-{count:04d}"

            # Create record
            record = ComplianceRecord(**record_data)
            self.session.add(record)
            await self.session.flush()

            # Log the creation
            await self.log_compliance_action(
                action_type="create_record",
                entity_type="compliance_record",
                entity_id=record.id,
                performed_by=record_data.get("performed_by", "system"),
                description=f"Created compliance record for {record.entity_type} {record.entity_id}",
            )

            logger.info(f"Created compliance record: {record.record_number}")
            return record

        except Exception as e:
            logger.error(f"Failed to create compliance record: {e}")
            raise DatabaseError(f"Failed to create compliance record: {e}")

    async def update_compliance_record(
        self, record_id: UUID, updates: Dict[str, Any]
    ) -> bool:
        """Update compliance record"""
        try:
            # Get current record
            stmt = select(ComplianceRecord).where(ComplianceRecord.id == record_id)
            result = await self.session.execute(stmt)
            record = result.scalar_one_or_none()

            if not record:
                raise ValidationError(f"Compliance record {record_id} not found")

            # Store previous state for audit
            previous_state = {
                "status": record.status.value if record.status else None,
                "is_compliant": record.is_compliant,
                "violations_found": record.violations_found,
            }

            # Apply updates
            for key, value in updates.items():
                if hasattr(record, key):
                    setattr(record, key, value)

            record.updated_at = datetime.now(timezone.utc)

            # Log the update
            await self.log_compliance_action(
                action_type="update_record",
                entity_type="compliance_record",
                entity_id=record_id,
                performed_by=updates.get("updated_by", "system"),
                description=f"Updated compliance record: {record.record_number}",
                previous_state=previous_state,
                new_state={
                    "status": record.status.value if record.status else None,
                    "is_compliant": record.is_compliant,
                    "violations_found": record.violations_found,
                },
            )

            logger.info(f"Updated compliance record: {record.record_number}")
            return True

        except Exception as e:
            logger.error(f"Failed to update compliance record {record_id}: {e}")
            return False

    async def get_compliance_record(
        self, record_id: UUID
    ) -> Optional[ComplianceRecord]:
        """Get compliance record by ID"""
        try:
            stmt = select(ComplianceRecord).where(ComplianceRecord.id == record_id)
            result = await self.session.execute(stmt)
            return result.scalar_one_or_none()
        except Exception as e:
            logger.error(f"Failed to get compliance record {record_id}: {e}")
            return None

    async def get_entity_compliance_records(
        self,
        entity_type: str,
        entity_id: UUID,
        status: Optional[ComplianceStatus] = None,
    ) -> List[ComplianceRecord]:
        """Get compliance records for an entity"""
        try:
            query = select(ComplianceRecord).where(
                and_(
                    ComplianceRecord.entity_type == entity_type,
                    ComplianceRecord.entity_id == entity_id,
                )
            )

            if status:
                query = query.where(ComplianceRecord.status == status)

            query = query.order_by(desc(ComplianceRecord.check_date))

            result = await self.session.execute(query)
            return list(result.scalars().all())

        except Exception as e:
            logger.error(
                f"Failed to get compliance records for {entity_type} {entity_id}: {e}"
            )
            return []

    # Product Compliance
    async def get_product_compliance(
        self, product_id: UUID
    ) -> Optional[ProductCompliance]:
        """Get product compliance information"""
        try:
            stmt = select(ProductCompliance).where(
                ProductCompliance.product_id == product_id
            )
            result = await self.session.execute(stmt)
            return result.scalar_one_or_none()
        except Exception as e:
            logger.error(f"Failed to get product compliance for {product_id}: {e}")
            return None

    async def update_product_compliance(
        self, product_id: UUID, updates: Dict[str, Any]
    ) -> bool:
        """Update product compliance information"""
        try:
            # Get current compliance
            stmt = select(ProductCompliance).where(
                ProductCompliance.product_id == product_id
            )
            result = await self.session.execute(stmt)
            product_compliance = result.scalar_one_or_none()

            if not product_compliance:
                # Create if doesn't exist
                product_compliance = ProductCompliance(product_id=product_id, **updates)
                self.session.add(product_compliance)
            else:
                # Update existing
                for key, value in updates.items():
                    if hasattr(product_compliance, key):
                        setattr(product_compliance, key, value)
                product_compliance.updated_at = datetime.now(timezone.utc)

            await self.session.flush()

            # Log the update
            await self.log_compliance_action(
                action_type="update_product_compliance",
                entity_type="product",
                entity_id=product_id,
                performed_by=updates.get("updated_by", "system"),
                description=f"Updated product compliance for product {product_id}",
            )

            logger.info(f"Updated product compliance for product {product_id}")
            return True

        except Exception as e:
            logger.error(f"Failed to update product compliance for {product_id}: {e}")
            return False

    # Customer Compliance
    async def get_customer_compliance(
        self, customer_id: UUID
    ) -> Optional[CustomerCompliance]:
        """Get customer compliance information"""
        try:
            stmt = select(CustomerCompliance).where(
                CustomerCompliance.customer_id == customer_id
            )
            result = await self.session.execute(stmt)
            return result.scalar_one_or_none()
        except Exception as e:
            logger.error(f"Failed to get customer compliance for {customer_id}: {e}")
            return None

    async def update_customer_compliance(
        self, customer_id: UUID, updates: Dict[str, Any]
    ) -> bool:
        """Update customer compliance information"""
        try:
            # Get current compliance
            stmt = select(CustomerCompliance).where(
                CustomerCompliance.customer_id == customer_id
            )
            result = await self.session.execute(stmt)
            customer_compliance = result.scalar_one_or_none()

            if not customer_compliance:
                # Create if doesn't exist
                customer_compliance = CustomerCompliance(
                    customer_id=customer_id, **updates
                )
                self.session.add(customer_compliance)
            else:
                # Update existing
                for key, value in updates.items():
                    if hasattr(customer_compliance, key):
                        setattr(customer_compliance, key, value)
                customer_compliance.updated_at = datetime.now(timezone.utc)

            await self.session.flush()

            # Log the update
            await self.log_compliance_action(
                action_type="update_customer_compliance",
                entity_type="customer",
                entity_id=customer_id,
                performed_by=updates.get("updated_by", "system"),
                description=f"Updated customer compliance for customer {customer_id}",
            )

            logger.info(f"Updated customer compliance for customer {customer_id}")
            return True

        except Exception as e:
            logger.error(f"Failed to update customer compliance for {customer_id}: {e}")
            return False

    # Order Compliance
    async def get_order_compliance(self, order_id: UUID) -> Optional[OrderCompliance]:
        """Get order compliance information"""
        try:
            stmt = select(OrderCompliance).where(OrderCompliance.order_id == order_id)
            result = await self.session.execute(stmt)
            return result.scalar_one_or_none()
        except Exception as e:
            logger.error(f"Failed to get order compliance for {order_id}: {e}")
            return None

    async def update_order_compliance(
        self, order_id: UUID, updates: Dict[str, Any]
    ) -> bool:
        """Update order compliance information"""
        try:
            # Get current compliance
            stmt = select(OrderCompliance).where(OrderCompliance.order_id == order_id)
            result = await self.session.execute(stmt)
            order_compliance = result.scalar_one_or_none()

            if not order_compliance:
                # Create if doesn't exist
                order_compliance = OrderCompliance(order_id=order_id, **updates)
                self.session.add(order_compliance)
            else:
                # Update existing
                for key, value in updates.items():
                    if hasattr(order_compliance, key):
                        setattr(order_compliance, key, value)
                order_compliance.updated_at = datetime.now(timezone.utc)

            await self.session.flush()

            # Log the update
            await self.log_compliance_action(
                action_type="update_order_compliance",
                entity_type="order",
                entity_id=order_id,
                performed_by=updates.get("updated_by", "system"),
                description=f"Updated order compliance for order {order_id}",
            )

            logger.info(f"Updated order compliance for order {order_id}")
            return True

        except Exception as e:
            logger.error(f"Failed to update order compliance for {order_id}: {e}")
            return False

    # Compliance Checking
    async def check_product_compliance(
        self, product_id: UUID, destination_country: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        Check product compliance for a specific destination.

        Args:
            product_id: UUID of the product to check
            destination_country: Optional destination country for region-specific rules

        Returns:
            Dict containing compliance check results including:
                - product_id: Product UUID
                - product_name: Product name
                - product_sku: Product SKU
                - destination_country: Destination country checked
                - all_compliant: Boolean indicating if all checks passed
                - compliance_score: Percentage of checks passed
                - violations: List of all violations found
                - checks: Detailed results for each rule checked
                - record_id: UUID of created compliance record
                - record_number: Human-readable record number
                - checked_at: Timestamp of check

        Raises:
            ValidationError: If product not found
            DatabaseError: If compliance check fails
        """
        try:
            # Get product with compliance data
            stmt = (
                select(Product)
                .options(selectinload(Product.product_compliance))
                .where(Product.id == product_id)
            )
            result = await self.session.execute(stmt)
            product = result.scalar_one_or_none()

            if not product:
                raise ValidationError(f"Product {product_id} not found")

            logger.info(
                f"Starting compliance check for product {product.sku} "
                f"(destination: {destination_country or 'general'})"
            )

            # Get applicable compliance rules
            query = select(ComplianceRule).where(
                and_(
                    ComplianceRule.is_active == True,
                    ComplianceRule.applies_to.contains(["product"]),
                )
            )

            # Apply destination country filter
            if destination_country:
                # Check for country-specific rules or global rules
                query = query.where(
                    or_(
                        ComplianceRule.country == destination_country,
                        ComplianceRule.country.is_(None),
                        ComplianceRule.region.in_(
                            self._get_regions_for_country(destination_country)
                        ),
                    )
                )

            # Order by severity (critical first) and then by name
            query = query.order_by(
                desc(ComplianceRule.severity), asc(ComplianceRule.name)
            )

            result = await self.session.execute(query)
            rules = list(result.scalars().all())

            if not rules:
                logger.warning(
                    f"No applicable compliance rules found for product {product.sku}"
                )
                # Still create a record showing no rules were applicable
                record_data = {
                    "entity_type": "product",
                    "entity_id": product_id,
                    "rule_id": None,
                    "performed_by": "system",
                    "status": ComplianceStatus.APPROVED,
                    "is_compliant": True,
                    "violations_found": [],
                    "notes": f"No compliance rules applicable for destination: {destination_country or 'general'}",
                }
                record = await self.create_compliance_record(record_data)

                return {
                    "product_id": product_id,
                    "product_name": product.name,
                    "product_sku": product.sku,
                    "destination_country": destination_country,
                    "all_compliant": True,
                    "compliance_score": 100.0,
                    "violations": [],
                    "checks": [],
                    "record_id": record.id,
                    "record_number": record.record_number,
                    "checked_at": datetime.now(timezone.utc).isoformat(),
                    "rules_checked": 0,
                    "message": "No applicable compliance rules found",
                }

            # Check product against each rule
            checks = []
            all_compliant = True
            violations = []
            critical_violations = []
            warning_violations = []
            info_violations = []

            for rule in rules:
                check_result = await self._check_product_against_rule(product, rule)
                checks.append(check_result)

                if not check_result["is_compliant"]:
                    all_compliant = False
                    violations.extend(check_result["violations"])

                    # Categorize violations by severity
                    if check_result["severity"] == SeverityLevel.CRITICAL.value:
                        critical_violations.extend(check_result["violations"])
                    elif check_result["severity"] == SeverityLevel.HIGH.value:
                        critical_violations.extend(check_result["violations"])
                    elif check_result["severity"] == SeverityLevel.MEDIUM.value:
                        warning_violations.extend(check_result["violations"])
                    else:
                        info_violations.extend(check_result["violations"])

            # Calculate compliance score
            compliant_checks = sum(1 for check in checks if check["is_compliant"])
            compliance_score = (
                (compliant_checks / len(checks) * 100) if checks else 100.0
            )

            # Determine overall status based on violations
            if critical_violations:
                status = ComplianceStatus.REJECTED
            elif warning_violations:
                status = ComplianceStatus.NEEDS_REVIEW
            elif not all_compliant:
                status = ComplianceStatus.NEEDS_REVIEW
            else:
                status = ComplianceStatus.APPROVED

            # Create comprehensive compliance record
            record_data = {
                "entity_type": "product",
                "entity_id": product_id,
                "rule_id": None,  # Multi-rule check
                "performed_by": "system",
                "status": status,
                "is_compliant": all_compliant,
                "violations_found": violations,
                "notes": (
                    f"Compliance check for destination: {destination_country or 'general'}. "
                    f"Checked {len(rules)} rules. "
                    f"Score: {compliance_score:.1f}%. "
                    f"Critical violations: {len(critical_violations)}, "
                    f"Warnings: {len(warning_violations)}, "
                    f"Info: {len(info_violations)}"
                ),
            }

            record = await self.create_compliance_record(record_data)

            # Update product compliance record if exists
            await self._update_product_compliance_summary(
                product_id, all_compliant, compliance_score, violations
            )

            result_data = {
                "product_id": product_id,
                "product_name": product.name,
                "product_sku": product.sku,
                "destination_country": destination_country,
                "all_compliant": all_compliant,
                "compliance_score": round(compliance_score, 2),
                "violations": violations,
                "critical_violations": critical_violations,
                "warning_violations": warning_violations,
                "info_violations": info_violations,
                "checks": checks,
                "record_id": record.id,
                "record_number": record.record_number,
                "checked_at": datetime.now(timezone.utc).isoformat(),
                "status": status.value,
                "rules_checked": len(rules),
                "rules_passed": compliant_checks,
                "rules_failed": len(rules) - compliant_checks,
            }

            logger.info(
                f"Completed compliance check for product {product.sku}: "
                f"{compliance_score:.1f}% compliant, {len(violations)} violations"
            )

            return result_data

        except ValidationError:
            raise
        except Exception as e:
            logger.error(f"Failed to check product compliance for {product_id}: {e}")
            raise DatabaseError(f"Failed to check product compliance: {e}")

    def _get_regions_for_country(self, country: str) -> List[Region]:
        """Map country to applicable regions"""
        # Simple mapping - in production this would be more comprehensive
        country_region_map = {
            "Germany": [Region.EU, Region.EUROPE],
            "France": [Region.EU, Region.EUROPE],
            "UK": [Region.EUROPE],
            "United States": [Region.NORTH_AMERICA],
            "Canada": [Region.NORTH_AMERICA],
            "China": [Region.ASIA],
            "Japan": [Region.ASIA],
            "Australia": [Region.OCEANIA],
        }
        return country_region_map.get(country, [])

    async def _update_product_compliance_summary(
        self,
        product_id: UUID,
        is_compliant: bool,
        compliance_score: float,
        violations: List[str],
    ):
        """Update product compliance summary with latest check results"""
        try:
            # Get or create product compliance record
            stmt = select(ProductCompliance).where(
                ProductCompliance.product_id == product_id
            )
            result = await self.session.execute(stmt)
            product_compliance = result.scalar_one_or_none()

            update_data = {
                "last_compliance_check": datetime.now(timezone.utc),
                "is_compliant": is_compliant,
                "compliance_score": compliance_score,
                "active_violations": violations if not is_compliant else [],
            }

            if product_compliance:
                for key, value in update_data.items():
                    if hasattr(product_compliance, key):
                        setattr(product_compliance, key, value)
                product_compliance.updated_at = datetime.now(timezone.utc)
            else:
                product_compliance = ProductCompliance(
                    product_id=product_id, **update_data
                )
                self.session.add(product_compliance)

            await self.session.flush()

        except Exception as e:
            logger.warning(
                f"Failed to update product compliance summary for {product_id}: {e}"
            )
            # Don't raise - this is a supplementary update

    async def _check_product_against_rule(
        self, product: Product, rule: ComplianceRule
    ) -> Dict[str, Any]:
        """Check product against a specific compliance rule"""
        violations = []

        try:
            # Get product compliance record for detailed checks
            product_compliance = await self.get_product_compliance(product.id)

            # Check based on compliance type
            if rule.compliance_type == ComplianceType.REGULATORY:
                violations.extend(
                    await self._check_regulatory_compliance(
                        product, product_compliance, rule
                    )
                )

            elif rule.compliance_type == ComplianceType.ENVIRONMENTAL:
                violations.extend(
                    await self._check_environmental_compliance(
                        product, product_compliance, rule
                    )
                )

            elif rule.compliance_type == ComplianceType.SAFETY:
                violations.extend(
                    await self._check_safety_compliance(
                        product, product_compliance, rule
                    )
                )

            elif rule.compliance_type == ComplianceType.QUALITY:
                violations.extend(
                    await self._check_quality_compliance(
                        product, product_compliance, rule
                    )
                )

            elif rule.compliance_type == ComplianceType.EXPORT:
                violations.extend(
                    await self._check_export_compliance(
                        product, product_compliance, rule
                    )
                )

            elif rule.compliance_type == ComplianceType.TAX:
                violations.extend(
                    await self._check_tax_compliance(product, product_compliance, rule)
                )

            elif rule.compliance_type == ComplianceType.DATA_PRIVACY:
                violations.extend(
                    await self._check_data_privacy_compliance(
                        product, product_compliance, rule
                    )
                )

            elif rule.compliance_type == ComplianceType.LABOR:
                violations.extend(
                    await self._check_labor_compliance(
                        product, product_compliance, rule
                    )
                )

            # Check custom requirements
            if rule.requirements.get("custom_checks"):
                violations.extend(
                    await self._check_custom_requirements(
                        product, product_compliance, rule
                    )
                )

            is_compliant = len(violations) == 0

            return {
                "rule_id": rule.id,
                "rule_name": rule.name,
                "rule_code": rule.rule_code,
                "compliance_type": rule.compliance_type.value,
                "is_compliant": is_compliant,
                "violations": violations,
                "severity": rule.severity.value,
                "checked_at": datetime.now(timezone.utc).isoformat(),
            }

        except Exception as e:
            logger.error(
                f"Error checking product {product.id} against rule {rule.id}: {e}"
            )
            return {
                "rule_id": rule.id,
                "rule_name": rule.name,
                "rule_code": rule.rule_code,
                "compliance_type": rule.compliance_type.value,
                "is_compliant": False,
                "violations": [f"Check failed: {str(e)}"],
                "severity": rule.severity.value,
                "checked_at": datetime.now(timezone.utc).isoformat(),
            }

    async def _check_regulatory_compliance(
        self,
        product: Product,
        product_compliance: Optional[ProductCompliance],
        rule: ComplianceRule,
    ) -> List[str]:
        """Check regulatory compliance requirements"""
        violations = []
        reqs = rule.requirements

        # Check required certifications
        if reqs.get("required_certifications"):
            required_certs = reqs["required_certifications"]
            product_certs = product.compliance_certifications or []

            for cert in required_certs:
                if cert not in product_certs:
                    violations.append(f"Missing required certification: {cert}")

        # Check registration requirements
        if reqs.get("requires_registration") and product_compliance:
            if not product_compliance.regulatory_registrations:
                violations.append("Product registration required but not found")

        # Check approval requirements
        if reqs.get("requires_approval") and product_compliance:
            if not product_compliance.regulatory_approvals:
                violations.append("Regulatory approval required but not found")

        # Check labeling requirements
        if reqs.get("labeling_requirements"):
            label_reqs = reqs["labeling_requirements"]
            if product_compliance and product_compliance.labeling_compliance:
                for req in label_reqs:
                    if req not in product_compliance.labeling_compliance:
                        violations.append(f"Missing labeling requirement: {req}")
            else:
                violations.append("Product labeling compliance information not found")

        return violations

    async def _check_environmental_compliance(
        self,
        product: Product,
        product_compliance: Optional[ProductCompliance],
        rule: ComplianceRule,
    ) -> List[str]:
        """Check environmental compliance requirements"""
        violations = []
        reqs = rule.requirements

        # Check recycled content
        if reqs.get("minimum_recycled_content"):
            min_content = reqs["minimum_recycled_content"]
            if product_compliance and hasattr(
                product_compliance, "recycled_content_percentage"
            ):
                if (product_compliance.recycled_content_percentage or 0) < min_content:
                    violations.append(
                        f"Recycled content {product_compliance.recycled_content_percentage}% "
                        f"below minimum {min_content}%"
                    )
            else:
                violations.append("Recycled content information not available")

        # Check emissions compliance
        if reqs.get("maximum_carbon_footprint"):
            max_footprint = reqs["maximum_carbon_footprint"]
            if product_compliance and hasattr(product_compliance, "carbon_footprint"):
                if (
                    product_compliance.carbon_footprint or float("inf")
                ) > max_footprint:
                    violations.append(
                        f"Carbon footprint exceeds maximum of {max_footprint}"
                    )
            else:
                violations.append("Carbon footprint data not available")

        # Check hazardous materials
        if reqs.get("prohibited_materials"):
            prohibited = reqs["prohibited_materials"]
            if product_compliance and hasattr(
                product_compliance, "material_composition"
            ):
                materials = product_compliance.material_composition or {}
                for material in prohibited:
                    if material in materials:
                        violations.append(f"Contains prohibited material: {material}")

        # Check eco-certifications
        if reqs.get("requires_eco_certification"):
            eco_certs = ["ISO 14001", "Green Seal", "Energy Star"]
            product_certs = product.compliance_certifications or []
            if not any(cert in product_certs for cert in eco_certs):
                violations.append("Environmental certification required")

        return violations

    async def _check_safety_compliance(
        self,
        product: Product,
        product_compliance: Optional[ProductCompliance],
        rule: ComplianceRule,
    ) -> List[str]:
        """Check safety compliance requirements"""
        violations = []
        reqs = rule.requirements

        # Check safety data sheet
        if reqs.get("requires_sds"):
            if product_compliance and hasattr(
                product_compliance, "safety_data_sheet_url"
            ):
                if not product_compliance.safety_data_sheet_url:
                    violations.append(
                        "Safety Data Sheet (SDS) required but not provided"
                    )
            else:
                violations.append("Safety Data Sheet (SDS) information not available")

        # Check safety certifications
        if reqs.get("required_safety_certifications"):
            required = reqs["required_safety_certifications"]
            product_certs = product.compliance_certifications or []
            for cert in required:
                if cert not in product_certs:
                    violations.append(f"Missing safety certification: {cert}")

        # Check hazard classifications
        if reqs.get("maximum_hazard_level"):
            max_level = reqs["maximum_hazard_level"]
            if product_compliance and hasattr(
                product_compliance, "hazard_classification"
            ):
                if (
                    product_compliance.hazard_classification
                    and product_compliance.hazard_classification > max_level
                ):
                    violations.append(f"Hazard level exceeds maximum of {max_level}")

        # Check testing requirements
        if reqs.get("requires_safety_testing"):
            if product_compliance and hasattr(product_compliance, "safety_test_date"):
                if not product_compliance.safety_test_date:
                    violations.append("Safety testing required but not completed")
                else:
                    # Check if testing is current (within last year)
                    test_date = product_compliance.safety_test_date
                    if (datetime.now(timezone.utc) - test_date).days > 365:
                        violations.append("Safety testing is outdated (> 1 year old)")
            else:
                violations.append("Safety testing information not available")

        return violations

    async def _check_quality_compliance(
        self,
        product: Product,
        product_compliance: Optional[ProductCompliance],
        rule: ComplianceRule,
    ) -> List[str]:
        """Check quality compliance requirements"""
        violations = []
        reqs = rule.requirements

        # Check quality certifications
        if reqs.get("required_quality_certifications"):
            required = reqs["required_quality_certifications"]
            product_certs = product.compliance_certifications or []
            for cert in required:
                if cert not in product_certs:
                    violations.append(f"Missing quality certification: {cert}")

        # Check quality standards
        if reqs.get("quality_standards"):
            standards = reqs["quality_standards"]
            if product_compliance and hasattr(
                product_compliance, "quality_standards_met"
            ):
                met_standards = product_compliance.quality_standards_met or []
                for standard in standards:
                    if standard not in met_standards:
                        violations.append(f"Does not meet quality standard: {standard}")
            else:
                violations.append("Quality standards information not available")

        return violations

    async def _check_export_compliance(
        self,
        product: Product,
        product_compliance: Optional[ProductCompliance],
        rule: ComplianceRule,
    ) -> List[str]:
        """Check export compliance requirements"""
        violations = []
        reqs = rule.requirements

        # Check export license requirements
        if reqs.get("requires_export_license"):
            if product_compliance and hasattr(
                product_compliance, "export_license_required"
            ):
                if (
                    product_compliance.export_license_required
                    and not product_compliance.export_license_number
                ):
                    violations.append("Export license required but not provided")

        # Check country restrictions
        if reqs.get("restricted_countries"):
            restricted = reqs["restricted_countries"]
            if product_compliance and hasattr(
                product_compliance, "export_restrictions"
            ):
                restrictions = product_compliance.export_restrictions or []
                for country in restricted:
                    if country not in restrictions:
                        violations.append(
                            f"Export to {country} requires additional documentation"
                        )

        # Check harmonized code
        if reqs.get("requires_hs_code"):
            if not product.hs_code:
                violations.append("Harmonized System (HS) code required for export")

        return violations

    async def _check_tax_compliance(
        self,
        product: Product,
        product_compliance: Optional[ProductCompliance],
        rule: ComplianceRule,
    ) -> List[str]:
        """Check tax compliance requirements"""
        violations = []
        reqs = rule.requirements

        # Check tax classification
        if reqs.get("requires_tax_classification"):
            if product_compliance and hasattr(product_compliance, "tax_classification"):
                if not product_compliance.tax_classification:
                    violations.append("Tax classification required")

        # Check VAT compliance
        if reqs.get("vat_rate_validation"):
            if not product.vat_rate:
                violations.append("VAT rate not specified")

        return violations

    async def _check_data_privacy_compliance(
        self,
        product: Product,
        product_compliance: Optional[ProductCompliance],
        rule: ComplianceRule,
    ) -> List[str]:
        """Check data privacy compliance requirements"""
        violations = []
        reqs = rule.requirements

        # Check GDPR compliance for products that collect data
        if reqs.get("requires_gdpr_compliance"):
            if product_compliance and hasattr(
                product_compliance, "collects_personal_data"
            ):
                if (
                    product_compliance.collects_personal_data
                    and not product_compliance.gdpr_compliant
                ):
                    violations.append("GDPR compliance required for data collection")

        return violations

    async def _check_labor_compliance(
        self,
        product: Product,
        product_compliance: Optional[ProductCompliance],
        rule: ComplianceRule,
    ) -> List[str]:
        """Check labor compliance requirements"""
        violations = []
        reqs = rule.requirements

        # Check fair labor certifications
        if reqs.get("requires_fair_labor_certification"):
            fair_labor_certs = ["Fair Trade", "SA8000", "BSCI"]
            product_certs = product.compliance_certifications or []
            if not any(cert in product_certs for cert in fair_labor_certs):
                violations.append("Fair labor certification required")

        return violations

    async def _check_custom_requirements(
        self,
        product: Product,
        product_compliance: Optional[ProductCompliance],
        rule: ComplianceRule,
    ) -> List[str]:
        """Check custom compliance requirements"""
        violations = []
        custom_checks = rule.requirements.get("custom_checks", [])

        for check in custom_checks:
            check_type = check.get("type")
            check_value = check.get("value")

            if check_type == "attribute_required" and check_value:
                if not hasattr(product, check_value) or not getattr(
                    product, check_value
                ):
                    violations.append(f"Required attribute missing: {check_value}")

            elif check_type == "certification_group":
                cert_group = check.get("certifications", [])
                product_certs = product.compliance_certifications or []
                if not any(cert in product_certs for cert in cert_group):
                    violations.append(
                        f"At least one certification required from group: {', '.join(cert_group)}"
                    )

        return violations

    async def check_order_compliance(self, order_id: UUID) -> Dict[str, Any]:
        """Check order compliance"""
        try:
            # Get order with customer and items
            stmt = (
                select(Order)
                .options(
                    joinedload(Order.customer),
                    joinedload(Order.items).joinedload(OrderItem.product),
                )
                .where(Order.id == order_id)
            )
            result = await self.session.execute(stmt)
            order = result.scalar_one_or_none()

            if not order:
                raise ValidationError(f"Order {order_id} not found")

            # Get applicable rules
            query = select(ComplianceRule).where(
                and_(
                    ComplianceRule.is_active == True,
                    or_(
                        ComplianceRule.applies_to.contains(["order"]),
                        ComplianceRule.applies_to.contains(["customer"]),
                    ),
                )
            )

            result = await self.session.execute(query)
            rules = list(result.scalars().all())

            # Check each rule
            checks = []
            all_compliant = True
            violations = []

            for rule in rules:
                if "order" in rule.applies_to:
                    check_result = await self._check_order_against_rule(order, rule)
                elif "customer" in rule.applies_to:
                    check_result = await self._check_customer_against_rule(
                        order.customer, rule
                    )
                else:
                    continue

                checks.append(check_result)

                if not check_result["is_compliant"]:
                    all_compliant = False
                    violations.extend(check_result["violations"])

            # Create compliance record
            record_data = {
                "entity_type": "order",
                "entity_id": order_id,
                "rule_id": None,
                "performed_by": "system",
                "status": (
                    ComplianceStatus.APPROVED
                    if all_compliant
                    else ComplianceStatus.REJECTED
                ),
                "is_compliant": all_compliant,
                "violations_found": violations,
                "notes": "Order compliance check",
            }

            record = await self.create_compliance_record(record_data)

            return {
                "order_id": order_id,
                "order_number": order.order_number,
                "customer_id": order.customer_id,
                "all_compliant": all_compliant,
                "violations": violations,
                "checks": checks,
                "record_id": record.id,
                "record_number": record.record_number,
            }

        except Exception as e:
            logger.error(f"Failed to check order compliance for {order_id}: {e}")
            raise DatabaseError(f"Failed to check order compliance: {e}")

    async def _check_order_against_rule(
        self, order: Order, rule: ComplianceRule
    ) -> Dict[str, Any]:
        """Check order against a specific compliance rule"""
        violations = []

        if rule.compliance_type == ComplianceType.EXPORT:
            if rule.requirements.get("requires_export_declaration", False):
                if not order.export_documentation_required:
                    violations.append("Export declaration required but not flagged")

        elif rule.compliance_type == ComplianceType.TAX:
            if order.customer.requires_vat and not order.customer.vat_number:
                violations.append("VAT number required for customer")

        is_compliant = len(violations) == 0

        return {
            "rule_id": rule.id,
            "rule_name": rule.name,
            "compliance_type": rule.compliance_type.value,
            "is_compliant": is_compliant,
            "violations": violations,
            "severity": rule.severity.value,
        }

    async def _check_customer_against_rule(
        self, customer: Customer, rule: ComplianceRule
    ) -> Dict[str, Any]:
        """Check customer against a specific compliance rule"""
        violations = []

        if rule.compliance_type == ComplianceType.EXPORT:
            if rule.requirements.get("requires_export_license", False):
                if (
                    customer.export_license_required
                    and not customer.export_license_number
                ):
                    violations.append("Export license required for customer")

        elif rule.compliance_type == ComplianceType.DATA_PRIVACY:
            if rule.requirements.get("requires_gdpr_compliance", False):
                if (
                    customer.country in ["Germany", "France", "UK"]
                    and not customer.gdpr_compliant
                ):
                    violations.append("GDPR compliance required for customer")

        is_compliant = len(violations) == 0

        return {
            "rule_id": rule.id,
            "rule_name": rule.name,
            "compliance_type": rule.compliance_type.value,
            "is_compliant": is_compliant,
            "violations": violations,
            "severity": rule.severity.value,
        }

    # Compliance Audit Logging
    async def log_compliance_action(
        self,
        action_type: str,
        entity_type: str,
        entity_id: UUID,
        performed_by: str,
        description: str,
        previous_state: Optional[Dict[str, Any]] = None,
        new_state: Optional[Dict[str, Any]] = None,
        ip_address: Optional[str] = None,
        user_agent: Optional[str] = None,
    ):
        """Log a compliance action"""
        try:
            changes = None
            if previous_state and new_state:
                changes = {}
                for key in set(previous_state.keys()) | set(new_state.keys()):
                    if key in previous_state and key in new_state:
                        if previous_state[key] != new_state[key]:
                            changes[key] = {
                                "from": previous_state[key],
                                "to": new_state[key],
                            }
                    elif key in previous_state:
                        changes[key] = {"from": previous_state[key], "to": None}
                    elif key in new_state:
                        changes[key] = {"from": None, "to": new_state[key]}

            audit_log = ComplianceAuditLog(
                action_type=action_type,
                entity_type=entity_type,
                entity_id=entity_id,
                performed_by=performed_by,
                description=description,
                previous_state=previous_state,
                new_state=new_state,
                changes=changes,
                ip_address=ip_address,
                user_agent=user_agent,
            )

            self.session.add(audit_log)
            await self.session.flush()

        except Exception as e:
            logger.error(f"Failed to log compliance action: {e}")
            # Don't raise - audit logging shouldn't break main operations

    async def get_compliance_audit_logs(
        self,
        entity_type: Optional[str] = None,
        entity_id: Optional[UUID] = None,
        action_type: Optional[str] = None,
        start_date: Optional[datetime] = None,
        end_date: Optional[datetime] = None,
        page: int = 1,
        page_size: int = 50,
    ) -> Tuple[List[ComplianceAuditLog], int]:
        """Get compliance audit logs with filtering"""
        try:
            query = select(ComplianceAuditLog)

            conditions = []
            if entity_type:
                conditions.append(ComplianceAuditLog.entity_type == entity_type)
            if entity_id:
                conditions.append(ComplianceAuditLog.entity_id == entity_id)
            if action_type:
                conditions.append(ComplianceAuditLog.action_type == action_type)
            if start_date:
                conditions.append(ComplianceAuditLog.timestamp >= start_date)
            if end_date:
                conditions.append(ComplianceAuditLog.timestamp <= end_date)

            if conditions:
                query = query.where(and_(*conditions))

            # Count total
            count_query = select(func.count()).select_from(ComplianceAuditLog)
            if conditions:
                count_query = count_query.where(and_(*conditions))

            count_result = await self.session.execute(count_query)
            total = count_result.scalar()

            # Apply pagination
            offset = (page - 1) * page_size
            query = (
                query.order_by(desc(ComplianceAuditLog.timestamp))
                .offset(offset)
                .limit(page_size)
            )

            result = await self.session.execute(query)
            logs = list(result.scalars().all())

            return logs, total

        except Exception as e:
            logger.error(f"Failed to get compliance audit logs: {e}")
            return [], 0

    # Compliance Documents
    async def create_compliance_document(
        self, document_data: Dict[str, Any]
    ) -> ComplianceDocument:
        """Create a compliance document record"""
        try:
            # Generate document number if not provided
            if "document_number" not in document_data:
                timestamp = datetime.now(timezone.utc).strftime("%Y%m%d")
                count_query = select(func.count()).where(
                    ComplianceDocument.document_number.like(f"DOC-{timestamp}-%")
                )
                count_result = await self.session.execute(count_query)
                count = count_result.scalar() + 1
                document_data["document_number"] = f"DOC-{timestamp}-{count:04d}"

            document = ComplianceDocument(**document_data)
            self.session.add(document)
            await self.session.flush()

            logger.info(f"Created compliance document: {document.document_number}")
            return document

        except Exception as e:
            logger.error(f"Failed to create compliance document: {e}")
            raise DatabaseError(f"Failed to create compliance document: {e}")

    async def get_compliance_document(
        self, document_id: UUID
    ) -> Optional[ComplianceDocument]:
        """Get compliance document by ID"""
        try:
            stmt = select(ComplianceDocument).where(
                ComplianceDocument.id == document_id
            )
            result = await self.session.execute(stmt)
            return result.scalar_one_or_none()
        except Exception as e:
            logger.error(f"Failed to get compliance document {document_id}: {e}")
            return None

    async def get_entity_documents(
        self, entity_type: str, entity_id: UUID, document_type: Optional[str] = None
    ) -> List[ComplianceDocument]:
        """Get documents for an entity"""
        try:
            query = select(ComplianceDocument).where(
                and_(
                    ComplianceDocument.entity_type == entity_type,
                    ComplianceDocument.entity_id == entity_id,
                )
            )

            if document_type:
                query = query.where(ComplianceDocument.document_type == document_type)

            query = query.order_by(desc(ComplianceDocument.created_at))

            result = await self.session.execute(query)
            return list(result.scalars().all())

        except Exception as e:
            logger.error(f"Failed to get documents for {entity_type} {entity_id}: {e}")
            return []

    # Compliance Statistics and Reporting
    async def get_compliance_stats(
        self, start_date: Optional[datetime] = None, end_date: Optional[datetime] = None
    ) -> Dict[str, Any]:
        """Get compliance statistics"""
        try:
            stats = {}

            # Overall compliance rate
            query = select(
                func.count(),
                func.sum(func.cast(ComplianceRecord.is_compliant, Integer)),
            ).select_from(ComplianceRecord)

            if start_date:
                query = query.where(ComplianceRecord.check_date >= start_date)
            if end_date:
                query = query.where(ComplianceRecord.check_date <= end_date)

            result = await self.session.execute(query)
            total, compliant = result.first()

            stats["total_checks"] = total or 0
            stats["compliant_checks"] = compliant or 0
            stats["compliance_rate"] = (compliant / total * 100) if total else 0

            # By entity type
            entity_query = select(
                ComplianceRecord.entity_type,
                func.count(),
                func.sum(func.cast(ComplianceRecord.is_compliant, Integer)),
            ).group_by(ComplianceRecord.entity_type)

            if start_date:
                entity_query = entity_query.where(
                    ComplianceRecord.check_date >= start_date
                )
            if end_date:
                entity_query = entity_query.where(
                    ComplianceRecord.check_date <= end_date
                )

            entity_result = await self.session.execute(entity_query)
            stats["by_entity_type"] = {}

            for entity_type, count, compliant_count in entity_result:
                stats["by_entity_type"][entity_type] = {
                    "total": count,
                    "compliant": compliant_count or 0,
                    "rate": (compliant_count / count * 100) if count else 0,
                }

            # By compliance type
            type_query = (
                select(
                    ComplianceRule.compliance_type,
                    func.count(),
                    func.sum(func.cast(ComplianceRecord.is_compliant, Integer)),
                )
                .join(ComplianceRecord)
                .group_by(ComplianceRule.compliance_type)
            )

            if start_date:
                type_query = type_query.where(ComplianceRecord.check_date >= start_date)
            if end_date:
                type_query = type_query.where(ComplianceRecord.check_date <= end_date)

            type_result = await self.session.execute(type_query)
            stats["by_compliance_type"] = {}

            for compliance_type, count, compliant_count in type_result:
                stats["by_compliance_type"][compliance_type.value] = {
                    "total": count,
                    "compliant": compliant_count or 0,
                    "rate": (compliant_count / count * 100) if count else 0,
                }

            # Pending checks
            pending_query = select(func.count()).where(
                ComplianceRecord.status == ComplianceStatus.PENDING
            )
            pending_result = await self.session.execute(pending_query)
            stats["pending_checks"] = pending_result.scalar() or 0

            return stats

        except Exception as e:
            logger.error(f"Failed to get compliance stats: {e}")
            return {}

    async def create_compliance_report(
        self, report_data: Dict[str, Any]
    ) -> ComplianceReport:
        """Create a compliance report"""
        try:
            # Generate report number if not provided
            if "report_number" not in report_data:
                timestamp = datetime.now(timezone.utc).strftime("%Y%m%d")
                count_query = select(func.count()).where(
                    ComplianceReport.report_number.like(f"REP-{timestamp}-%")
                )
                count_result = await self.session.execute(count_query)
                count = count_result.scalar() + 1
                report_data["report_number"] = f"REP-{timestamp}-{count:04d}"

            report = ComplianceReport(**report_data)
            self.session.add(report)
            await self.session.flush()

            logger.info(f"Created compliance report: {report.report_number}")
            return report
        except Exception as e:
            logger.error(f"Failed to create compliance report: {e}")
            raise DatabaseError(f"Failed to create compliance report: {e}")

    async def get_compliance_violations(
        self, start_date: Optional[datetime] = None, end_date: Optional[datetime] = None
    ) -> List[Dict[str, Any]]:
        """Get list of compliance violations"""
        try:
            query = select(ComplianceRecord).where(
                ComplianceRecord.is_compliant == False
            )

            if start_date:
                query = query.where(ComplianceRecord.check_date >= start_date)
            if end_date:
                query = query.where(ComplianceRecord.check_date <= end_date)

            query = query.order_by(desc(ComplianceRecord.check_date))

            result = await self.session.execute(query)
            records = result.scalars().all()

            violations = []
            for record in records:
                violations.append(
                    {
                        "record_id": record.id,
                        "entity_type": record.entity_type,
                        "entity_id": record.entity_id,
                        "violations_found": record.violations_found,
                        "check_date": record.check_date,
                        "notes": record.notes,
                    }
                )

            return violations

        except Exception as e:
            logger.error(f"Failed to get compliance violations: {e}")
            return []

    async def get_compliance_guidance(
        self, product_id: UUID, destination_country: Optional[str] = None
    ) -> List[Dict[str, Any]]:
        """Get compliance guidance for a product"""
        try:
            # Get product
            stmt = select(Product).where(Product.id == product_id)
            result = await self.session.execute(stmt)
            product = result.scalar_one_or_none()

            if not product:
                raise ValidationError(f"Product {product_id} not found")

            # Get applicable rules
            query = select(ComplianceRule).where(
                and_(
                    ComplianceRule.is_active == True,
                    ComplianceRule.applies_to.contains(["product"]),
                )
            )

            if destination_country:
                # This is simplified - in reality, you'd have more complex region/country mapping
                query = query.where(
                    or_(
                        ComplianceRule.country == destination_country,
                        ComplianceRule.country.is_(None),
                    )
                )

            result = await self.session.execute(query)
            rules = list(result.scalars().all())

            guidance = []

            for rule in rules:
                guidance.append(
                    {
                        "rule_id": rule.id,
                        "rule_name": rule.name,
                        "compliance_type": rule.compliance_type.value,
                        "description": rule.description,
                        "requirements": rule.requirements,
                        "severity": rule.severity.value,
                    }
                )

            return guidance

        except Exception as e:
            logger.error(f"Failed to get compliance guidance for {product_id}: {e}")
            raise DatabaseError(f"Failed to get compliance guidance: {e}")

    async def get_certificate(self, certificate_id: str) -> Optional[Dict[str, Any]]:
        """Get a certificate by ID from product compliance records"""
        try:
            # Get all product compliance records that might contain this certificate
            stmt = select(ProductCompliance).where(
                ProductCompliance.certifications.isnot(None)
            )
            result = await self.session.execute(stmt)
            compliance_records = result.scalars().all()

            # Search through certifications to find the matching certificate
            for compliance in compliance_records:
                if not compliance.certifications:
                    continue

                # Parse certifications JSON
                certifications = compliance.certifications
                if isinstance(certifications, str):
                    try:
                        certifications = json.loads(certifications)
                    except json.JSONDecodeError:
                        continue

                # Check if this certificate exists
                if certificate_id in certifications:
                    cert_data = certifications[certificate_id]

                    # Get product details
                    product_stmt = select(Product).where(
                        Product.id == compliance.product_id
                    )
                    product_result = await self.session.execute(product_stmt)
                    product = product_result.scalar_one_or_none()

                    # Parse expiry date if present
                    expiry_date = cert_data.get("expiry_date")
                    if expiry_date and isinstance(expiry_date, str):
                        try:
                            expiry_dt = datetime.fromisoformat(
                                expiry_date.replace("Z", "+00:00")
                            )
                            is_expired = expiry_dt < datetime.now(timezone.utc)
                            status = "expired" if is_expired else "valid"
                        except (ValueError, TypeError):
                            status = "unknown"
                    else:
                        status = cert_data.get("status", "valid")

                    certificate_details = {
                        "certificate_id": certificate_id,
                        "certificate_name": cert_data.get("name", certificate_id),
                        "product_id": str(compliance.product_id),
                        "product_name": product.name if product else "Unknown",
                        "product_sku": product.sku if product else None,
                        "issuing_authority": cert_data.get("issuing_authority"),
                        "certificate_number": cert_data.get("certificate_number"),
                        "issue_date": cert_data.get("issue_date"),
                        "expiry_date": cert_data.get("expiry_date"),
                        "status": status,
                        "compliance_type": cert_data.get("compliance_type"),
                        "scope": cert_data.get("scope"),
                        "document_url": cert_data.get("document_url"),
                        "notes": cert_data.get("notes"),
                    }

                    logger.info(f"Retrieved certificate {certificate_id}")
                    return certificate_details

            # Certificate not found
            logger.warning(f"Certificate {certificate_id} not found")
            return None

        except Exception as e:
            logger.error(f"Failed to get certificate {certificate_id}: {e}")
            return None

    async def get_expiring_certifications(
        self, days_threshold: int = 30
    ) -> List[Dict[str, Any]]:
        """Get certifications expiring soon"""
        try:
            expiring_certs = []
            threshold_date = datetime.now(timezone.utc) + timedelta(days=days_threshold)

            # Get all product compliance records with certifications
            stmt = select(ProductCompliance).where(
                and_(
                    ProductCompliance.certifications.isnot(None),
                    ProductCompliance.certifications != {},
                )
            )
            result = await self.session.execute(stmt)
            compliance_records = result.scalars().all()

            for compliance in compliance_records:
                if not compliance.certifications:
                    continue

                # Parse certifications JSON
                certifications = compliance.certifications
                if isinstance(certifications, str):
                    certifications = json.loads(certifications)

                # Check each certification
                for cert_id, cert_data in certifications.items():
                    if isinstance(cert_data, dict) and "expiry_date" in cert_data:
                        expiry_date_str = cert_data.get("expiry_date")

                        # Parse expiry date
                        try:
                            if isinstance(expiry_date_str, str):
                                expiry_date = datetime.fromisoformat(
                                    expiry_date_str.replace("Z", "+00:00")
                                )
                            elif isinstance(expiry_date_str, datetime):
                                expiry_date = expiry_date_str
                            else:
                                continue

                            # Check if expiring within threshold
                            if expiry_date <= threshold_date:
                                # Get product details
                                product_stmt = select(Product).where(
                                    Product.id == compliance.product_id
                                )
                                product_result = await self.session.execute(
                                    product_stmt
                                )
                                product = product_result.scalar_one_or_none()

                                days_until_expiry = (
                                    expiry_date - datetime.now(timezone.utc)
                                ).days

                                expiring_certs.append(
                                    {
                                        "certificate_id": cert_id,
                                        "certificate_name": cert_data.get(
                                            "name", cert_id
                                        ),
                                        "product_id": str(compliance.product_id),
                                        "product_name": product.name
                                        if product
                                        else "Unknown",
                                        "product_sku": product.sku if product else None,
                                        "issuing_authority": cert_data.get(
                                            "issuing_authority"
                                        ),
                                        "issue_date": cert_data.get("issue_date"),
                                        "expiry_date": expiry_date_str,
                                        "days_until_expiry": days_until_expiry,
                                        "status": "expired"
                                        if days_until_expiry < 0
                                        else "expiring",
                                        "compliance_type": cert_data.get(
                                            "compliance_type"
                                        ),
                                        "certificate_number": cert_data.get(
                                            "certificate_number"
                                        ),
                                    }
                                )

                        except (ValueError, TypeError) as e:
                            logger.warning(
                                f"Failed to parse expiry date for cert {cert_id}: {e}"
                            )
                            continue

            # Sort by days until expiry (most urgent first)
            expiring_certs.sort(key=lambda x: x["days_until_expiry"])

            logger.info(
                f"Found {len(expiring_certs)} certifications expiring within {days_threshold} days"
            )
            return expiring_certs

        except Exception as e:
            logger.error(f"Failed to get expiring certifications: {e}")
            return []
