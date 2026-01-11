# src/observability/logging/audit_logger.py
import json
from datetime import datetime, timezone
from enum import Enum
from typing import Any, Dict, List, Optional

from src.core.schemas import AgentRole
from src.observability.logging.structured_logger import StructuredLogger


class AuditAction(str, Enum):
    """Audit log actions."""

    AGENT_CREATED = "agent_created"
    AGENT_STARTED = "agent_started"
    AGENT_STOPPED = "agent_stopped"
    AGENT_ERROR = "agent_error"

    WORKFLOW_STARTED = "workflow_started"
    WORKFLOW_COMPLETED = "workflow_completed"
    WORKFLOW_FAILED = "workflow_failed"

    ROUTING_DECISION = "routing_decision"
    ORCHESTRATION_STEP = "orchestration_step"

    STATE_CHANGED = "state_changed"
    RESOURCE_LOCKED = "resource_locked"
    RESOURCE_RELEASED = "resource_released"

    DATA_ACCESSED = "data_accessed"
    DATA_MODIFIED = "data_modified"

    USER_ACTION = "user_action"
    SYSTEM_EVENT = "system_event"


class AuditLogger:
    """
    Specialized logger for audit trails and compliance.
    """

    def __init__(self, logger: StructuredLogger = None):
        self.logger = logger or StructuredLogger("audit")
        self.audit_file = None  # Could be configured to write to separate file

    def log_agent_action(
        self,
        action: AuditAction,
        agent_id: str,
        agent_role: AgentRole,
        details: Dict[str, Any],
        user_id: Optional[str] = None,
        ip_address: Optional[str] = None,
    ):
        """Log agent-related audit events."""
        audit_data = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "action": action.value,
            "entity_type": "agent",
            "entity_id": agent_id,
            "entity_role": agent_role.value,
            "details": details,
            "user_id": user_id,
            "ip_address": ip_address,
            "severity": self._get_severity_for_action(action),
        }

        self.logger.info(
            f"Audit: {action.value} for agent {agent_id}",
            audit_data=audit_data,
            audit_action=action.value,
            agent_id=agent_id,
            agent_role=agent_role.value,
            severity=audit_data["severity"],
        )

    def log_workflow_action(
        self,
        action: AuditAction,
        workflow_id: str,
        workflow_name: str,
        details: Dict[str, Any],
        user_id: Optional[str] = None,
    ):
        """Log workflow-related audit events."""
        audit_data = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "action": action.value,
            "entity_type": "workflow",
            "entity_id": workflow_id,
            "entity_name": workflow_name,
            "details": details,
            "user_id": user_id,
            "severity": self._get_severity_for_action(action),
        }

        self.logger.info(
            f"Audit: {action.value} for workflow {workflow_name}",
            audit_data=audit_data,
            audit_action=action.value,
            workflow_id=workflow_id,
            workflow_name=workflow_name,
            severity=audit_data["severity"],
        )

    def log_data_access(
        self,
        agent_id: str,
        data_type: str,
        operation: str,
        data_id: Optional[str] = None,
        access_level: str = "read",
        justification: Optional[str] = None,
    ):
        """Log data access for compliance and security."""
        audit_data = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "action": AuditAction.DATA_ACCESSED.value,
            "agent_id": agent_id,
            "data_type": data_type,
            "data_id": data_id,
            "operation": operation,
            "access_level": access_level,
            "justification": justification,
        }

        self.logger.info(
            f"Data access: {agent_id} {operation} {data_type}",
            audit_data=audit_data,
            audit_action="data_access",
            agent_id=agent_id,
            data_type=data_type,
            operation=operation,
            access_level=access_level,
        )

    def log_state_change(
        self,
        entity_type: str,
        entity_id: str,
        old_state: Dict[str, Any],
        new_state: Dict[str, Any],
        changed_by: str,
        reason: Optional[str] = None,
    ):
        """Log state changes for debugging and compliance."""
        # Identify what changed
        changes = self._diff_states(old_state, new_state)

        audit_data = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "action": AuditAction.STATE_CHANGED.value,
            "entity_type": entity_type,
            "entity_id": entity_id,
            "old_state": old_state,
            "new_state": new_state,
            "changes": changes,
            "changed_by": changed_by,
            "reason": reason,
        }

        self.logger.info(
            f"State change: {entity_type} {entity_id}",
            audit_data=audit_data,
            audit_action="state_change",
            entity_type=entity_type,
            entity_id=entity_id,
            changed_by=changed_by,
            change_count=len(changes),
        )

    def log_security_event(
        self,
        event_type: str,
        severity: str,
        details: Dict[str, Any],
        source_ip: Optional[str] = None,
        user_id: Optional[str] = None,
    ):
        """Log security-related events."""
        audit_data = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "event_type": event_type,
            "severity": severity,
            "details": details,
            "source_ip": source_ip,
            "user_id": user_id,
        }

        self.logger.warning(
            f"Security event: {event_type}",
            audit_data=audit_data,
            security_event=True,
            event_type=event_type,
            severity=severity,
            source_ip=source_ip,
        )

    def _get_severity_for_action(self, action: AuditAction) -> str:
        """Determine severity level for audit action."""
        if action in [AuditAction.AGENT_ERROR, AuditAction.WORKFLOW_FAILED]:
            return "high"
        elif action in [AuditAction.DATA_MODIFIED, AuditAction.RESOURCE_LOCKED]:
            return "medium"
        else:
            return "low"

    def _diff_states(
        self, old: Dict[str, Any], new: Dict[str, Any]
    ) -> List[Dict[str, Any]]:
        """Calculate differences between two states."""
        changes = []
        all_keys = set(old.keys()) | set(new.keys())

        for key in all_keys:
            old_value = old.get(key)
            new_value = new.get(key)

            if old_value != new_value:
                changes.append(
                    {"field": key, "old_value": old_value, "new_value": new_value}
                )

        return changes
