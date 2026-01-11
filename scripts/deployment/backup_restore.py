#!/usr/bin/env python3
"""
Beaver's Choice Paper Company - Backup and Restore Script
Handles backup and restoration of system data and state.
"""

import asyncio
import json
import shutil
import sys
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Any, Optional
import logging
import gzip
import tarfile

# Add src to path
sys.path.insert(0, str(Path(__file__).parent.parent.parent / "src"))

from src.config.settings import settings
from src.database.core.database import get_db, engine
from src.state_management.store.state_store import StateStore
from src.rag.store.vector_store import VectorStore

# Configure logging
logging.basicConfig(
    level=logging.INFO, format="%(asctime)s - %(name)s - %(levelname)s - %(message)s"
)
logger = logging.getLogger(__name__)


class BackupManager:
    """Manages backup and restoration operations"""

    def __init__(self):
        self.backup_root = Path("data/backups")
        self.backup_root.mkdir(parents=True, exist_ok=True)

        # Components to backup
        self.components = [
            "database",
            "knowledge_base",
            "embeddings",
            "agent_states",
            "logs",
            "config",
        ]

    def generate_backup_id(self) -> str:
        """Generate a unique backup ID"""
        return f"backup_{datetime.now().strftime('%Y%m%d_%H%M%S')}"

    async def backup_database(self, backup_path: Path) -> bool:
        """Backup database"""
        logger.info("Backing up database...")

        try:
            # For PostgreSQL
            if "postgresql" in str(settings.DATABASE_URL):
                import subprocess

                dump_file = backup_path / "database_dump.sql"

                result = subprocess.run(
                    [
                        "pg_dump",
                        "--clean",
                        "--if-exists",
                        str(settings.DATABASE_URL),
                        "-f",
                        str(dump_file),
                    ],
                    capture_output=True,
                    text=True,
                )

                if result.returncode != 0:
                    logger.error(f"Database backup failed: {result.stderr}")
                    return False

                # Compress the dump
                with open(dump_file, "rb") as f_in:
                    with gzip.open(f"{dump_file}.gz", "wb") as f_out:
                        shutil.copyfileobj(f_in, f_out)

                dump_file.unlink()  # Remove uncompressed file
                logger.info(f"Database backup saved: {dump_file}.gz")

            # For SQLite
            elif "sqlite" in str(settings.DATABASE_URL):
                db_path = Path(str(settings.DATABASE_URL).replace("sqlite:///", ""))
                if db_path.exists():
                    backup_file = backup_path / "database.sqlite"
                    shutil.copy2(db_path, backup_file)
                    logger.info(f"SQLite database backed up: {backup_file}")
                else:
                    logger.warning("SQLite database file not found")
                    return False

            else:
                logger.warning(f"Unsupported database type: {settings.DATABASE_URL}")
                return False

            return True

        except Exception as e:
            logger.error(f"Database backup error: {e}")
            return False

    async def backup_knowledge_base(self, backup_path: Path) -> bool:
        """Backup knowledge base files"""
        logger.info("Backing up knowledge base...")

        try:
            kb_path = Path("data/knowledge_base")
            if kb_path.exists():
                backup_kb_path = backup_path / "knowledge_base"
                shutil.copytree(kb_path, backup_kb_path, dirs_exist_ok=True)
                logger.info(f"Knowledge base backed up: {backup_kb_path}")
                return True
            else:
                logger.warning("Knowledge base directory not found")
                return False

        except Exception as e:
            logger.error(f"Knowledge base backup error: {e}")
            return False

    async def backup_embeddings(self, backup_path: Path) -> bool:
        """Backup vector embeddings"""
        logger.info("Backing up embeddings...")

        try:
            embeddings_path = Path("data/embeddings")
            if embeddings_path.exists():
                backup_emb_path = backup_path / "embeddings"
                shutil.copytree(embeddings_path, backup_emb_path, dirs_exist_ok=True)
                logger.info(f"Embeddings backed up: {backup_emb_path}")
                return True
            else:
                logger.warning("Embeddings directory not found")
                return False

        except Exception as e:
            logger.error(f"Embeddings backup error: {e}")
            return False

    async def backup_agent_states(self, backup_path: Path) -> bool:
        """Backup agent states from Redis"""
        logger.info("Backing up agent states...")

        try:
            state_store = StateStore()

            # Get all agent state keys
            agent_states = {}

            # This would require Redis SCAN implementation
            # For now, we'll backup the entire Redis dump if available

            # Save Redis dump if redis-cli is available
            import subprocess

            result = subprocess.run(
                ["redis-cli", "--rdb", str(backup_path / "redis_dump.rdb")],
                capture_output=True,
                text=True,
            )

            if result.returncode == 0:
                logger.info(f"Redis backup saved: {backup_path / 'redis_dump.rdb'}")
                return True
            else:
                logger.warning("Redis backup not available via redis-cli")
                return False

        except Exception as e:
            logger.error(f"Agent states backup error: {e}")
            return False

    async def backup_logs(self, backup_path: Path) -> bool:
        """Backup log files"""
        logger.info("Backing up logs...")

        try:
            logs_path = Path("data/logs")
            if logs_path.exists():
                backup_logs_path = backup_path / "logs"
                shutil.copytree(logs_path, backup_logs_path, dirs_exist_ok=True)
                logger.info(f"Logs backed up: {backup_logs_path}")
                return True
            else:
                logger.warning("Logs directory not found")
                return False

        except Exception as e:
            logger.error(f"Logs backup error: {e}")
            return False

    async def backup_config(self, backup_path: Path) -> bool:
        """Backup configuration files"""
        logger.info("Backing up configuration...")

        try:
            # Backup .env file
            env_file = Path(".env")
            if env_file.exists():
                shutil.copy2(env_file, backup_path / ".env")

            # Backup config directory
            config_path = Path("config")
            if config_path.exists():
                backup_config_path = backup_path / "config"
                shutil.copytree(config_path, backup_config_path, dirs_exist_ok=True)

            logger.info(f"Configuration backed up: {backup_path}")
            return True

        except Exception as e:
            logger.error(f"Config backup error: {e}")
            return False

    async def create_backup(
        self, backup_id: Optional[str] = None, components: Optional[List[str]] = None
    ) -> Dict[str, Any]:
        """Create a complete system backup"""
        backup_id = backup_id or self.generate_backup_id()
        components = components or self.components

        backup_path = self.backup_root / backup_id
        backup_path.mkdir(parents=True, exist_ok=True)

        logger.info(f"Starting backup: {backup_id}")
        logger.info(f"Components to backup: {components}")

        results = {}
        metadata = {
            "backup_id": backup_id,
            "timestamp": datetime.now().isoformat(),
            "components": components,
            "system_version": "1.0.0",  # Get from settings
            "results": results,
        }

        # Backup each component
        component_handlers = {
            "database": self.backup_database,
            "knowledge_base": self.backup_knowledge_base,
            "embeddings": self.backup_embeddings,
            "agent_states": self.backup_agent_states,
            "logs": self.backup_logs,
            "config": self.backup_config,
        }

        for component in components:
            if component in component_handlers:
                success = await component_handlers[component](backup_path)
                results[component] = "success" if success else "failed"
            else:
                logger.warning(f"Unknown component: {component}")
                results[component] = "skipped"

        # Save metadata
        metadata_file = backup_path / "backup_metadata.json"
        with open(metadata_file, "w") as f:
            json.dump(metadata, f, indent=2)

        # Create tar.gz archive
        archive_file = self.backup_root / f"{backup_id}.tar.gz"
        with tarfile.open(archive_file, "w:gz") as tar:
            tar.add(backup_path, arcname=backup_id)

        # Remove uncompressed backup directory
        shutil.rmtree(backup_path)

        # Summary
        successful = sum(1 for r in results.values() if r == "success")
        total = len(results)

        logger.info(f"Backup completed: {successful}/{total} components successful")
        logger.info(f"Backup archive: {archive_file}")

        return {
            "backup_id": backup_id,
            "archive_path": str(archive_file),
            "components": results,
            "successful": successful,
            "total": total,
            "timestamp": metadata["timestamp"],
        }

    async def list_backups(self) -> List[Dict[str, Any]]:
        """List all available backups"""
        backups = []

        for backup_file in self.backup_root.glob("*.tar.gz"):
            try:
                # Extract metadata from archive
                with tarfile.open(backup_file, "r:gz") as tar:
                    # Find metadata file
                    metadata_member = None
                    for member in tar.getmembers():
                        if member.name.endswith("/backup_metadata.json"):
                            metadata_member = member
                            break

                    if metadata_member:
                        # Extract metadata
                        tar.extract(metadata_member, path="/tmp")
                        metadata_path = Path("/tmp") / metadata_member.name

                        with open(metadata_path, "r") as f:
                            metadata = json.load(f)

                        # Clean up extracted file
                        metadata_path.unlink()

                        backups.append(
                            {
                                "file": backup_file.name,
                                "path": str(backup_file),
                                "size": backup_file.stat().st_size,
                                "timestamp": metadata.get("timestamp"),
                                "backup_id": metadata.get("backup_id"),
                                "components": metadata.get("components", []),
                                "results": metadata.get("results", {}),
                            }
                        )
                    else:
                        # Fallback: use file modification time
                        backups.append(
                            {
                                "file": backup_file.name,
                                "path": str(backup_file),
                                "size": backup_file.stat().st_size,
                                "timestamp": datetime.fromtimestamp(
                                    backup_file.stat().st_mtime
                                ).isoformat(),
                                "backup_id": backup_file.stem,
                                "components": ["unknown"],
                                "results": {},
                            }
                        )

            except Exception as e:
                logger.error(f"Error reading backup {backup_file}: {e}")

        # Sort by timestamp (newest first)
        backups.sort(key=lambda x: x.get("timestamp", ""), reverse=True)

        return backups

    async def restore_backup(
        self,
        backup_id: str,
        components: Optional[List[str]] = None,
        force: bool = False,
    ) -> Dict[str, Any]:
        """Restore from a backup"""
        logger.info(f"Restoring from backup: {backup_id}")

        # Find backup file
        backup_file = self.backup_root / f"{backup_id}.tar.gz"
        if not backup_file.exists():
            raise FileNotFoundError(f"Backup not found: {backup_id}")

        # Extract backup
        extract_path = self.backup_root / f"restore_{backup_id}"
        extract_path.mkdir(parents=True, exist_ok=True)

        with tarfile.open(backup_file, "r:gz") as tar:
            tar.extractall(extract_path)

        # Read metadata
        backup_dir = next(extract_path.iterdir())  # Get the extracted directory
        metadata_file = backup_dir / "backup_metadata.json"

        if not metadata_file.exists():
            raise ValueError("Backup metadata not found")

        with open(metadata_file, "r") as f:
            metadata = json.load(f)

        # Determine components to restore
        components_to_restore = components or metadata.get("components", [])
        original_results = metadata.get("results", {})

        # Check if we can restore based on original backup results
        if not force:
            for component in components_to_restore:
                if original_results.get(component) != "success":
                    logger.warning(
                        f"Component {component} was not successfully backed up"
                    )
                    if not force:
                        raise ValueError(
                            f"Cannot restore component {component} - backup was not successful"
                        )

        results = {}

        # Restore each component
        for component in components_to_restore:
            logger.info(f"Restoring component: {component}")

            try:
                if component == "database":
                    success = await self._restore_database(backup_dir)
                elif component == "knowledge_base":
                    success = await self._restore_knowledge_base(backup_dir)
                elif component == "embeddings":
                    success = await self._restore_embeddings(backup_dir)
                elif component == "agent_states":
                    success = await self._restore_agent_states(backup_dir)
                elif component == "logs":
                    success = await self._restore_logs(backup_dir)
                elif component == "config":
                    success = await self._restore_config(backup_dir)
                else:
                    logger.warning(f"Unknown component: {component}")
                    success = False

                results[component] = "success" if success else "failed"

            except Exception as e:
                logger.error(f"Error restoring {component}: {e}")
                results[component] = "failed"

        # Clean up extracted files
        shutil.rmtree(extract_path)

        # Summary
        successful = sum(1 for r in results.values() if r == "success")
        total = len(results)

        logger.info(f"Restore completed: {successful}/{total} components successful")

        return {
            "backup_id": backup_id,
            "components": results,
            "successful": successful,
            "total": total,
            "timestamp": datetime.now().isoformat(),
        }

    async def _restore_database(self, backup_dir: Path) -> bool:
        """Restore database from backup"""
        logger.info("Restoring database...")

        try:
            # Find database backup file
            db_files = list(backup_dir.glob("**/database_*.gz"))
            if not db_files:
                logger.warning("Database backup file not found")
                return False

            db_file = db_files[0]

            # For PostgreSQL
            if "postgresql" in str(settings.DATABASE_URL):
                import subprocess

                # Decompress if needed
                if db_file.suffix == ".gz":
                    import gzip

                    decompressed = db_file.with_suffix("")
                    with gzip.open(db_file, "rb") as f_in:
                        with open(decompressed, "wb") as f_out:
                            shutil.copyfileobj(f_in, f_out)
                    db_file = decompressed

                # Restore database
                result = subprocess.run(
                    ["psql", str(settings.DATABASE_URL), "-f", str(db_file)],
                    capture_output=True,
                    text=True,
                )

                if result.returncode != 0:
                    logger.error(f"Database restore failed: {result.stderr}")
                    return False

                logger.info("Database restored successfully")
                return True

            else:
                logger.warning(
                    f"Database restore not implemented for: {settings.DATABASE_URL}"
                )
                return False

        except Exception as e:
            logger.error(f"Database restore error: {e}")
            return False

    async def _restore_knowledge_base(self, backup_dir: Path) -> bool:
        """Restore knowledge base"""
        logger.info("Restoring knowledge base...")

        try:
            kb_backup = backup_dir / "knowledge_base"
            if not kb_backup.exists():
                logger.warning("Knowledge base backup not found")
                return False

            target_kb = Path("data/knowledge_base")
            target_kb.mkdir(parents=True, exist_ok=True)

            # Clear existing knowledge base
            if target_kb.exists():
                shutil.rmtree(target_kb)

            # Restore from backup
            shutil.copytree(kb_backup, target_kb)

            logger.info("Knowledge base restored successfully")
            return True

        except Exception as e:
            logger.error(f"Knowledge base restore error: {e}")
            return False

    async def _restore_embeddings(self, backup_dir: Path) -> bool:
        """Restore embeddings"""
        logger.info("Restoring embeddings...")

        try:
            emb_backup = backup_dir / "embeddings"
            if not emb_backup.exists():
                logger.warning("Embeddings backup not found")
                return False

            target_emb = Path("data/embeddings")
            target_emb.mkdir(parents=True, exist_ok=True)

            # Clear existing embeddings
            if target_emb.exists():
                shutil.rmtree(target_emb)

            # Restore from backup
            shutil.copytree(emb_backup, target_emb)

            logger.info("Embeddings restored successfully")
            return True

        except Exception as e:
            logger.error(f"Embeddings restore error: {e}")
            return False

    async def _restore_agent_states(self, backup_dir: Path) -> bool:
        """Restore agent states"""
        logger.info("Restoring agent states...")

        try:
            redis_backup = backup_dir / "redis_dump.rdb"
            if not redis_backup.exists():
                logger.warning("Redis backup not found")
                return False

            # This requires Redis to be stopped and the RDB file replaced
            # For safety, we'll just warn and skip
            logger.warning("Agent states restore requires manual Redis RDB replacement")
            logger.warning("Skipping agent states restore")
            return False

        except Exception as e:
            logger.error(f"Agent states restore error: {e}")
            return False

    async def _restore_logs(self, backup_dir: Path) -> bool:
        """Restore logs"""
        logger.info("Restoring logs...")

        try:
            logs_backup = backup_dir / "logs"
            if not logs_backup.exists():
                logger.warning("Logs backup not found")
                return False

            target_logs = Path("data/logs")
            target_logs.mkdir(parents=True, exist_ok=True)

            # Restore from backup (append, don't replace)
            shutil.copytree(logs_backup, target_logs, dirs_exist_ok=True)

            logger.info("Logs restored successfully")
            return True

        except Exception as e:
            logger.error(f"Logs restore error: {e}")
            return False

    async def _restore_config(self, backup_dir: Path) -> bool:
        """Restore configuration"""
        logger.info("Restoring configuration...")

        try:
            # Restore .env file
            env_backup = backup_dir / ".env"
            if env_backup.exists():
                shutil.copy2(env_backup, ".env")

            # Restore config directory
            config_backup = backup_dir / "config"
            if config_backup.exists():
                target_config = Path("config")
                target_config.mkdir(parents=True, exist_ok=True)
                shutil.copytree(config_backup, target_config, dirs_exist_ok=True)

            logger.info("Configuration restored successfully")
            return True

        except Exception as e:
            logger.error(f"Configuration restore error: {e}")
            return False

    async def cleanup_old_backups(self, keep_last: int = 10) -> List[str]:
        """Clean up old backups, keeping only the specified number"""
        logger.info(f"Cleaning up old backups, keeping last {keep_last}")

        backups = await self.list_backups()

        if len(backups) <= keep_last:
            logger.info(f"No backups to clean up ({len(backups)} <= {keep_last})")
            return []

        # Sort by timestamp (oldest first for removal)
        backups.sort(key=lambda x: x.get("timestamp", ""))

        removed = []
        for backup in backups[:-keep_last]:  # Keep last N
            backup_file = Path(backup["path"])
            try:
                backup_file.unlink()
                removed.append(backup["file"])
                logger.info(f"Removed old backup: {backup['file']}")
            except Exception as e:
                logger.error(f"Failed to remove backup {backup['file']}: {e}")

        logger.info(f"Removed {len(removed)} old backups")
        return removed


async def main():
    """Main backup/restore function"""
    import argparse

    parser = argparse.ArgumentParser(
        description="Beaver's Choice Paper Company - Backup and Restore"
    )

    subparsers = parser.add_subparsers(dest="command", help="Command to execute")

    # Backup command
    backup_parser = subparsers.add_parser("backup", help="Create a backup")
    backup_parser.add_argument("--id", help="Backup ID (default: auto-generated)")
    backup_parser.add_argument(
        "--components",
        nargs="+",
        choices=[
            "database",
            "knowledge_base",
            "embeddings",
            "agent_states",
            "logs",
            "config",
            "all",
        ],
        default=["all"],
        help="Components to backup",
    )

    # List command
    list_parser = subparsers.add_parser("list", help="List available backups")

    # Restore command
    restore_parser = subparsers.add_parser("restore", help="Restore from a backup")
    restore_parser.add_argument("backup_id", help="Backup ID to restore from")
    restore_parser.add_argument(
        "--components",
        nargs="+",
        choices=[
            "database",
            "knowledge_base",
            "embeddings",
            "agent_states",
            "logs",
            "config",
            "all",
        ],
        default=["all"],
        help="Components to restore",
    )
    restore_parser.add_argument(
        "--force",
        action="store_true",
        help="Force restore even if backup was not fully successful",
    )

    # Cleanup command
    cleanup_parser = subparsers.add_parser("cleanup", help="Clean up old backups")
    cleanup_parser.add_argument(
        "--keep", type=int, default=10, help="Number of backups to keep"
    )

    args = parser.parse_args()

    if not args.command:
        parser.print_help()
        return 1

    manager = BackupManager()

    if args.command == "backup":
        # Handle "all" components
        components = args.components
        if "all" in components:
            components = manager.components

        print("=" * 60)
        print("Creating Backup")
        print("=" * 60)

        result = await manager.create_backup(backup_id=args.id, components=components)

        print("\nBackup Summary:")
        print(f"Backup ID: {result['backup_id']}")
        print(f"Archive: {result['archive_path']}")
        print(f"Timestamp: {result['timestamp']}")
        print(f"Components: {result['successful']}/{result['total']} successful")

        for component, status in result["components"].items():
            status_symbol = "✓" if status == "success" else "✗"
            print(f"  {status_symbol} {component}: {status}")

    elif args.command == "list":
        print("=" * 60)
        print("Available Backups")
        print("=" * 60)

        backups = await manager.list_backups()

        if not backups:
            print("No backups found")
            return 0

        for i, backup in enumerate(backups, 1):
            print(f"\n{i}. {backup['file']}")
            print(f"   ID: {backup['backup_id']}")
            print(f"   Size: {backup['size'] / 1024 / 1024:.2f} MB")
            print(f"   Date: {backup['timestamp']}")
            print(f"   Components: {', '.join(backup['components'])}")

    elif args.command == "restore":
        # Handle "all" components
        components = args.components
        if "all" in components:
            components = manager.components

        print("=" * 60)
        print("Restoring Backup")
        print("=" * 60)
        print(f"Backup ID: {args.backup_id}")
        print(f"Components: {', '.join(components)}")
        print(f"Force: {args.force}")

        # Confirm restoration
        if not args.force:
            confirm = input(
                "\nWARNING: This will overwrite existing data. Continue? (yes/no): "
            )
            if confirm.lower() != "yes":
                print("Restore cancelled")
                return 0

        result = await manager.restore_backup(
            backup_id=args.backup_id, components=components, force=args.force
        )

        print("\nRestore Summary:")
        print(f"Backup ID: {result['backup_id']}")
        print(f"Components: {result['successful']}/{result['total']} successful")

        for component, status in result["components"].items():
            status_symbol = "✓" if status == "success" else "✗"
            print(f"  {status_symbol} {component}: {status}")

    elif args.command == "cleanup":
        print("=" * 60)
        print("Cleaning Up Old Backups")
        print("=" * 60)
        print(f"Keeping last {args.keep} backups")

        removed = await manager.cleanup_old_backups(keep_last=args.keep)

        if removed:
            print(f"\nRemoved {len(removed)} backups:")
            for backup_file in removed:
                print(f"  • {backup_file}")
        else:
            print("\nNo backups were removed")

    return 0


if __name__ == "__main__":
    exit_code = asyncio.run(main())
    sys.exit(exit_code)
