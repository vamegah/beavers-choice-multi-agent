# src/database/core/database.py
"""
Async database connection and session management.
"""
import asyncio
import logging
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from typing import AsyncGenerator, Optional

from sqlalchemy import event, text
from sqlalchemy.engine import Engine
from sqlalchemy.exc import OperationalError, SQLAlchemyError
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.pool import AsyncAdaptedQueuePool

from src.config import settings
from src.config.logging import get_logger
from src.utils.resilience.circuit_breaker import CircuitBreaker
from src.utils.resilience.retry import RetryConfig
from src.utils.resilience.retry import async_retry_with_backoff as async_retry

logger = get_logger(__name__)


class AsyncDatabase:
    """
    Async database connection manager with connection pooling, retry logic,
    and circuit breaker pattern for resilience.
    """

    def __init__(
        self,
        database_url: Optional[str] = None,
        pool_size: int = 20,
        max_overflow: int = 10,
        pool_timeout: int = 30,
        pool_recycle: int = 3600,
        echo: bool = False,
        **kwargs,
    ):
        self.database_url = database_url or settings.DATABASE_URL
        self.pool_size = pool_size
        self.max_overflow = max_overflow
        self.pool_timeout = pool_timeout
        self.pool_recycle = pool_recycle
        self.echo = echo or settings.DEBUG
        self.engine: Optional[AsyncEngine] = None
        self.session_factory: Optional[async_sessionmaker] = None

        # Import CircuitBreakerConfig for proper initialization
        from src.utils.resilience.circuit_breaker import CircuitBreakerConfig

        circuit_config = CircuitBreakerConfig(
            failure_threshold=5, reset_timeout=30.0, name="database"
        )
        self.circuit_breaker = CircuitBreaker(circuit_config)

        # Connection statistics
        self.stats = {
            "connections_created": 0,
            "connections_returned": 0,
            "transactions_started": 0,
            "transactions_committed": 0,
            "transactions_rolled_back": 0,
            "last_error": None,
            "last_error_time": None,
        }

    async def get_db_connection(self) -> AsyncEngine:
        """
        Get a raw database connection from the pool.

        Returns:
            AsyncEngine: Database engine connection
        """
        if not self.engine:
            raise RuntimeError("Database not connected. Call connect() first.")

        return self.engine.connect()

    async def connect(self) -> bool:
        """
        Initialize database connection pool.

        Returns:
            bool: True if connection successful, False otherwise
        """
        try:
            logger.info(f"Connecting to database: {self._masked_url()}")

            # Create async engine with connection pooling
            self.engine = create_async_engine(
                self.database_url,
                poolclass=AsyncAdaptedQueuePool,
                pool_size=self.pool_size,
                max_overflow=self.max_overflow,
                pool_timeout=self.pool_timeout,
                pool_recycle=self.pool_recycle,
                echo=self.echo,
                future=True,
                connect_args={
                    "server_settings": {
                        "application_name": "beavers_choice_multi_agent",
                        "jit": "off",
                    }
                },
            )

            # Add event listeners for connection tracking
            self._add_event_listeners()

            # Create session factory
            self.session_factory = async_sessionmaker(
                self.engine,
                class_=AsyncSession,
                expire_on_commit=False,
                autoflush=False,
            )

            # Test connection
            await self._test_connection()

            logger.info(
                f"Database connection pool initialized. Pool size: {self.pool_size}"
            )
            return True

        except Exception as e:
            logger.error(f"Failed to connect to database: {e}")
            self.stats["last_error"] = str(e)
            self.stats["last_error_time"] = datetime.now(timezone.utc).isoformat()
            return False

    async def disconnect(self) -> bool:
        """
        Close all database connections.

        Returns:
            bool: True if disconnection successful, False otherwise
        """
        try:
            if self.engine:
                await self.engine.dispose()
                self.engine = None
                self.session_factory = None
                logger.info("Database connections closed")
                return True
            return True
        except Exception as e:
            logger.error(f"Error disconnecting from database: {e}")
            return False

    @asynccontextmanager
    async def session(self) -> AsyncGenerator[AsyncSession, None]:
        """
        Get a database session with automatic cleanup.

        Yields:
            AsyncSession: Database session
        """
        if not self.session_factory:
            raise RuntimeError("Database not connected. Call connect() first.")

        session: Optional[AsyncSession] = None
        try:
            # Use retry logic for transient failures
            @async_retry(
                RetryConfig(
                    max_retries=3,
                    base_delay=0.1,
                    retry_on_exceptions=(OperationalError,),
                )
            )
            async def create_session():
                nonlocal session
                self.stats["transactions_started"] += 1
                session = self.session_factory()
                return session

            session = await create_session()
            yield session

            # Commit if no exception
            await session.commit()
            self.stats["transactions_committed"] += 1

        except SQLAlchemyError as e:
            if session:
                await session.rollback()
                self.stats["transactions_rolled_back"] += 1
            logger.error(f"Database session error: {e}")
            raise
        finally:
            if session:
                await session.close()

    @asynccontextmanager
    async def transaction(self) -> AsyncGenerator[AsyncSession, None]:
        """
        Get a database session with explicit transaction control.

        Yields:
            AsyncSession: Database session with transaction
        """
        async with self.session() as session:
            try:
                # Begin nested transaction for better control
                await session.begin_nested()
                yield session
                await session.commit()
            except Exception:
                await session.rollback()
                raise

    @async_retry(RetryConfig(max_retries=3, base_delay=0.5))
    async def execute_raw(self, query: str, **params) -> list:
        """
        Execute raw SQL query.

        Args:
            query: SQL query string
            **params: Query parameters

        Returns:
            list: Query results
        """
        async with self.session() as session:
            result = await session.execute(text(query), params)
            return result.fetchall()

    async def health_check(self) -> dict:
        """
        Perform database health check.

        Returns:
            dict: Health status and metrics
        """
        health_status = {
            "connected": False,
            "latency_ms": None,
            "pool_status": None,
            "error": None,
            "timestamp": datetime.now(timezone.utc).isoformat(),
        }

        try:
            if not self.engine:
                health_status["error"] = "Engine not initialized"
                return health_status

            # Test connection with timeout
            start_time = asyncio.get_event_loop().time()

            async with self.session() as session:
                result = await session.execute(text("SELECT 1"))
                test_result = result.scalar()

                end_time = asyncio.get_event_loop().time()
                latency_ms = (end_time - start_time) * 1000

                if test_result == 1:
                    health_status["connected"] = True
                    health_status["latency_ms"] = round(latency_ms, 2)

                    # Get pool status
                    pool = self.engine.pool
                    health_status["pool_status"] = {
                        "size": pool.size(),
                        "checked_in": pool.checkedin(),
                        "checked_out": pool.checkedout(),
                        "overflow": pool.overflow(),
                        "connections": pool.checkedin() + pool.checkedout(),
                    }
                else:
                    health_status["error"] = "Health check query failed"

        except Exception as e:
            health_status["error"] = str(e)
            logger.error(f"Database health check failed: {e}")

        return health_status

    async def get_stats(self) -> dict:
        """
        Get database connection statistics.

        Returns:
            dict: Connection and transaction statistics
        """
        pool_stats = {}
        if self.engine:
            pool = self.engine.pool
            pool_stats = {
                "pool_size": pool.size(),
                "checked_in": pool.checkedin(),
                "checked_out": pool.checkedout(),
                "overflow": pool.overflow(),
                "connections": pool.checkedin() + pool.checkedout(),
            }

        return {
            **self.stats,
            "pool_stats": pool_stats,
            "circuit_breaker": self.circuit_breaker.get_status(),
            "database_url": self._masked_url(),
        }

    async def reset_stats(self):
        """Reset connection statistics."""
        self.stats = {
            "connections_created": 0,
            "connections_returned": 0,
            "transactions_started": 0,
            "transactions_committed": 0,
            "transactions_rolled_back": 0,
            "last_error": None,
            "last_error_time": None,
        }

    async def _test_connection(self):
        """Test database connection."""
        try:
            async with self.session() as session:
                result = await session.execute(text("SELECT version()"))
                version = result.scalar()
                logger.info(f"Database connected: {version}")
        except Exception as e:
            logger.error(f"Database connection test failed: {e}")
            raise

    async def fetch_all(self, query: str, **params) -> list:
        """
        Fetch all results for a given query.

        Args:
            query: SQL query string
            **params: Query parameters
        """
        async with self.session() as session:
            result = await session.execute(text(query), params)
            return result.fetchall()

    def _add_event_listeners(self):
        """Add SQLAlchemy event listeners for monitoring."""

        @event.listens_for(self.engine.sync_engine, "connect")
        def connect(dbapi_connection, connection_record):
            self.stats["connections_created"] += 1
            logger.debug("New database connection created")

        @event.listens_for(self.engine.sync_engine, "checkin")
        def checkin(dbapi_connection, connection_record):
            self.stats["connections_returned"] += 1

        @event.listens_for(self.engine.sync_engine, "handle_error")
        def handle_error(context):
            error = str(context.original_exception)
            self.stats["last_error"] = error
            self.stats["last_error_time"] = datetime.now(timezone.utc).isoformat()
            logger.error(f"Database error: {error}")

    def _masked_url(self) -> str:
        """Return database URL with password masked for logging."""
        from urllib.parse import ParseResult, urlparse

        parsed = urlparse(self.database_url)
        if parsed.password:
            # Replace password with ****
            masked_netloc = parsed.netloc.replace(f":{parsed.password}@", ":****@")
            masked_parsed = ParseResult(
                parsed.scheme,
                masked_netloc,
                parsed.path,
                parsed.params,
                parsed.query,
                parsed.fragment,
            )
            return masked_parsed.geturl()
        return self.database_url

    async def __aenter__(self):
        await self.connect()
        return self

    async def __aexit__(self, exc_type, exc_val, exc_tb):
        await self.disconnect()


# Singleton database instance
_database: Optional[AsyncDatabase] = None


async def get_database() -> AsyncDatabase:
    """
    Get or create database singleton instance.

    Returns:
        AsyncDatabase: Database instance
    """
    global _database

    if _database is None:
        _database = AsyncDatabase()
        await _database.connect()

    return _database


async def get_session() -> AsyncGenerator[AsyncSession, None]:
    """
    Get a database session for dependency injection.

    Yields:
        AsyncSession: Database session
    """
    db = await get_database()
    async with db.session() as session:
        yield session


async def init_database() -> AsyncDatabase:
    """
    Initialize database and create tables.

    Returns:
        AsyncDatabase: Initialized database instance
    """
    from .models import Base

    db = await get_database()

    try:
        # Create all tables
        async with db.engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)

        logger.info("Database tables created successfully")
        return db

    except Exception as e:
        logger.error(f"Failed to initialize database tables: {e}")
        raise


async def close_database():
    """Close database connections."""
    global _database

    if _database:
        await _database.disconnect()
        _database = None
        logger.info("Database connections closed")
