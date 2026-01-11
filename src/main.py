# src/main.py
"""
Main entry point for the Beaver's Choice Paper Company Multi-Agent System.
Initializes and runs the complete agentic system.
"""
import asyncio
import signal
import sys
from contextlib import asynccontextmanager
from typing import Optional

import uvicorn
from fastapi import Depends, FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

# Import core components
from src.api.core.app import create_app
from src.config.agent_registry import agent_registry
from src.config.logging import ContextLogger, get_logger, setup_logging
from src.config.settings import Environment, settings
from src.core.exceptions import (
    AgentError,
    OrchestrationError,
    RAGError,
    RoutingError,
    StateError,
)

logger = get_logger(__name__)


class MultiAgentSystem:
    """Main multi-agent system orchestrator"""

    def __init__(self):
        self.app: Optional[FastAPI] = None
        self.shutdown_event = asyncio.Event()
        self.context_logger = ContextLogger("system")
        self.initialized = False

    async def initialize(self):
        """Initialize the complete multi-agent system"""
        if self.initialized:
            logger.warning("System already initialized")
            return

        logger.info(
            f"Initializing {settings.APP_NAME} v{settings.APP_VERSION}",
            environment=settings.ENVIRONMENT.value,
            debug=settings.DEBUG,
        )

        try:
            # Setup signal handlers
            self._setup_signal_handlers()

            # Create FastAPI application
            self.app = create_app()

            # Initialize core components
            await self._initialize_core_components()

            # Register agents
            await self._register_agents()

            # Start background tasks
            await self._start_background_tasks()

            self.initialized = True

            logger.info("Multi-agent system initialized successfully")

        except Exception as e:
            logger.error(f"Failed to initialize system: {e}", error=e)
            raise

    def _setup_signal_handlers(self):
        """Setup signal handlers for graceful shutdown"""
        signal.signal(signal.SIGINT, self._handle_shutdown_signal)
        signal.signal(signal.SIGTERM, self._handle_shutdown_signal)

    def _handle_shutdown_signal(self, signum, frame):
        """Handle shutdown signals"""
        logger.info(f"Received shutdown signal {signum}")
        self.shutdown_event.set()

    async def _initialize_core_components(self):
        """Initialize core system components"""
        logger.info("Initializing core components...")

        # Database connections
        from src.database.core.database import AsyncDatabase

        self.db_manager = AsyncDatabase()
        await self.db_manager.connect()

        # State management
        from src.state_management.store.redis_store import RedisStateStore

        self.state_store = RedisStateStore()
        await self.state_store.connect()

        # RAG system
        from src.rag.core.multi_agent_rag import MultiAgentRAG

        self.rag_system = MultiAgentRAG()
        await self.rag_system.initialize()

        # Routing system
        from src.routing.core.router import Router

        self.router = Router()
        await self.router.initialize()

        # Orchestration system
        from src.orchestration.manager.orchestrator import Orchestrator

        self.orchestrator = Orchestrator()
        await self.orchestrator.initialize()

        logger.info("Core components initialized")

    async def _register_agents(self):
        """Register all agents with the registry"""
        logger.info("Registering agents...")

        # Import agent factories
        from src.agents.base.base_agent import BaseAgentFactory
        from src.agents.management.orchestration_agent import OrchestrationAgent
        from src.agents.management.routing_agent import RoutingAgent
        from src.agents.management.supervisor_agent import SupervisorAgent

        # Register management agents
        routing_agent = RoutingAgent()
        await routing_agent.initialize()
        await agent_registry.register_agent(
            agent_id=routing_agent.agent_id,
            name="RoutingAgent",
            description="Intelligent request router",
            capabilities=routing_agent.get_capabilities(),
            instance=routing_agent,
            priority=10,
        )

        orchestration_agent = OrchestrationAgent()
        await orchestration_agent.initialize()
        await agent_registry.register_agent(
            agent_id=orchestration_agent.agent_id,
            name="OrchestrationAgent",
            description="Workflow orchestrator",
            capabilities=orchestration_agent.get_capabilities(),
            instance=orchestration_agent,
            priority=9,
        )

        supervisor_agent = SupervisorAgent()
        await supervisor_agent.initialize()
        await agent_registry.register_agent(
            agent_id=supervisor_agent.agent_id,
            name="SupervisorAgent",
            description="Agent supervisor and monitor",
            capabilities=supervisor_agent.get_capabilities(),
            instance=supervisor_agent,
            priority=8,
        )

        logger.info(f"Registered {len(agent_registry.agents)} agents")

    async def _start_background_tasks(self):
        """Start background maintenance tasks"""
        logger.info("Starting background tasks...")

        # Health check task
        self.health_check_task = asyncio.create_task(self._run_health_checks())

        # State cleanup task
        self.state_cleanup_task = asyncio.create_task(self._run_state_cleanup())

        # Agent monitoring task
        self.agent_monitoring_task = asyncio.create_task(self._monitor_agents())

        logger.info("Background tasks started")

    async def _run_health_checks(self):
        """Run periodic health checks"""
        while not self.shutdown_event.is_set():
            try:
                await asyncio.sleep(30)  # Run every 30 seconds

                # Run agent health checks
                await agent_registry.run_health_checks()

                # Check system health
                system_health = await agent_registry.get_system_health()

                if system_health["health_status"] != "healthy":
                    logger.warning("System health degraded", **system_health)

            except Exception as e:
                logger.error(f"Health check failed: {e}", error=e)

    async def _run_state_cleanup(self):
        """Clean up old state data"""
        while not self.shutdown_event.is_set():
            try:
                await asyncio.sleep(3600)  # Run every hour

                await self.state_store.cleanup_old_states(
                    max_age_hours=settings.STATE_CLEANUP_INTERVAL_HOURS
                )

                logger.debug("State cleanup completed")

            except Exception as e:
                logger.error(f"State cleanup failed: {e}", error=e)

    async def _monitor_agents(self):
        """Monitor agent performance and health"""
        while not self.shutdown_event.is_set():
            try:
                await asyncio.sleep(60)  # Run every minute

                agents = await agent_registry.get_all_agents()
                for agent in agents:
                    # Update performance metrics
                    if agent.instance and hasattr(
                        agent.instance, "get_performance_metrics"
                    ):
                        metrics = agent.instance.get_performance_metrics()
                        # Store metrics for analysis
                        pass

                logger.debug("Agent monitoring completed")

            except Exception as e:
                logger.error(f"Agent monitoring failed: {e}", error=e)

    async def shutdown(self):
        """Gracefully shutdown the system"""
        logger.info("Shutting down multi-agent system...")

        # Cancel background tasks
        if hasattr(self, "health_check_task"):
            self.health_check_task.cancel()

        if hasattr(self, "state_cleanup_task"):
            self.state_cleanup_task.cancel()

        if hasattr(self, "agent_monitoring_task"):
            self.agent_monitoring_task.cancel()

        # Shutdown core components
        if hasattr(self, "db_manager"):
            await self.db_manager.disconnect()

        if hasattr(self, "state_store"):
            await self.state_store.disconnect()

        if hasattr(self, "rag_system"):
            await self.rag_system.shutdown()

        if hasattr(self, "router"):
            await self.router.shutdown()

        if hasattr(self, "orchestrator"):
            await self.orchestrator.shutdown()

        # Unregister all agents
        agents = await agent_registry.get_all_agents()
        for agent in agents:
            await agent_registry.unregister_agent(agent.metadata.agent_id)

        logger.info("Multi-agent system shutdown complete")

    def run(self):
        """Run the application"""
        try:
            # Create event loop
            loop = asyncio.new_event_loop()
            asyncio.set_event_loop(loop)

            # Initialize system
            loop.run_until_complete(self.initialize())

            # Run FastAPI application
            if self.app:
                uvicorn.run(
                    app=self.app,
                    host=settings.HOST,
                    port=settings.PORT,
                    reload=settings.RELOAD and settings.is_development,
                    workers=settings.WORKERS if not settings.RELOAD else 1,
                    log_level=settings.LOG_LEVEL.lower(),
                    access_log=False,  # We use structured logging
                )

            # Wait for shutdown signal
            loop.run_until_complete(self.shutdown_event.wait())

        except KeyboardInterrupt:
            logger.info("Received keyboard interrupt")
        except Exception as e:
            logger.error(f"Fatal error: {e}", error=e)
            sys.exit(1)
        finally:
            # Clean shutdown
            loop.run_until_complete(self.shutdown())
            loop.close()


# Global system instance
system = MultiAgentSystem()


def main():
    """Main entry point"""
    # Setup logging
    setup_logging()

    # Run system
    system.run()


if __name__ == "__main__":
    main()
