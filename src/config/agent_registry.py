# src/config/agent_registry.py
"""
Agent registry for managing and discovering agents in the system.
Supports dynamic registration, capability discovery, and agent health monitoring.
"""
import asyncio
import uuid
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from enum import Enum
from typing import Any, Callable, Dict, List, Optional, Set

from src.config.logging import AgentLogger, get_logger
from src.config.settings import settings

logger = get_logger(__name__)


class AgentStatus(str, Enum):
    """Agent status enumeration"""

    INITIALIZING = "initializing"
    READY = "ready"
    BUSY = "busy"
    ERROR = "error"
    OFFLINE = "offline"
    MAINTENANCE = "maintenance"


class AgentCapability(str, Enum):
    """Standard agent capabilities"""

    # Sales capabilities
    PRODUCT_RECOMMENDATION = "product_recommendation"
    PRICING_QUOTE = "pricing_quote"
    NEGOTIATION = "negotiation"
    ORDER_PROCESSING = "order_processing"
    UPSELL_CROSS_SELL = "upsell_cross_sell"

    # Support capabilities
    CUSTOMER_SUPPORT = "customer_support"
    TECHNICAL_SUPPORT = "technical_support"
    COMPLAINT_HANDLING = "complaint_handling"
    ESCALATION = "escalation"

    # Operations capabilities
    INVENTORY_CHECK = "inventory_check"
    LOGISTICS_PLANNING = "logistics_planning"
    COMPLIANCE_CHECK = "compliance_check"
    QUALITY_ASSURANCE = "quality_assurance"

    # Finance capabilities
    BILLING = "billing"
    CREDIT_CHECK = "credit_check"
    INVOICE_GENERATION = "invoice_generation"
    PAYMENT_PROCESSING = "payment_processing"

    # RAG capabilities
    DOCUMENT_RETRIEVAL = "document_retrieval"
    KNOWLEDGE_SYNTHESIS = "knowledge_synthesis"
    MARKET_RESEARCH = "market_research"
    COMPETITOR_ANALYSIS = "competitor_analysis"

    # General capabilities
    DATA_ANALYSIS = "data_analysis"
    REPORT_GENERATION = "report_generation"
    DECISION_SUPPORT = "decision_support"
    MULTI_LANGUAGE = "multi_language"


@dataclass
class AgentMetadata:
    """Metadata for registered agents"""

    agent_id: str
    name: str
    description: str
    version: str = "1.0.0"
    author: str = "Beaver's Choice Paper Company"
    created_at: datetime = field(default_factory=datetime.now)
    last_seen: datetime = field(default_factory=datetime.now)
    tags: Set[str] = field(default_factory=set)
    config: Dict[str, Any] = field(default_factory=dict)


@dataclass
class AgentHealth:
    """Agent health status"""

    status: AgentStatus = AgentStatus.INITIALIZING
    last_heartbeat: datetime = field(default_factory=datetime.now)
    uptime_seconds: float = 0.0
    total_requests: int = 0
    successful_requests: int = 0
    failed_requests: int = 0
    average_response_time_ms: float = 0.0
    last_error: Optional[str] = None
    error_count: int = 0
    resource_usage: Dict[str, float] = field(default_factory=dict)


@dataclass
class AgentRegistration:
    """Complete agent registration"""

    metadata: AgentMetadata
    capabilities: Set[AgentCapability]
    health: AgentHealth
    instance: Optional[Any] = None
    endpoint: Optional[str] = None
    priority: int = 5  # 1-10, higher is more important
    load_factor: float = 1.0  # Current load (0.0-1.0)
    max_concurrent_tasks: int = 10


class AgentRegistry:
    """Central registry for managing agents"""

    def __init__(self):
        self.agents: Dict[str, AgentRegistration] = {}
        self.capability_index: Dict[AgentCapability, Set[str]] = defaultdict(set)
        self.name_index: Dict[str, str] = {}  # name -> agent_id
        self.agent_loggers: Dict[str, AgentLogger] = {}

        # Performance tracking
        self.request_counters: Dict[str, int] = defaultdict(int)
        self.response_times: Dict[str, List[float]] = defaultdict(list)

        # Lock for thread-safe operations
        self._lock = asyncio.Lock()

        # Health check settings
        self.health_check_interval = 30  # seconds
        self.max_heartbeat_interval = 60  # seconds

        logger.info("Agent registry initialized")

    async def clear_agent_caches(self, agent_id: Optional[str] = None) -> bool:
        """Clear caches for a specific agent or all agents"""
        async with self._lock:
            try:
                if agent_id:
                    # Clear cache for specific agent
                    if agent_id not in self.agents:
                        logger.warning(f"Agent {agent_id} not found for cache clear")
                        return False

                    agent = self.agents[agent_id]

                    # Clear agent-specific caches
                    if agent_id in self.response_times:
                        self.response_times[agent_id].clear()

                    if agent_id in self.request_counters:
                        self.request_counters[agent_id] = 0

                    # Clear agent instance cache if it has clear_cache method
                    if agent.instance and hasattr(agent.instance, "clear_cache"):
                        await agent.instance.clear_cache()

                    logger.info(
                        f"Cleared cache for agent {agent.metadata.name}",
                        agent_id=agent_id,
                        agent_name=agent.metadata.name,
                    )

                else:
                    # Clear all agent caches
                    self.response_times.clear()
                    self.request_counters.clear()

                    # Clear cache for each agent instance
                    for agent_id, agent in self.agents.items():
                        if agent.instance and hasattr(agent.instance, "clear_cache"):
                            try:
                                await agent.instance.clear_cache()
                            except Exception as e:
                                logger.warning(
                                    f"Failed to clear cache for agent {agent.metadata.name}: {str(e)}",
                                    agent_id=agent_id,
                                    error=str(e),
                                )

                    logger.info("Cleared caches for all agents")

                return True

            except Exception as e:
                logger.error(
                    f"Failed to clear agent caches: {str(e)}",
                    agent_id=agent_id,
                    error=str(e),
                )
                return False

    async def restart_agent(self, agent_id: str) -> bool:
        """Restart an agent by reinitializing it"""
        async with self._lock:
            if agent_id not in self.agents:
                logger.warning(f"Agent {agent_id} not found for restart")
                return False

            agent = self.agents[agent_id]
            old_status = agent.health.status

            try:
                # Set status to maintenance during restart
                agent.health.status = AgentStatus.MAINTENANCE

                logger.info(
                    f"Restarting agent {agent.metadata.name}",
                    agent_id=agent_id,
                    agent_name=agent.metadata.name,
                )

                # Reset health metrics
                agent.health.error_count = 0
                agent.health.last_error = None
                agent.load_factor = 0.0

                # Reinitialize agent instance if present
                if agent.instance and hasattr(agent.instance, "shutdown"):
                    await agent.instance.shutdown()

                if agent.instance and hasattr(agent.instance, "initialize"):
                    await agent.instance.initialize()

                # Update status to ready
                agent.health.status = AgentStatus.READY
                agent.health.last_heartbeat = datetime.now()
                agent.metadata.last_seen = datetime.now()

                logger.info(
                    f"Successfully restarted agent {agent.metadata.name}",
                    agent_id=agent_id,
                    agent_name=agent.metadata.name,
                )

                return True

            except Exception as e:
                agent.health.status = AgentStatus.ERROR
                agent.health.last_error = str(e)
                agent.health.error_count += 1

                logger.error(
                    f"Failed to restart agent {agent.metadata.name}: {str(e)}",
                    agent_id=agent_id,
                    agent_name=agent.metadata.name,
                    error=str(e),
                )

                return False

    async def execute_task(
        self,
        capability: AgentCapability,
        task_data: Dict[str, Any],
        timeout: Optional[float] = None,
        min_priority: int = 1,
        max_load: float = 0.8,
    ) -> Optional[Dict[str, Any]]:
        """Execute a task using an available agent with the specified capability"""
        # Find suitable agents
        agents = await self.find_agents_by_capability(
            capability=capability,
            min_priority=min_priority,
            max_load=max_load,
        )

        if not agents:
            logger.warning(
                f"No available agents found for capability: {capability.value}",
                capability=capability.value,
            )
            return None

        # Select the best agent (first in sorted list)
        selected_agent = agents[0]
        agent_id = selected_agent.metadata.agent_id

        try:
            # Update metrics
            self.request_counters[agent_id] += 1
            start_time = datetime.now()

            # Execute task
            logger.info(
                f"Executing task with agent {selected_agent.metadata.name}",
                agent_id=agent_id,
                agent_name=selected_agent.metadata.name,
                capability=capability.value,
            )

            # Check if agent instance has execute method
            if selected_agent.instance and hasattr(selected_agent.instance, "execute"):
                result = await asyncio.wait_for(
                    selected_agent.instance.execute(task_data),
                    timeout=timeout,
                )
            else:
                logger.error(
                    f"Agent {selected_agent.metadata.name} has no execute method",
                    agent_id=agent_id,
                )
                return None

            # Calculate response time
            response_time_ms = (datetime.now() - start_time).total_seconds() * 1000

            # Update health metrics
            await self.update_agent_health(
                agent_id=agent_id,
                success=True,
                response_time_ms=response_time_ms,
            )

            logger.info(
                f"Task completed successfully by agent {selected_agent.metadata.name}",
                agent_id=agent_id,
                agent_name=selected_agent.metadata.name,
                response_time_ms=response_time_ms,
            )

            return result

        except asyncio.TimeoutError:
            logger.error(
                f"Task timeout for agent {selected_agent.metadata.name}",
                agent_id=agent_id,
                agent_name=selected_agent.metadata.name,
            )
            await self.update_agent_health(
                agent_id=agent_id,
                success=False,
                error="Task timeout",
            )
            return None

        except Exception as e:
            logger.error(
                f"Task execution failed for agent {selected_agent.metadata.name}: {str(e)}",
                agent_id=agent_id,
                agent_name=selected_agent.metadata.name,
                error=str(e),
            )
            await self.update_agent_health(
                agent_id=agent_id,
                success=False,
                error=str(e),
            )
            return None

    async def register_agent(
        self,
        agent_id: str,
        name: str,
        description: str,
        capabilities: List[AgentCapability],
        instance: Optional[Any] = None,
        endpoint: Optional[str] = None,
        priority: int = 5,
        tags: Optional[List[str]] = None,
        config: Optional[Dict[str, Any]] = None,
    ) -> bool:
        """Register a new agent"""
        async with self._lock:
            if agent_id in self.agents:
                logger.warning(f"Agent {agent_id} already registered")
                return False

            if name in self.name_index:
                logger.warning(f"Agent name {name} already exists")
                return False

            # Create metadata
            metadata = AgentMetadata(
                agent_id=agent_id,
                name=name,
                description=description,
                tags=set(tags or []),
                config=config or {},
            )

            # Create health status
            health = AgentHealth(status=AgentStatus.READY)

            # Create registration
            registration = AgentRegistration(
                metadata=metadata,
                capabilities=set(capabilities),
                health=health,
                instance=instance,
                endpoint=endpoint,
                priority=priority,
            )

            # Store agent
            self.agents[agent_id] = registration
            self.name_index[name] = agent_id

            # Update capability index
            for capability in capabilities:
                self.capability_index[capability].add(agent_id)

            # Create agent logger
            self.agent_loggers[agent_id] = AgentLogger(agent_id, name)

            logger.info(
                f"Registered agent: {name} ({agent_id}) with capabilities: {capabilities}",
                agent_id=agent_id,
                agent_name=name,
                capabilities=[c.value for c in capabilities],
            )

            return True

    async def deploy_agent(
        self,
        agent_id: str,
        target_environment: str = "production",
    ) -> bool:
        """Deploy an agent to a specific environment"""
        async with self._lock:
            if agent_id not in self.agents:
                logger.warning(f"Agent {agent_id} not found for deployment")
                return False

            agent = self.agents[agent_id]

            # Update status to initializing during deployment
            agent.health.status = AgentStatus.INITIALIZING

            try:
                # Log deployment start
                logger.info(
                    f"Deploying agent {agent.metadata.name} to {target_environment}",
                    agent_id=agent_id,
                    agent_name=agent.metadata.name,
                    environment=target_environment,
                )

                # Update agent config with environment
                agent.metadata.config["environment"] = target_environment
                agent.metadata.config["deployed_at"] = datetime.now().isoformat()

                # Initialize agent instance if present
                if agent.instance and hasattr(agent.instance, "initialize"):
                    await agent.instance.initialize()

                # Set status to ready
                agent.health.status = AgentStatus.READY
                agent.metadata.last_seen = datetime.now()

                logger.info(
                    f"Successfully deployed agent {agent.metadata.name}",
                    agent_id=agent_id,
                    agent_name=agent.metadata.name,
                    environment=target_environment,
                )

                return True

            except Exception as e:
                agent.health.status = AgentStatus.ERROR
                agent.health.last_error = str(e)
                agent.health.error_count += 1

                logger.error(
                    f"Failed to deploy agent {agent.metadata.name}: {str(e)}",
                    agent_id=agent_id,
                    agent_name=agent.metadata.name,
                    error=str(e),
                )

                return False

    async def update_agent_status(
        self,
        agent_id: str,
        status: AgentStatus,
    ) -> bool:
        """Update agent status"""
        async with self._lock:
            if agent_id not in self.agents:
                logger.warning(f"Agent {agent_id} not found")
                return False

            agent = self.agents[agent_id]
            old_status = agent.health.status
            agent.health.status = status
            agent.metadata.last_seen = datetime.now()

            logger.info(
                f"Agent {agent.metadata.name} status updated: {old_status.value} -> {status.value}",
                agent_id=agent_id,
                agent_name=agent.metadata.name,
                old_status=old_status.value,
                new_status=status.value,
            )

            return True

    async def get_all_agents_status(self) -> List[Dict[str, Any]]:
        """Get status for all registered agents"""
        async with self._lock:
            return [
                {
                    "agent_id": agent_id,
                    "name": agent.metadata.name,
                    "status": agent.health.status.value,
                    "capabilities": [c.value for c in agent.capabilities],
                    "priority": agent.priority,
                    "load_factor": agent.load_factor,
                    "health": {
                        "uptime_seconds": agent.health.uptime_seconds,
                        "total_requests": agent.health.total_requests,
                        "successful_requests": agent.health.successful_requests,
                        "failed_requests": agent.health.failed_requests,
                        "average_response_time_ms": agent.health.average_response_time_ms,
                        "error_count": agent.health.error_count,
                    },
                    "last_seen": agent.metadata.last_seen.isoformat(),
                }
                for agent_id, agent in self.agents.items()
            ]

    async def unregister_agent(self, agent_id: str) -> bool:
        """Unregister an agent"""
        async with self._lock:
            if agent_id not in self.agents:
                return False

            agent = self.agents[agent_id]

            # Remove from indexes
            for capability in agent.capabilities:
                self.capability_index[capability].discard(agent_id)

            if agent.metadata.name in self.name_index:
                del self.name_index[agent.metadata.name]

            # Remove agent
            del self.agents[agent_id]

            if agent_id in self.agent_loggers:
                del self.agent_loggers[agent_id]

            logger.info(f"Unregistered agent: {agent.metadata.name} ({agent_id})")
            return True

    async def find_agents_by_capability(
        self,
        capability: AgentCapability,
        min_priority: int = 1,
        max_load: float = 0.8,
        required_tags: Optional[List[str]] = None,
    ) -> List[AgentRegistration]:
        """Find agents with specific capability"""
        async with self._lock:
            agent_ids = self.capability_index.get(capability, set())
            agents = []

            for agent_id in agent_ids:
                agent = self.agents.get(agent_id)
                if not agent:
                    continue

                # Check filters
                if agent.priority < min_priority:
                    continue

                if agent.load_factor > max_load:
                    continue

                if required_tags and not all(
                    tag in agent.metadata.tags for tag in required_tags
                ):
                    continue

                # Check health
                if agent.health.status != AgentStatus.READY:
                    continue

                agents.append(agent)

            # Sort by priority and load
            agents.sort(key=lambda x: (x.priority, -x.load_factor), reverse=True)

            return agents

    async def get_agent_by_id(self, agent_id: str) -> Optional[AgentRegistration]:
        """Get agent by ID"""
        async with self._lock:
            return self.agents.get(agent_id)

    async def execute_task(
        self,
        capability: AgentCapability,
        task_data: Dict[str, Any],
        timeout: Optional[float] = None,
        min_priority: int = 1,
        max_load: float = 0.8,
    ) -> Optional[Dict[str, Any]]:
        """Execute a task using an available agent with the specified capability"""
        # Find suitable agents
        agents = await self.find_agents_by_capability(
            capability=capability,
            min_priority=min_priority,
            max_load=max_load,
        )

        if not agents:
            logger.warning(
                f"No available agents found for capability: {capability.value}",
                capability=capability.value,
            )
            return None

        # Select the best agent (first in sorted list)
        selected_agent = agents[0]
        agent_id = selected_agent.metadata.agent_id

        try:
            # Update metrics
            self.request_counters[agent_id] += 1
            start_time = datetime.now()

            # Execute task
            logger.info(
                f"Executing task with agent {selected_agent.metadata.name}",
                agent_id=agent_id,
                agent_name=selected_agent.metadata.name,
                capability=capability.value,
            )

            # Check if agent instance has execute method
            if selected_agent.instance and hasattr(selected_agent.instance, "execute"):
                result = await asyncio.wait_for(
                    selected_agent.instance.execute(task_data),
                    timeout=timeout,
                )
            else:
                logger.error(
                    f"Agent {selected_agent.metadata.name} has no execute method",
                    agent_id=agent_id,
                )
                return None

            # Calculate response time
            response_time_ms = (datetime.now() - start_time).total_seconds() * 1000

            # Update health metrics
            await self.update_agent_health(
                agent_id=agent_id,
                success=True,
                response_time_ms=response_time_ms,
            )

            logger.info(
                f"Task completed successfully by agent {selected_agent.metadata.name}",
                agent_id=agent_id,
                agent_name=selected_agent.metadata.name,
                response_time_ms=response_time_ms,
            )

            return result

        except asyncio.TimeoutError:
            logger.error(
                f"Task timeout for agent {selected_agent.metadata.name}",
                agent_id=agent_id,
                agent_name=selected_agent.metadata.name,
            )
            await self.update_agent_health(
                agent_id=agent_id,
                success=False,
                error="Task timeout",
            )
            return None

        except Exception as e:
            logger.error(
                f"Task execution failed for agent {selected_agent.metadata.name}: {str(e)}",
                agent_id=agent_id,
                agent_name=selected_agent.metadata.name,
                error=str(e),
            )
            await self.update_agent_health(
                agent_id=agent_id,
                success=False,
                error=str(e),
            )
            return None

    async def get_agent_by_name(self, name: str) -> Optional[AgentRegistration]:
        """Get agent by name"""
        async with self._lock:
            agent_id = self.name_index.get(name)
            if agent_id:
                return self.agents.get(agent_id)
            return None

    async def update_agent_health(
        self,
        agent_id: str,
        status: Optional[AgentStatus] = None,
        success: Optional[bool] = None,
        response_time_ms: Optional[float] = None,
        error: Optional[str] = None,
    ) -> bool:
        """Update agent health status"""
        async with self._lock:
            if agent_id not in self.agents:
                return False

            agent = self.agents[agent_id]
            health = agent.health

            # Update status
            if status:
                health.status = status

            # Update heartbeat
            health.last_heartbeat = datetime.now()

            # Update metrics
            if success is not None:
                health.total_requests += 1
                if success:
                    health.successful_requests += 1
                else:
                    health.failed_requests += 1
                    health.error_count += 1
                    health.last_error = error

            # Update response time
            if response_time_ms is not None:
                self.response_times[agent_id].append(response_time_ms)
                # Keep last 100 samples
                if len(self.response_times[agent_id]) > 100:
                    self.response_times[agent_id].pop(0)

                # Calculate average
                if self.response_times[agent_id]:
                    health.average_response_time_ms = sum(
                        self.response_times[agent_id]
                    ) / len(self.response_times[agent_id])

            # Calculate uptime
            uptime = (datetime.now() - agent.metadata.created_at).total_seconds()
            health.uptime_seconds = uptime

            # Update load factor (simplified)
            if agent.instance and hasattr(agent.instance, "get_current_load"):
                try:
                    agent.load_factor = agent.instance.get_current_load()
                except:
                    agent.load_factor = 0.0

            return True

    async def get_agent_logger(self, agent_id: str) -> Optional[AgentLogger]:
        """Get agent-specific logger"""
        async with self._lock:
            return self.agent_loggers.get(agent_id)

    async def get_all_agents(self) -> List[AgentRegistration]:
        """Get all registered agents"""
        async with self._lock:
            return list(self.agents.values())

    async def get_agent_status(self, agent_id: str) -> Optional[Dict[str, Any]]:
        """Get detailed agent status"""
        async with self._lock:
            agent = self.agents.get(agent_id)
            if not agent:
                return None

            return {
                "agent_id": agent_id,
                "name": agent.metadata.name,
                "status": agent.health.status.value,
                "capabilities": [c.value for c in agent.capabilities],
                "priority": agent.priority,
                "load_factor": agent.load_factor,
                "health": {
                    "uptime_seconds": agent.health.uptime_seconds,
                    "total_requests": agent.health.total_requests,
                    "successful_requests": agent.health.successful_requests,
                    "failed_requests": agent.health.failed_requests,
                    "average_response_time_ms": agent.health.average_response_time_ms,
                    "last_error": agent.health.last_error,
                    "error_count": agent.health.error_count,
                },
                "metadata": {
                    "description": agent.metadata.description,
                    "version": agent.metadata.version,
                    "tags": list(agent.metadata.tags),
                    "created_at": agent.metadata.created_at.isoformat(),
                    "last_seen": agent.metadata.last_seen.isoformat(),
                },
            }

    async def check_agent_health(self, agent_id: str) -> bool:
        """Check if agent is healthy"""
        async with self._lock:
            agent = self.agents.get(agent_id)
            if not agent:
                return False

            # Check if agent is ready
            if agent.health.status != AgentStatus.READY:
                return False

            # Check heartbeat
            time_since_heartbeat = (
                datetime.now() - agent.health.last_heartbeat
            ).total_seconds()
            if time_since_heartbeat > self.max_heartbeat_interval:
                agent.health.status = AgentStatus.OFFLINE
                return False

            # Check error rate
            if agent.health.total_requests > 0:
                error_rate = agent.health.failed_requests / agent.health.total_requests
                if error_rate > 0.5:  # 50% error rate threshold
                    return False

            return True

    async def run_health_checks(self):
        """Run periodic health checks on all agents"""
        async with self._lock:
            for agent_id, agent in self.agents.items():
                is_healthy = await self.check_agent_health(agent_id)

                if not is_healthy and agent.health.status == AgentStatus.READY:
                    agent.health.status = AgentStatus.ERROR
                    logger.warning(
                        f"Agent {agent.metadata.name} marked as unhealthy",
                        agent_id=agent_id,
                        agent_name=agent.metadata.name,
                    )

    async def get_system_health(self) -> Dict[str, Any]:
        """Get overall system health"""
        async with self._lock:
            total_agents = len(self.agents)
            ready_agents = sum(
                1
                for agent in self.agents.values()
                if agent.health.status == AgentStatus.READY
            )

            error_rate = 0.0
            if total_agents > 0:
                error_rate = (total_agents - ready_agents) / total_agents

            return {
                "total_agents": total_agents,
                "ready_agents": ready_agents,
                "error_rate": error_rate,
                "health_status": "healthy" if error_rate < 0.3 else "degraded",
                "timestamp": datetime.now().isoformat(),
            }


# Global registry instance
agent_registry = AgentRegistry()
