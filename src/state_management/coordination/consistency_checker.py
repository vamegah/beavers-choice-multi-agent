# src/state_management/coordination/consistency_checker.py
"""
Consistency checking for distributed state.
"""
import asyncio
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional, Set, Tuple

from src.config.logging import get_logger
from src.core.exceptions import ConsistencyError

logger = get_logger(__name__)


class ConsistencyViolation:
    """Represents a consistency violation"""

    def __init__(
        self,
        violation_type: str,
        description: str,
        resources: List[str],
        severity: str = "warning",
        timestamp: Optional[datetime] = None,
    ):
        self.violation_type = violation_type
        self.description = description
        self.resources = resources
        self.severity = severity  # warning, error, critical
        self.timestamp = timestamp or datetime.now(timezone.utc)
        self.resolved = False
        self.resolution: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        """Convert violation to dictionary"""
        return {
            "violation_type": self.violation_type,
            "description": self.description,
            "resources": self.resources,
            "severity": self.severity,
            "timestamp": self.timestamp.isoformat(),
            "resolved": self.resolved,
            "resolution": self.resolution,
        }


class ConsistencyRule:
    """Defines a consistency rule for state checking"""

    def __init__(
        self,
        name: str,
        check_function: callable,
        description: str,
        severity: str = "warning",
        auto_fix: bool = False,
        fix_function: Optional[callable] = None,
    ):
        self.name = name
        self.check_function = check_function
        self.description = description
        self.severity = severity
        self.auto_fix = auto_fix
        self.fix_function = fix_function


class ConsistencyChecker:
    """
    Checks and maintains consistency across distributed state.
    Supports rule-based checking and automatic repair.
    """

    def __init__(self, check_interval: int = 60):
        self.check_interval = check_interval  # seconds
        self.rules: Dict[str, ConsistencyRule] = {}
        self.violations: List[ConsistencyViolation] = []
        self.max_violations = 1000
        self.background_task: Optional[asyncio.Task] = None
        self.is_running = False

    def register_rule(self, rule: ConsistencyRule):
        """Register a consistency rule"""
        self.rules[rule.name] = rule
        logger.debug(f"Registered consistency rule: {rule.name}")

    async def start_background_checking(self):
        """Start background consistency checking"""
        if self.is_running:
            return

        self.is_running = True
        self.background_task = asyncio.create_task(self._background_check())
        logger.info("Started background consistency checking")

    async def stop_background_checking(self):
        """Stop background consistency checking"""
        self.is_running = False
        if self.background_task:
            self.background_task.cancel()
            try:
                await self.background_task
            except asyncio.CancelledError:
                pass
        logger.info("Stopped background consistency checking")

    async def check_all(
        self, context: Optional[Dict[str, Any]] = None
    ) -> List[ConsistencyViolation]:
        """Run all consistency checks"""
        violations = []

        for rule_name, rule in self.rules.items():
            try:
                rule_violations = await self._check_rule(rule, context)
                violations.extend(rule_violations)
            except Exception as e:
                logger.error(f"Error checking rule {rule_name}: {e}")
                violation = ConsistencyViolation(
                    violation_type="check_error",
                    description=f"Error checking rule {rule_name}: {str(e)}",
                    resources=[rule_name],
                    severity="error",
                )
                violations.append(violation)

        # Record violations
        for violation in violations:
            self._record_violation(violation)

        return violations

    async def check_specific(
        self, rule_names: List[str], context: Optional[Dict[str, Any]] = None
    ) -> List[ConsistencyViolation]:
        """Run specific consistency checks"""
        violations = []

        for rule_name in rule_names:
            if rule_name in self.rules:
                rule = self.rules[rule_name]
                try:
                    rule_violations = await self._check_rule(rule, context)
                    violations.extend(rule_violations)
                except Exception as e:
                    logger.error(f"Error checking rule {rule_name}: {e}")
                    violation = ConsistencyViolation(
                        violation_type="check_error",
                        description=f"Error checking rule {rule_name}: {str(e)}",
                        resources=[rule_name],
                        severity="error",
                    )
                    violations.append(violation)
            else:
                logger.warning(f"Unknown consistency rule: {rule_name}")

        # Record violations
        for violation in violations:
            self._record_violation(violation)

        return violations

    async def _check_rule(
        self, rule: ConsistencyRule, context: Optional[Dict[str, Any]] = None
    ) -> List[ConsistencyViolation]:
        """Check a single consistency rule"""
        try:
            # Run check function
            result = await rule.check_function(context)

            if isinstance(result, bool):
                # Simple boolean result
                if not result:
                    violation = ConsistencyViolation(
                        violation_type=rule.name,
                        description=rule.description,
                        resources=["general"],
                        severity=rule.severity,
                    )
                    return [violation]
                return []

            elif isinstance(result, list):
                # List of violations
                violations = []
                for item in result:
                    if isinstance(item, ConsistencyViolation):
                        violations.append(item)
                    elif isinstance(item, dict):
                        violation = ConsistencyViolation(
                            violation_type=item.get("type", rule.name),
                            description=item.get("description", rule.description),
                            resources=item.get("resources", ["general"]),
                            severity=item.get("severity", rule.severity),
                        )
                        violations.append(violation)
                return violations

            else:
                # Unexpected result type
                logger.warning(
                    f"Unexpected result type from rule {rule.name}: {type(result)}"
                )
                return []

        except Exception as e:
            logger.error(f"Exception in rule {rule.name}: {e}")
            violation = ConsistencyViolation(
                violation_type="rule_exception",
                description=f"Exception in rule {rule.name}: {str(e)}",
                resources=[rule.name],
                severity="error",
            )
            return [violation]

    async def auto_fix_violations(self) -> Tuple[int, int]:
        """Attempt to auto-fix violations"""
        fixed_count = 0
        attempted_count = 0

        for violation in self.violations:
            if not violation.resolved:
                attempted_count += 1

                # Find corresponding rule
                rule = self.rules.get(violation.violation_type)
                if rule and rule.auto_fix and rule.fix_function:
                    try:
                        await rule.fix_function(violation)
                        violation.resolved = True
                        violation.resolution = "auto_fixed"
                        fixed_count += 1
                        logger.info(f"Auto-fixed violation: {violation.violation_type}")
                    except Exception as e:
                        logger.error(
                            f"Failed to auto-fix violation {violation.violation_type}: {e}"
                        )

        return fixed_count, attempted_count

    def mark_violation_resolved(
        self, violation_index: int, resolution: str = "manually_resolved"
    ) -> bool:
        """Mark a violation as resolved"""
        if 0 <= violation_index < len(self.violations):
            violation = self.violations[violation_index]
            violation.resolved = True
            violation.resolution = resolution
            return True
        return False

    def _record_violation(self, violation: ConsistencyViolation):
        """Record a violation"""
        self.violations.append(violation)

        # Trim if needed
        if len(self.violations) > self.max_violations:
            self.violations = self.violations[-self.max_violations :]

    async def _background_check(self):
        """Background task for periodic consistency checking"""
        while self.is_running:
            try:
                await asyncio.sleep(self.check_interval)

                logger.debug("Running periodic consistency checks")
                violations = await self.check_all()

                if violations:
                    logger.warning(f"Found {len(violations)} consistency violations")

                    # Attempt auto-fix
                    fixed, attempted = await self.auto_fix_violations()
                    if fixed > 0:
                        logger.info(f"Auto-fixed {fixed} out of {attempted} violations")

            except asyncio.CancelledError:
                break
            except Exception as e:
                logger.error(f"Error in background consistency check: {e}")
                await asyncio.sleep(self.check_interval)

    async def get_stats(self) -> Dict[str, Any]:
        """Get consistency checker statistics"""
        total = len(self.violations)
        resolved = sum(1 for v in self.violations if v.resolved)

        # Count by severity
        severity_counts = {}
        for violation in self.violations:
            severity_counts[violation.severity] = (
                severity_counts.get(violation.severity, 0) + 1
            )

        # Count by violation type
        type_counts = {}
        for violation in self.violations:
            type_counts[violation.violation_type] = (
                type_counts.get(violation.violation_type, 0) + 1
            )

        return {
            "total_violations": total,
            "resolved_violations": resolved,
            "unresolved_violations": total - resolved,
            "resolution_rate": resolved / total if total > 0 else 0,
            "rules_registered": len(self.rules),
            "violations_by_severity": severity_counts,
            "violations_by_type": type_counts,
            "is_running": self.is_running,
            "check_interval": self.check_interval,
        }

    async def get_recent_violations(self, limit: int = 10) -> List[Dict[str, Any]]:
        """Get recent violations"""
        recent = self.violations[-limit:] if self.violations else []
        return [v.to_dict() for v in recent]
