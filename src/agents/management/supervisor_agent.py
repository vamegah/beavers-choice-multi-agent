# src/agents/management/supervisor_agent.py
import asyncio
from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional


class SimpleHealthChecker:
    """Simple health checker to avoid complex dependencies."""

    def __init__(self):
        self.health_status = "healthy"
        self.last_check = datetime.now()

    async def check_system_health(self) -> Dict[str, Any]:
        """Perform basic system health check."""
        self.last_check = datetime.now()
        return {
            "status": self.health_status,
            "timestamp": self.last_check.isoformat(),
            "uptime": "healthy",
            "services": {
                "agents": "operational",
                "database": "assumed_healthy",
                "cache": "assumed_healthy",
            },
        }


from src.agents.base.specialized_agent import SpecializedAgent
from src.config.logging import get_logger
from src.core.schemas import AgentState, Message
from src.observability.monitoring.metrics import MetricsCollector
from src.state_management.manager.state_manager import StateManager
from src.state_management.store.memory_store import InMemoryStateStore
from src.state_management.store.state_store import StateStore
from src.utils.llm.prompt_templates import AgentRole

logger = get_logger(__name__)


class SupervisorAgent(SpecializedAgent):
    """Supervisor agent that monitors and manages other agents in the system"""

    def __init__(self, state_store: Optional[StateStore] = None):
        super().__init__(
            role=AgentRole.SUPERVISOR,
            name="System Supervisor",
            description="Monitors system health, manages agent lifecycle, and handles escalations",
            capabilities=[
                "system_monitoring",
                "agent_management",
                "performance_analysis",
                "escalation_handling",
            ],
        )

        # Use provided state_store or create a default in-memory one
        if state_store is None:
            state_store = InMemoryStateStore()

        self.state_manager = StateManager(state_store)
        self.metrics_collector = MetricsCollector()
        self.health_checker = SimpleHealthChecker()

        # Agent registry
        self.agent_registry: Dict[str, Dict[str, Any]] = {}

        # Performance thresholds
        self.thresholds = {
            "response_time": 10.0,  # seconds
            "error_rate": 0.1,  # 10%
            "cpu_usage": 80.0,  # percentage
            "memory_usage": 85.0,  # percentage
        }

        # Alert history
        self.alerts: List[Dict[str, Any]] = []
        self.max_alerts = 100

        # Initialize monitoring tasks
        self._monitoring_tasks: List[asyncio.Task] = []

    async def start_monitoring(self):
        """Start background monitoring tasks"""
        tasks = [
            asyncio.create_task(self._monitor_agent_health()),
            asyncio.create_task(self._monitor_system_metrics()),
            asyncio.create_task(self._check_alerts()),
        ]

        self._monitoring_tasks.extend(tasks)
        logger.info("Supervisor agent monitoring started")

    async def stop_monitoring(self):
        """Stop all monitoring tasks"""
        for task in self._monitoring_tasks:
            task.cancel()

        await asyncio.gather(*self._monitoring_tasks, return_exceptions=True)
        self._monitoring_tasks.clear()
        logger.info("Supervisor agent monitoring stopped")

    def register_agent(self, agent: SpecializedAgent):
        """Register an agent for supervision"""
        self.agent_registry[agent.agent_id] = {
            "agent": agent,
            "registered_at": datetime.now(),
            "metrics": {
                "total_requests": 0,
                "successful_requests": 0,
                "failed_requests": 0,
                "avg_response_time": 0.0,
                "last_error": None,
            },
            "status_history": [],
        }

        logger.info(f"Registered agent {agent.name} for supervision")

    async def process(
        self, message: Message, context: Dict[str, Any] = None
    ) -> Message:
        """Process supervisor requests"""
        try:
            self._update_state("processing")

            # Parse supervisor command
            command = await self._parse_supervisor_command(message.content)

            if command["action"] == "system_status":
                response = await self._get_system_status(context)
            elif command["action"] == "agent_status":
                response = await self._get_agent_status(command, context)
            elif command["action"] == "restart_agent":
                response = await self._restart_agent(command, context)
            elif command["action"] == "get_alerts":
                response = await self._get_alerts(command, context)
            elif command["action"] == "clear_alerts":
                response = await self._clear_alerts(command, context)
            elif command["action"] == "set_threshold":
                response = await self._set_threshold(command, context)
            else:
                response = await self._handle_unknown_command(command, context)

            self._update_state("idle")
            return response

        except Exception as e:
            logger.error(f"Supervisor agent error: {e}")
            self._update_state("error")
            return Message(
                sender_role=self.role,
                content=f"Supervisor error: {str(e)}",
                metadata={"error": str(e)},
            )

    async def _handle_unknown_command(
        self, command: Dict[str, Any], context: Dict[str, Any]
    ) -> Message:
        """Handle unknown commands"""
        return Message(
            sender_role=self.role,
            content="Unknown supervisor command",
            metadata={"error": "Unknown command"},
        )

    async def _parse_supervisor_command(self, content: str) -> Dict[str, Any]:
        """Parse supervisor command"""
        prompt = f"""Parse this supervisor command:

Command: "{content}"

Extract:
1. Action (system_status, agent_status, restart_agent, get_alerts, clear_alerts, set_threshold)
2. Target agent ID (if applicable)
3. Parameters (if any)

Return as JSON:"""

        response = await self.llm_client.generate(prompt)

        try:
            import json

            return json.loads(response)
        except:
            # Default to system status
            return {"action": "system_status", "agent_id": None, "parameters": {}}

    async def _get_system_status(self, context: Dict[str, Any]) -> Message:
        """Get overall system status"""
        # Collect metrics from all agents
        agent_statuses = []
        healthy_count = 0
        total_count = len(self.agent_registry)

        for agent_id, agent_info in self.agent_registry.items():
            agent = agent_info["agent"]
            status = agent.get_status()

            is_healthy = self._check_agent_health(agent_info)
            if is_healthy:
                healthy_count += 1

            agent_statuses.append(
                {
                    "agent_id": agent_id,
                    "name": agent.name,
                    "role": agent.role.value,
                    "status": status["status"],
                    "healthy": is_healthy,
                    "metrics": agent_info["metrics"],
                }
            )

        # Get system metrics
        system_metrics = self.metrics_collector.get_system_metrics()

        # Calculate overall health
        health_percentage = (
            (healthy_count / total_count * 100) if total_count > 0 else 0
        )

        if health_percentage >= 90:
            overall_status = "healthy"
        elif health_percentage >= 70:
            overall_status = "degraded"
        else:
            overall_status = "unhealthy"

        content = f"""System Status: {overall_status.upper()}
Overall Health: {health_percentage:.1f}%
Total Agents: {total_count}
Healthy Agents: {healthy_count}
Active Alerts: {len(self.alerts)}

Key Metrics:
- CPU Usage: {system_metrics.get('cpu_percent', 0):.1f}%
- Memory Usage: {system_metrics.get('memory_percent', 0):.1f}%
- Active Connections: {system_metrics.get('active_connections', 0)}
        """

        return Message(
            sender_role=self.role,
            content=content,
            metadata={
                "system_status": overall_status,
                "health_percentage": health_percentage,
                "agent_count": total_count,
                "healthy_count": healthy_count,
                "agent_statuses": agent_statuses,
                "system_metrics": system_metrics,
                "active_alerts": len(self.alerts),
            },
        )

    async def _get_agent_status(
        self, command: Dict[str, Any], context: Dict[str, Any]
    ) -> Message:
        """Get detailed status of a specific agent"""
        agent_id = command.get("agent_id")

        if not agent_id:
            # List all agents
            agent_list = []
            for agent_id, agent_info in self.agent_registry.items():
                agent = agent_info["agent"]
                agent_list.append(
                    f"{agent.name} ({agent.role.value}): {agent.get_status()['status']}"
                )

            content = "Registered Agents:\n" + "\n".join(agent_list)

            return Message(
                sender_role=self.role,
                content=content,
                metadata={"agent_count": len(self.agent_registry)},
            )

        # Get specific agent
        if agent_id not in self.agent_registry:
            return Message(
                sender_role=self.role,
                content=f"Agent {agent_id} not found in registry.",
                metadata={"error": "Agent not found"},
            )

        agent_info = self.agent_registry[agent_id]
        agent = agent_info["agent"]

        # Get detailed status
        status = agent.get_status()
        metrics = agent_info["metrics"]
        health_status = self._check_agent_health(agent_info)

        # Format response
        content = f"""Agent: {agent.name} ({agent.role.value})
ID: {agent_id}
Status: {status['status']}
Health: {'HEALTHY' if health_status else 'UNHEALTHY'}
Registered: {agent_info['registered_at'].strftime('%Y-%m-%d %H:%M:%S')}

Performance Metrics:
- Total Requests: {metrics['total_requests']}
- Success Rate: {(metrics['successful_requests'] / metrics['total_requests'] * 100 if metrics['total_requests'] > 0 else 0):.1f}%
- Average Response Time: {metrics['avg_response_time']:.2f}s
- Last Error: {metrics['last_error'] or 'None'}

Capabilities: {', '.join(agent.capabilities)}
        """

        return Message(
            sender_role=self.role,
            content=content,
            metadata={
                "agent_id": agent_id,
                "agent_name": agent.name,
                "agent_role": agent.role.value,
                "status": status,
                "metrics": metrics,
                "health_status": health_status,
            },
        )

    async def _restart_agent(
        self, command: Dict[str, Any], context: Dict[str, Any]
    ) -> Message:
        """Restart an agent"""
        agent_id = command.get("agent_id")

        if not agent_id:
            return Message(
                sender_role=self.role,
                content="Please specify agent ID to restart.",
                metadata={"error": "No agent ID provided"},
            )

        if agent_id not in self.agent_registry:
            return Message(
                sender_role=self.role,
                content=f"Agent {agent_id} not found.",
                metadata={"error": "Agent not found"},
            )

        agent_info = self.agent_registry[agent_id]
        agent = agent_info["agent"]

        try:
            # Attempt to restart agent
            await agent.cleanup()

            # Reinitialize agent (simplified - in reality would reload configuration)
            agent.state.status = "idle"
            agent.state.last_activity = datetime.now()

            # Update metrics
            agent_info["metrics"]["restart_count"] = (
                agent_info["metrics"].get("restart_count", 0) + 1
            )
            agent_info["metrics"]["last_restart"] = datetime.now().isoformat()

            content = f"Agent {agent.name} restarted successfully."
            metadata = {
                "agent_id": agent_id,
                "restart_successful": True,
                "restart_time": datetime.now().isoformat(),
            }

        except Exception as e:
            content = f"Failed to restart agent {agent.name}: {str(e)}"
            metadata = {
                "agent_id": agent_id,
                "restart_successful": False,
                "error": str(e),
            }

        return Message(sender_role=self.role, content=content, metadata=metadata)

    async def _get_alerts(
        self, command: Dict[str, Any], context: Dict[str, Any]
    ) -> Message:
        """Get current alerts"""
        if not self.alerts:
            return Message(
                sender_role=self.role,
                content="No active alerts.",
                metadata={"alert_count": 0},
            )

        # Format alerts
        alert_list = []
        for i, alert in enumerate(self.alerts[-10:], 1):  # Last 10 alerts
            alert_time = alert.get("timestamp", datetime.now())
            if isinstance(alert_time, str):
                alert_time = datetime.fromisoformat(alert_time)

            alert_list.append(
                f"{i}. [{alert_time.strftime('%H:%M:%S')}] {alert.get('agent_id', 'System')}: "
                f"{alert.get('type', 'Unknown')} - {alert.get('message', 'No message')}"
            )

        content = f"Active Alerts ({len(self.alerts)} total):\n" + "\n".join(alert_list)

        return Message(
            sender_role=self.role,
            content=content,
            metadata={
                "alert_count": len(self.alerts),
                "recent_alerts": self.alerts[-10:],
                "unresolved_alerts": sum(
                    1 for a in self.alerts if not a.get("resolved", False)
                ),
            },
        )

    async def _clear_alerts(
        self, command: Dict[str, Any], context: Dict[str, Any]
    ) -> Message:
        """Clear alerts"""
        resolved_only = command.get("parameters", {}).get("resolved_only", True)

        if resolved_only:
            # Clear only resolved alerts
            unresolved_alerts = [a for a in self.alerts if not a.get("resolved", False)]
            cleared_count = len(self.alerts) - len(unresolved_alerts)
            self.alerts = unresolved_alerts
            message = f"Cleared {cleared_count} resolved alerts. {len(self.alerts)} alerts remain."
        else:
            # Clear all alerts
            cleared_count = len(self.alerts)
            self.alerts.clear()
            message = f"Cleared all {cleared_count} alerts."

        return Message(
            sender_role=self.role,
            content=message,
            metadata={
                "cleared_count": cleared_count,
                "remaining_alerts": len(self.alerts),
                "cleared_resolved_only": resolved_only,
            },
        )

    async def _set_threshold(
        self, command: Dict[str, Any], context: Dict[str, Any]
    ) -> Message:
        """Set monitoring threshold"""
        threshold_type = command.get("parameters", {}).get("type")
        threshold_value = command.get("parameters", {}).get("value")

        if not threshold_type or threshold_value is None:
            return Message(
                sender_role=self.role,
                content="Please specify threshold type and value.",
                metadata={"error": "Missing parameters"},
            )

        if threshold_type not in self.thresholds:
            return Message(
                sender_role=self.role,
                content=f"Unknown threshold type: {threshold_type}. Available: {', '.join(self.thresholds.keys())}",
                metadata={"error": "Unknown threshold type"},
            )

        try:
            value = float(threshold_value)
            old_value = self.thresholds[threshold_type]
            self.thresholds[threshold_type] = value

            content = (
                f"Threshold '{threshold_type}' updated from {old_value} to {value}."
            )
            metadata = {
                "threshold_type": threshold_type,
                "old_value": old_value,
                "new_value": value,
            }

        except ValueError:
            content = f"Invalid threshold value: {threshold_value}. Must be a number."
            metadata = {"error": "Invalid value"}

        return Message(sender_role=self.role, content=content, metadata=metadata)

    async def _monitor_agent_health(self):
        """Background task to monitor agent health"""
        while True:
            try:
                for agent_id, agent_info in self.agent_registry.items():
                    agent = agent_info["agent"]

                    # Check agent state
                    status = agent.get_status()
                    current_time = datetime.now()

                    # Update status history
                    agent_info["status_history"].append(
                        {"timestamp": current_time, "status": status["status"]}
                    )

                    # Trim history
                    if len(agent_info["status_history"]) > 100:
                        agent_info["status_history"] = agent_info["status_history"][
                            -100:
                        ]

                    # Check for issues
                    if status["status"] == "error":
                        self._create_alert(
                            agent_id=agent_id,
                            alert_type="agent_error",
                            message=f"Agent {agent.name} is in error state",
                            severity="high",
                        )

                    # Check response time
                    if agent_info["metrics"]["total_requests"] > 0:
                        avg_time = agent_info["metrics"]["avg_response_time"]
                        if avg_time > self.thresholds["response_time"]:
                            self._create_alert(
                                agent_id=agent_id,
                                alert_type="performance",
                                message=f"Agent {agent.name} has high response time: {avg_time:.2f}s",
                                severity="medium",
                            )

                    # Check error rate
                    total = agent_info["metrics"]["total_requests"]
                    failed = agent_info["metrics"]["failed_requests"]
                    if total > 10 and failed / total > self.thresholds["error_rate"]:
                        self._create_alert(
                            agent_id=agent_id,
                            alert_type="error_rate",
                            message=f"Agent {agent.name} has high error rate: {(failed/total*100):.1f}%",
                            severity="high",
                        )

                await asyncio.sleep(30)  # Check every 30 seconds

            except asyncio.CancelledError:
                break
            except Exception as e:
                logger.error(f"Agent monitoring error: {e}")
                await asyncio.sleep(60)

    async def _monitor_system_metrics(self):
        """Background task to monitor system metrics"""
        while True:
            try:
                metrics = await self.metrics_collector.get_system_metrics()

                # Check CPU usage
                cpu_percent = metrics.get("cpu_percent", 0)
                if cpu_percent > self.thresholds["cpu_usage"]:
                    self._create_alert(
                        agent_id="system",
                        alert_type="system_cpu",
                        message=f"High CPU usage: {cpu_percent:.1f}%",
                        severity="medium",
                    )

                # Check memory usage
                memory_percent = metrics.get("memory_percent", 0)
                if memory_percent > self.thresholds["memory_usage"]:
                    self._create_alert(
                        agent_id="system",
                        alert_type="system_memory",
                        message=f"High memory usage: {memory_percent:.1f}%",
                        severity="medium",
                    )

                await asyncio.sleep(60)  # Check every minute

            except asyncio.CancelledError:
                break
            except Exception as e:
                logger.error(f"System monitoring error: {e}")
                await asyncio.sleep(120)

    async def _check_alerts(self):
        """Background task to check and escalate alerts"""
        while True:
            try:
                # Check for unresolved high-severity alerts
                high_alerts = [
                    a
                    for a in self.alerts
                    if a.get("severity") == "high" and not a.get("resolved", False)
                ]

                if high_alerts and len(high_alerts) >= 3:
                    # Multiple high-severity alerts - create escalation
                    self._create_alert(
                        agent_id="system",
                        alert_type="escalation",
                        message=f"Multiple high-severity alerts ({len(high_alerts)}) require attention",
                        severity="critical",
                    )

                await asyncio.sleep(300)  # Check every 5 minutes

            except asyncio.CancelledError:
                break
            except Exception as e:
                logger.error(f"Alert checking error: {e}")
                await asyncio.sleep(600)

    def _check_agent_health(self, agent_info: Dict[str, Any]) -> bool:
        """Check if an agent is healthy"""
        metrics = agent_info["metrics"]

        # Check error rate
        total = metrics.get("total_requests", 0)
        if total > 0:
            error_rate = metrics.get("failed_requests", 0) / total
            if error_rate > self.thresholds["error_rate"]:
                return False

        # Check response time
        avg_time = metrics.get("avg_response_time", 0)
        if avg_time > self.thresholds["response_time"] * 2:  # 2x threshold
            return False

        return True

    def _create_alert(
        self, agent_id: str, alert_type: str, message: str, severity: str = "medium"
    ):
        """Create a new alert"""
        alert = {
            "alert_id": f"alert_{datetime.now().timestamp()}",
            "agent_id": agent_id,
            "type": alert_type,
            "message": message,
            "severity": severity,
            "timestamp": datetime.now().isoformat(),
            "resolved": False,
        }

        self.alerts.append(alert)

        # Trim alerts if too many
        if len(self.alerts) > self.max_alerts:
            self.alerts = self.alerts[-self.max_alerts :]

        logger.warning(f"Alert created: {alert_type} - {message}")
