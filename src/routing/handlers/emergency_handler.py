# src/routing/handlers/emergency_handler.py
import re
from datetime import datetime
from typing import Any, Dict, List, Optional

from src.config.logging import get_logger
from src.core.schemas import AgentRole
from src.routing.core.route import Route

logger = get_logger(__name__)


class EmergencyHandler:
    """Handles emergency routing situations"""

    def __init__(self):
        self.emergency_patterns = self._load_emergency_patterns()
        self.emergency_protocols = self._load_emergency_protocols()
        self.emergency_log = []
        self.max_log_size = 100

    def _load_emergency_patterns(self) -> Dict[str, List[str]]:
        """Load patterns that indicate emergencies"""
        return {
            "safety": [
                r"accident",
                r"injury",
                r"hurt",
                r"bleeding",
                r"emergency room",
                r"hospital",
                r"ambulance",
                r"911",
                r"life.*threatening",
            ],
            "legal": [
                r"lawyer",
                r"lawsuit",
                r"legal action",
                r"sue",
                r"attorney",
                r"court",
                r"subpoena",
                r"cease.*desist",
                r"breach.*contract",
            ],
            "financial": [
                r"fraud",
                r"theft",
                r"stolen",
                r"unauthorized.*charge",
                r"account.*hacked",
                r"identity.*theft",
                r"financial.*emergency",
            ],
            "operational": [
                r"factory.*shutdown",
                r"production.*stop",
                r"critical.*failure",
                r"system.*down",
                r"complete.*outage",
                r"cannot.*operate",
            ],
            "customer_critical": [
                r"will.*die",
                r"life.*death",
                r"critical.*medical",
                r"emergency.*surgery",
                r"immediate.*danger",
            ],
        }

    def _load_emergency_protocols(self) -> Dict[str, Dict[str, Any]]:
        """Load emergency response protocols"""
        return {
            "safety": {
                "immediate_actions": [
                    "Contact emergency services if needed",
                    "Notify safety officer",
                    "Document incident details",
                    "Preserve evidence if applicable",
                ],
                "assigned_agents": [AgentRole.SUPERVISOR, AgentRole.COMPLIANCE],
                "escalation_path": [
                    "Safety Department",
                    "Legal Department",
                    "Executive Team",
                ],
                "response_time_minutes": 5,
            },
            "legal": {
                "immediate_actions": [
                    "Notify legal department",
                    "Preserve all communications",
                    "Do not admit fault",
                    "Document timeline",
                ],
                "assigned_agents": [AgentRole.COMPLIANCE, AgentRole.SUPERVISOR],
                "escalation_path": ["Legal Department", "Executive Team"],
                "response_time_minutes": 15,
            },
            "financial": {
                "immediate_actions": [
                    "Freeze affected accounts",
                    "Notify fraud department",
                    "Preserve transaction records",
                    "Begin investigation",
                ],
                "assigned_agents": [AgentRole.BILLING, AgentRole.COMPLIANCE],
                "escalation_path": ["Finance Department", "Security Department"],
                "response_time_minutes": 30,
            },
            "operational": {
                "immediate_actions": [
                    "Activate incident response team",
                    "Assess impact level",
                    "Notify operations manager",
                    "Begin mitigation procedures",
                ],
                "assigned_agents": [
                    AgentRole.INVENTORY,
                    AgentRole.LOGISTICS,
                    AgentRole.SUPERVISOR,
                ],
                "escalation_path": ["Operations Department", "Executive Team"],
                "response_time_minutes": 15,
            },
            "customer_critical": {
                "immediate_actions": [
                    "Express empathy and concern",
                    "Notify senior support immediately",
                    "Expedite any needed products/services",
                    "Maintain constant communication",
                ],
                "assigned_agents": [AgentRole.SUPERVISOR, AgentRole.CUSTOMER_SUPPORT],
                "escalation_path": ["Customer Service Director", "Executive Team"],
                "response_time_minutes": 5,
            },
        }

    async def is_emergency(self, content: str) -> bool:
        """Check if content indicates an emergency"""
        content_lower = content.lower()

        # Check for explicit emergency declarations
        if any(
            keyword in content_lower
            for keyword in ["emergency", "urgent", "911", "asap"]
        ):
            if (
                len(content_lower.split()) > 3
            ):  # Avoid false positives from short messages
                return True

        # Check emergency patterns
        for category, patterns in self.emergency_patterns.items():
            for pattern in patterns:
                if re.search(pattern, content_lower, re.IGNORECASE):
                    logger.warning(
                        f"Emergency pattern detected: {category} - {pattern}"
                    )
                    return True

        return False

    async def get_emergency_routes(self, context) -> List[Route]:
        """Get routes for emergency handling"""
        emergency_type = await self._classify_emergency_type(context.message.content)
        protocol = self.emergency_protocols.get(emergency_type, {})

        # Log emergency
        self._log_emergency(context, emergency_type, protocol)

        # Create routes based on protocol
        routes = []
        for agent_role in protocol.get("assigned_agents", []):
            route = Route(
                agent_role=agent_role,
                confidence=1.0,  # Maximum confidence for emergencies
                reason=f"Emergency protocol: {emergency_type}",
                required_capabilities=[
                    "emergency_processing",
                    "high_priority_handling",
                ],
                estimated_processing_time=0.5,  # Fast processing for emergencies
            )
            routes.append(route)

        # If no specific protocol, use default emergency routes
        if not routes:
            routes = await self._get_default_emergency_routes()

        return routes

    async def _classify_emergency_type(self, content: str) -> str:
        """Classify the type of emergency"""
        content_lower = content.lower()

        for emergency_type, patterns in self.emergency_patterns.items():
            for pattern in patterns:
                if re.search(pattern, content_lower, re.IGNORECASE):
                    return emergency_type

        # Default to customer_critical if emergency keywords present
        if any(
            keyword in content_lower
            for keyword in ["die", "death", "critical", "life.*threatening"]
        ):
            return "customer_critical"

        return "general_emergency"

    async def _get_default_emergency_routes(self) -> List["Route"]:
        """Get default emergency routes"""
        return [
            Route(
                agent_role=AgentRole.SUPERVISOR,
                confidence=1.0,
                reason="Default emergency handling",
                required_capabilities=["emergency_processing", "escalation"],
                estimated_processing_time=0.5,
            ),
            Route(
                agent_role=AgentRole.CUSTOMER_SUPPORT,
                confidence=0.9,
                reason="Emergency customer support",
                required_capabilities=["emergency_processing", "customer_service"],
                estimated_processing_time=1.0,
            ),
        ]

    def _log_emergency(self, context, emergency_type: str, protocol: Dict[str, Any]):
        """Log emergency details"""
        log_entry = {
            "timestamp": datetime.now().isoformat(),
            "message_id": context.message.id,
            "user_id": context.user_id,
            "emergency_type": emergency_type,
            "content_preview": context.message.content[:100],
            "protocol_activated": bool(protocol),
            "assigned_agents": [
                agent.value for agent in protocol.get("assigned_agents", [])
            ],
            "response_time_minutes": protocol.get("response_time_minutes", 30),
        }

        self.emergency_log.append(log_entry)

        # Keep log size limited
        if len(self.emergency_log) > self.max_log_size:
            self.emergency_log = self.emergency_log[-self.max_log_size :]

        logger.critical(
            f"EMERGENCY LOGGED: {emergency_type} from user {context.user_id}"
        )

    def get_emergency_stats(self) -> Dict[str, Any]:
        """Get emergency handling statistics"""
        if not self.emergency_log:
            return {"total_emergencies": 0}

        emergency_types = [entry["emergency_type"] for entry in self.emergency_log]

        return {
            "total_emergencies": len(self.emergency_log),
            "emergency_type_distribution": {
                etype: emergency_types.count(etype) for etype in set(emergency_types)
            },
            "recent_emergencies": self.emergency_log[-5:][::-1],
            "average_response_time": sum(
                entry.get("response_time_minutes", 30) for entry in self.emergency_log
            )
            / len(self.emergency_log),
        }

    async def handle_emergency_protocol(
        self, emergency_type: str, context
    ) -> Dict[str, Any]:
        """Execute emergency protocol"""
        protocol = self.emergency_protocols.get(emergency_type, {})

        if not protocol:
            protocol = self.emergency_protocols.get("customer_critical", {})

        result = {
            "emergency_type": emergency_type,
            "timestamp": datetime.now().isoformat(),
            "protocol_activated": True,
            "immediate_actions": protocol.get("immediate_actions", []),
            "assigned_agents": [
                agent.value for agent in protocol.get("assigned_agents", [])
            ],
            "escalation_path": protocol.get("escalation_path", []),
            "required_response_time_minutes": protocol.get("response_time_minutes", 30),
            "message_id": context.message.id,
            "user_id": context.user_id,
        }

        # Send notifications (in production, this would integrate with notification system)
        await self._send_emergency_notifications(result)

        return result

    async def _send_emergency_notifications(self, emergency_data: Dict[str, Any]):
        """Send emergency notifications"""
        # This would integrate with email/SMS/chat systems in production
        logger.critical(f"EMERGENCY NOTIFICATION: {emergency_data}")

        # Mock notification sending
        notification = {
            "type": "emergency",
            "severity": "critical",
            "data": emergency_data,
            "timestamp": datetime.now().isoformat(),
        }

        # In production, this would be sent to a notification queue
        print(f"[EMERGENCY] {notification}")
