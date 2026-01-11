#!/usr/bin/env python3
"""
Beaver's Choice Paper Company - Database Migration Script
Handles database schema migrations and data transformations.
"""

import asyncio
import sys
from pathlib import Path
from datetime import datetime
from typing import Dict, List, Any
import logging

# Add src to path
sys.path.insert(0, str(Path(__file__).parent.parent.parent / "src"))

from src.config.settings import settings
from src.database.core.database import engine, get_db
from src.database.core.models import Base
from sqlalchemy import text, inspect
import alembic.config
import alembic.command

# Configure logging
logging.basicConfig(
    level=logging.INFO, format="%(asctime)s - %(name)s - %(levelname)s - %(message)s"
)
logger = logging.getLogger(__name__)


class DatabaseMigrator:
    """Handles database migrations and schema updates"""

    def __init__(self):
        self.db = next(get_db())
        self.inspector = inspect(engine)
        self.migration_log = []

    def check_alembic_available(self) -> bool:
        """Check if Alembic is configured"""
        try:
            import alembic.config
            import alembic.command

            return True
        except ImportError:
            return False

    async def run_alembic_migrations(self) -> bool:
        """Run Alembic migrations if available"""
        if not self.check_alembic_available():
            logger.warning("Alembic not available, using manual migrations")
            return False

        try:
            logger.info("Running Alembic migrations...")

            # Create Alembic config
            alembic_cfg = alembic.config.Config()
            alembic_cfg.set_main_option("script_location", "alembic")
            alembic_cfg.set_main_option("sqlalchemy.url", str(settings.DATABASE_URL))

            # Run migrations
            alembic.command.upgrade(alembic_cfg, "head")

            logger.info("Alembic migrations completed successfully")
            self.migration_log.append(
                {"timestamp": datetime.now(), "type": "alembic", "status": "success"}
            )
            return True

        except Exception as e:
            logger.error(f"Alembic migration failed: {e}")
            self.migration_log.append(
                {
                    "timestamp": datetime.now(),
                    "type": "alembic",
                    "status": "failed",
                    "error": str(e),
                }
            )
            return False

    async def check_current_schema(self) -> Dict[str, Any]:
        """Check current database schema"""
        logger.info("Checking current database schema...")

        schema_info = {
            "tables": [],
            "missing_tables": [],
            "table_counts": {},
            "schema_version": None,
        }

        # Get expected tables from models
        expected_tables = [table.name for table in Base.metadata.sorted_tables]

        # Get existing tables
        existing_tables = self.inspector.get_table_names()

        # Check for missing tables
        for table in expected_tables:
            if table in existing_tables:
                schema_info["tables"].append(table)

                # Get row count for each table
                try:
                    result = self.db.execute(text(f"SELECT COUNT(*) FROM {table}"))
                    count = result.scalar()
                    schema_info["table_counts"][table] = count
                except Exception as e:
                    logger.warning(f"Could not get count for {table}: {e}")
                    schema_info["table_counts"][table] = "unknown"
            else:
                schema_info["missing_tables"].append(table)

        # Try to get schema version
        try:
            if "schema_version" in existing_tables:
                result = self.db.execute(
                    text(
                        "SELECT version_num FROM schema_version ORDER BY version_num DESC LIMIT 1"
                    )
                )
                schema_info["schema_version"] = result.scalar()
        except:
            pass

        return schema_info

    async def create_missing_tables(self, missing_tables: List[str]) -> bool:
        """Create missing tables"""
        if not missing_tables:
            logger.info("No missing tables to create")
            return True

        logger.info(f"Creating {len(missing_tables)} missing tables...")

        try:
            # Create tables using SQLAlchemy metadata
            tables_to_create = []
            for table_name in missing_tables:
                table = Base.metadata.tables.get(table_name)
                if table:
                    tables_to_create.append(table)

            if tables_to_create:
                Base.metadata.create_all(
                    bind=engine, tables=tables_to_create, checkfirst=True
                )
                logger.info(f"Created tables: {missing_tables}")
                self.migration_log.append(
                    {
                        "timestamp": datetime.now(),
                        "action": "create_tables",
                        "tables": missing_tables,
                        "status": "success",
                    }
                )
                return True

        except Exception as e:
            logger.error(f"Failed to create tables: {e}")
            self.migration_log.append(
                {
                    "timestamp": datetime.now(),
                    "action": "create_tables",
                    "tables": missing_tables,
                    "status": "failed",
                    "error": str(e),
                }
            )
            return False

        return True

    async def migrate_data_v1_to_v2(self) -> bool:
        """Example: Migrate from schema version 1 to 2"""
        logger.info("Running data migration: v1 to v2...")

        try:
            # Check if we need to run this migration
            if "old_table" not in self.inspector.get_table_names():
                logger.info("Migration v1 to v2 not needed")
                return True

            # Example migration: Copy data from old table to new table
            with self.db.begin():
                # Add new column if it doesn't exist
                self.db.execute(
                    text(
                        """
                    ALTER TABLE products 
                    ADD COLUMN IF NOT EXISTS specifications JSONB
                """
                    )
                )

                # Migrate data from old format to new format
                self.db.execute(
                    text(
                        """
                    UPDATE products 
                    SET specifications = jsonb_build_object(
                        'weight', weight,
                        'size', size,
                        'brightness', brightness
                    )
                    WHERE specifications IS NULL
                """
                    )
                )

            logger.info("Data migration v1 to v2 completed")
            self.migration_log.append(
                {
                    "timestamp": datetime.now(),
                    "action": "data_migration_v1_v2",
                    "status": "success",
                }
            )
            return True

        except Exception as e:
            logger.error(f"Data migration v1 to v2 failed: {e}")
            self.migration_log.append(
                {
                    "timestamp": datetime.now(),
                    "action": "data_migration_v1_v2",
                    "status": "failed",
                    "error": str(e),
                }
            )
            return False

    async def create_indexes(self) -> bool:
        """Create database indexes for performance"""
        logger.info("Creating database indexes...")

        try:
            indexes = [
                # Products table indexes
                "CREATE INDEX IF NOT EXISTS idx_products_sku ON products(sku)",
                "CREATE INDEX IF NOT EXISTS idx_products_category ON products(category)",
                "CREATE INDEX IF NOT EXISTS idx_products_active ON products(is_active)",
                # Customers table indexes
                "CREATE INDEX IF NOT EXISTS idx_customers_code ON customers(customer_code)",
                "CREATE INDEX IF NOT EXISTS idx_customers_type ON customers(customer_type)",
                "CREATE INDEX IF NOT EXISTS idx_customers_email ON customers(email)",
                # Orders table indexes
                "CREATE INDEX IF NOT EXISTS idx_orders_number ON orders(order_number)",
                "CREATE INDEX IF NOT EXISTS idx_orders_customer ON orders(customer_id)",
                "CREATE INDEX IF NOT EXISTS idx_orders_status ON orders(status)",
                "CREATE INDEX IF NOT EXISTS idx_orders_date ON orders(order_date)",
                # Inventory table indexes
                "CREATE INDEX IF NOT EXISTS idx_inventory_sku ON inventory(sku)",
                "CREATE INDEX IF NOT EXISTS idx_inventory_warehouse ON inventory(warehouse_location)",
                "CREATE INDEX IF NOT EXISTS idx_inventory_quantity ON inventory(available_quantity)",
            ]

            for index_sql in indexes:
                self.db.execute(text(index_sql))

            logger.info("Database indexes created successfully")
            self.migration_log.append(
                {
                    "timestamp": datetime.now(),
                    "action": "create_indexes",
                    "status": "success",
                }
            )
            return True

        except Exception as e:
            logger.error(f"Failed to create indexes: {e}")
            self.migration_log.append(
                {
                    "timestamp": datetime.now(),
                    "action": "create_indexes",
                    "status": "failed",
                    "error": str(e),
                }
            )
            return False

    async def validate_migration(self) -> bool:
        """Validate that migration was successful"""
        logger.info("Validating migration...")

        try:
            # Check that all expected tables exist
            schema_info = await self.check_current_schema()

            if schema_info["missing_tables"]:
                logger.error(
                    f"Missing tables after migration: {schema_info['missing_tables']}"
                )
                return False

            # Test basic queries on each table
            for table in schema_info["tables"]:
                try:
                    self.db.execute(text(f"SELECT 1 FROM {table} LIMIT 1"))
                except Exception as e:
                    logger.error(f"Validation failed for table {table}: {e}")
                    return False

            logger.info("Migration validation passed")
            return True

        except Exception as e:
            logger.error(f"Migration validation failed: {e}")
            return False

    async def backup_before_migration(self) -> bool:
        """Create backup before migration"""
        logger.info("Creating pre-migration backup...")

        try:
            backup_dir = Path("data/backups/migration_backup")
            backup_dir.mkdir(parents=True, exist_ok=True)

            backup_file = (
                backup_dir
                / f"pre_migration_{datetime.now().strftime('%Y%m%d_%H%M%S')}.sql"
            )

            # If using PostgreSQL
            if "postgresql" in str(settings.DATABASE_URL):
                import subprocess

                result = subprocess.run(
                    ["pg_dump", str(settings.DATABASE_URL), "-f", str(backup_file)],
                    capture_output=True,
                    text=True,
                )

                if result.returncode != 0:
                    logger.warning(f"PostgreSQL backup failed: {result.stderr}")
                    return False

            logger.info(f"Backup created: {backup_file}")
            return True

        except Exception as e:
            logger.warning(f"Backup creation failed: {e}")
            return False

    async def run_all_migrations(self) -> bool:
        """Run all migrations"""
        logger.info("Starting database migration process")

        # Step 1: Create backup
        await self.backup_before_migration()

        # Step 2: Check current schema
        schema_info = await self.check_current_schema()
        logger.info(
            f"Current schema: {len(schema_info['tables'])} tables, "
            f"{len(schema_info['missing_tables'])} missing"
        )

        # Step 3: Try Alembic first
        alembic_success = await self.run_alembic_migrations()

        if not alembic_success:
            # Step 4: Create missing tables
            if schema_info["missing_tables"]:
                if not await self.create_missing_tables(schema_info["missing_tables"]):
                    return False

        # Step 5: Run data migrations
        if not await self.migrate_data_v1_to_v2():
            logger.warning("Data migration failed, but continuing...")

        # Step 6: Create indexes
        if not await self.create_indexes():
            logger.warning("Index creation failed, but continuing...")

        # Step 7: Validate
        if not await self.validate_migration():
            logger.error("Migration validation failed")
            return False

        logger.info("Database migration completed successfully")
        return True

    def print_summary(self):
        """Print migration summary"""
        print("\n" + "=" * 60)
        print("Database Migration Summary")
        print("=" * 60)

        for log_entry in self.migration_log:
            timestamp = log_entry["timestamp"].strftime("%Y-%m-%d %H:%M:%S")
            action = log_entry.get("action", "unknown")
            status = log_entry.get("status", "unknown")

            status_symbol = "✓" if status == "success" else "✗"
            print(f"[{timestamp}] {status_symbol} {action}")

            if status == "failed" and "error" in log_entry:
                print(f"    Error: {log_entry['error']}")


async def main():
    """Main migration function"""
    print("=" * 60)
    print("Beaver's Choice Paper Company - Database Migration")
    print("=" * 60)

    migrator = DatabaseMigrator()

    try:
        success = await migrator.run_all_migrations()

        migrator.print_summary()

        if success:
            print("\n✅ Database migration completed successfully")
            return 0
        else:
            print("\n❌ Database migration failed")
            return 1

    except Exception as e:
        logger.error(f"Migration process failed: {e}")
        import traceback

        traceback.print_exc()
        return 1


if __name__ == "__main__":
    exit_code = asyncio.run(main())
    sys.exit(exit_code)
