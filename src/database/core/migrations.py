# src/database/core/migrations.py
"""
Database migration utilities using Alembic.
"""

import asyncio
from pathlib import Path
from typing import Optional

from alembic import command
from alembic.config import Config
from sqlalchemy import inspect
from sqlalchemy.ext.asyncio import AsyncEngine

from src.config.logging import get_logger
from src.database.core.database import get_database, get_session
from src.database.core.models import Base

logger = get_logger(__name__)


def get_alembic_config() -> Config:
    """Get Alembic configuration."""
    # Project root directory
    project_root = Path(__file__).parent.parent.parent.parent
    alembic_ini = project_root / "alembic.ini"

    if not alembic_ini.exists():
        # Create default alembic.ini
        alembic_ini.write_text(
            """
[alembic]
script_location = migrations
prepend_sys_path = .
version_path_separator = os
sqlalchemy.url = driver://user:pass@localhost/dbname

[post_write_hooks]
hooks = black
black.type = console_scripts
black.entrypoint = black
black.options = -l 88

[loggers]
keys = root,sqlalchemy,alembic

[handlers]
keys = console

[formatters]
keys = generic

[logger_root]
level = WARN
handlers = console
qualname =

[logger_sqlalchemy]
level = WARN
handlers =
qualname = sqlalchemy.engine

[logger_alembic]
level = INFO
handlers =
qualname = alembic

[handler_console]
class = StreamHandler
args = (sys.stderr,)
level = NOTSET
formatter = generic

[formatter_generic]
format = %(levelname)-5.5s [%(name)s] %(message)s
datefmt = %H:%M:%S
"""
        )

    config = Config(str(alembic_ini))
    config.set_main_option("sqlalchemy.url", _db_session.get_sync_url())
    return config


async def create_tables(engine):
    """Create all tables if they don't exist"""
    try:
        Base.metadata.create_all(bind=engine)
        logger.info("Created database tables")
    except Exception as e:
        logger.error(f"Failed to create tables: {e}")
        raise


async def run_migrations():
    """Run database migrations."""
    try:
        logger.info("Running database migrations...")

        # Run migrations synchronously (Alembic doesn't support async)
        config = get_alembic_config()

        # Import the sync URL from our database config
        from sqlalchemy import create_engine

        sync_engine = create_engine(_db_session.get_sync_url())

        # Stamp with latest revision if needed
        command.upgrade(config, "head")

        logger.info("Migrations completed successfully")

    except Exception as e:
        logger.error(f"Migration failed: {e}")
        raise


async def create_all(engine: AsyncEngine):
    """Create all tables (for development/testing)."""
    try:
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
        logger.info("All tables created successfully")
    except Exception as e:
        logger.error(f"Failed to create tables: {e}")
        raise


async def drop_all(engine: AsyncEngine):
    """Drop all tables (for testing)."""
    try:
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.drop_all)
        logger.info("All tables dropped successfully")
    except Exception as e:
        logger.error(f"Failed to drop tables: {e}")
        raise


async def create_migration(message: str):
    """Create a new migration."""
    try:
        config = get_alembic_config()
        command.revision(config, message=message, autogenerate=True)
        logger.info(f"Migration created: {message}")
    except Exception as e:
        logger.error(f"Failed to create migration: {e}")
        raise


async def check_database_health(engine) -> dict:
    """Check database health and connection"""
    health = {"connected": False, "tables_exist": False, "tables": [], "errors": []}

    try:
        # Test connection
        with engine.connect() as conn:
            conn.execute("SELECT 1")
        health["connected"] = True

        # Check tables
        inspector = inspect(engine)
        tables = inspector.get_table_names()
        health["tables"] = tables
        health["tables_exist"] = len(tables) > 0

    except Exception as e:
        health["errors"].append(str(e))

    return health


if __name__ == "__main__":
    # For running migrations from command line
    import argparse

    parser = argparse.ArgumentParser(description="Database migration utilities")
    parser.add_argument(
        "command", choices=["upgrade", "downgrade", "create", "stamp", "current"]
    )
    parser.add_argument(
        "--revision", default="head", help="Revision to upgrade/downgrade to"
    )
    parser.add_argument("--message", help="Migration message for create command")

    args = parser.parse_args()

    config = get_alembic_config()

    if args.command == "upgrade":
        command.upgrade(config, args.revision)
    elif args.command == "downgrade":
        command.downgrade(config, args.revision)
    elif args.command == "create":
        if not args.message:
            print("Error: --message required for create command")
            exit(1)
        command.revision(config, message=args.message, autogenerate=True)
    elif args.command == "stamp":
        command.stamp(config, args.revision)
    elif args.command == "current":
        command.current(config)
