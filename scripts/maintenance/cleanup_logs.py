#!/usr/bin/env python3
"""
Beaver's Choice Paper Company - Log Cleanup Script
Cleans up old log files and manages log rotation.
"""

import sys
import os
import gzip
import shutil
from datetime import datetime, timedelta
from pathlib import Path
from typing import List, Dict, Any
import logging

# Configure logging to file (not console, since we're cleaning logs)
log_file = "data/logs/system_logs/cleanup.log"
Path(log_file).parent.mkdir(parents=True, exist_ok=True)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    handlers=[
        logging.FileHandler(log_file),
        logging.StreamHandler(),  # Also print to console
    ],
)
logger = logging.getLogger(__name__)


class LogCleanupManager:
    """Manages log cleanup and rotation"""

    def __init__(self, base_path: str = "data/logs"):
        self.base_path = Path(base_path)
        self.retention_periods = {
            "agent_logs": 7,  # days
            "audit_logs": 30,  # days
            "system_logs": 14,  # days
            "access_logs": 7,  # days
            "error_logs": 30,  # days
            "debug_logs": 3,  # days
        }

        # Maximum sizes before rotation (in bytes)
        self.max_sizes = {
            "agent_logs": 100 * 1024 * 1024,  # 100 MB
            "system_logs": 50 * 1024 * 1024,  # 50 MB
            "access_logs": 20 * 1024 * 1024,  # 20 MB
        }

    def find_old_logs(self, log_type: str) -> List[Path]:
        """Find log files older than retention period"""
        log_dir = self.base_path / log_type
        if not log_dir.exists():
            logger.warning(f"Log directory not found: {log_dir}")
            return []

        retention_days = self.retention_periods.get(log_type, 7)
        cutoff_date = datetime.now() - timedelta(days=retention_days)

        old_logs = []

        for log_file in log_dir.iterdir():
            if log_file.is_file():
                # Try to get file modification time
                try:
                    mtime = datetime.fromtimestamp(log_file.stat().st_mtime)

                    # Also check filename for date patterns
                    file_date = self._extract_date_from_filename(log_file.name)
                    if file_date:
                        file_age = min(mtime, file_date)
                    else:
                        file_age = mtime

                    if file_age < cutoff_date:
                        old_logs.append(log_file)

                except Exception as e:
                    logger.error(f"Error processing {log_file}: {e}")

        return old_logs

    def _extract_date_from_filename(self, filename: str) -> Optional[datetime]:
        """Extract date from log filename patterns"""
        date_patterns = [
            "%Y%m%d",
            "%Y-%m-%d",
            "%Y_%m_%d",
            "%Y%m%d_%H%M%S",
            "%Y-%m-%d_%H-%M-%S",
        ]

        # Common log filename patterns
        patterns = [
            # Pattern: logs-2024-01-15.log
            (r".*?(\d{4}-\d{2}-\d{2}).*", "%Y-%m-%d"),
            # Pattern: agent_20240115.log
            (r".*?(\d{8}).*", "%Y%m%d"),
            # Pattern: system_2024-01-15_12-30-45.log
            (r".*?(\d{4}-\d{2}-\d{2}_\d{2}-\d{2}-\d{2}).*", "%Y-%m-%d_%H-%M-%S"),
        ]

        import re

        for pattern, date_format in patterns:
            match = re.match(pattern, filename)
            if match:
                try:
                    return datetime.strptime(match.group(1), date_format)
                except ValueError:
                    continue

        return None

    def compress_old_logs(self, log_files: List[Path]) -> List[Path]:
        """Compress log files that are old but not too old"""
        compressed = []

        for log_file in log_files:
            if log_file.suffix == ".gz":
                continue  # Already compressed

            compressed_file = log_file.with_suffix(log_file.suffix + ".gz")

            try:
                with open(log_file, "rb") as f_in:
                    with gzip.open(compressed_file, "wb") as f_out:
                        shutil.copyfileobj(f_in, f_out)

                # Verify compression was successful
                if compressed_file.exists() and compressed_file.stat().st_size > 0:
                    log_file.unlink()  # Remove original
                    compressed.append(compressed_file)
                    logger.info(
                        f"Compressed: {log_file.name} -> {compressed_file.name}"
                    )
                else:
                    logger.error(f"Compression failed for: {log_file}")

            except Exception as e:
                logger.error(f"Error compressing {log_file}: {e}")

        return compressed

    def delete_very_old_logs(self, log_files: List[Path]) -> List[Path]:
        """Delete very old log files (including compressed ones)"""
        # Separate compressed and uncompressed logs
        uncompressed = [f for f in log_files if f.suffix != ".gz"]
        compressed = [f for f in log_files if f.suffix == ".gz"]

        deleted = []

        # Delete uncompressed logs immediately
        for log_file in uncompressed:
            try:
                log_file.unlink()
                deleted.append(log_file)
                logger.info(f"Deleted: {log_file.name}")
            except Exception as e:
                logger.error(f"Error deleting {log_file}: {e}")

        # For compressed logs, check if they're older than 2x retention
        for log_file in compressed:
            try:
                mtime = datetime.fromtimestamp(log_file.stat().st_mtime)
                retention_days = (
                    self.retention_periods.get(log_file.parent.name, 7) * 2
                )  # Keep compressed logs for 2x retention

                cutoff_date = datetime.now() - timedelta(days=retention_days)

                if mtime < cutoff_date:
                    log_file.unlink()
                    deleted.append(log_file)
                    logger.info(f"Deleted compressed: {log_file.name}")

            except Exception as e:
                logger.error(f"Error processing compressed log {log_file}: {e}")

        return deleted

    def rotate_large_logs(self) -> List[Path]:
        """Rotate log files that have grown too large"""
        rotated = []

        for log_type, max_size in self.max_sizes.items():
            log_dir = self.base_path / log_type
            if not log_dir.exists():
                continue

            for log_file in log_dir.iterdir():
                if log_file.is_file() and log_file.suffix != ".gz":
                    try:
                        file_size = log_file.stat().st_size

                        if file_size > max_size:
                            # Create rotated filename with timestamp
                            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
                            rotated_file = log_file.with_suffix(
                                f".{timestamp}{log_file.suffix}"
                            )

                            # Rename current log file
                            shutil.move(log_file, rotated_file)

                            # Create new empty log file
                            log_file.touch()

                            rotated.append(rotated_file)
                            logger.info(
                                f"Rotated: {log_file.name} ({file_size/1024/1024:.1f} MB) "
                                f"-> {rotated_file.name}"
                            )

                    except Exception as e:
                        logger.error(f"Error rotating {log_file}: {e}")

        return rotated

    def cleanup_empty_directories(self) -> List[Path]:
        """Remove empty log directories"""
        removed = []

        for log_dir in self.base_path.rglob("*"):
            if log_dir.is_dir():
                try:
                    # Check if directory is empty
                    if not any(log_dir.iterdir()):
                        log_dir.rmdir()
                        removed.append(log_dir)
                        logger.info(f"Removed empty directory: {log_dir}")

                except Exception as e:
                    logger.error(f"Error checking directory {log_dir}: {e}")

        return removed

    def analyze_log_sizes(self) -> Dict[str, Any]:
        """Analyze current log file sizes and usage"""
        analysis = {
            "total_size": 0,
            "by_type": {},
            "largest_files": [],
            "recommendations": [],
        }

        # Calculate sizes by log type
        for log_type in self.retention_periods.keys():
            log_dir = self.base_path / log_type
            if not log_dir.exists():
                continue

            type_size = 0
            file_count = 0

            for log_file in log_dir.rglob("*"):
                if log_file.is_file():
                    try:
                        file_size = log_file.stat().st_size
                        type_size += file_size
                        file_count += 1

                        # Track largest files
                        analysis["largest_files"].append(
                            {"path": str(log_file), "size": file_size, "type": log_type}
                        )

                    except Exception as e:
                        logger.error(f"Error analyzing {log_file}: {e}")

            analysis["by_type"][log_type] = {
                "size_bytes": type_size,
                "size_mb": type_size / 1024 / 1024,
                "file_count": file_count,
            }

            analysis["total_size"] += type_size

        # Sort largest files
        analysis["largest_files"].sort(key=lambda x: x["size"], reverse=True)
        analysis["largest_files"] = analysis["largest_files"][:10]  # Top 10

        # Generate recommendations
        total_mb = analysis["total_size"] / 1024 / 1024

        if total_mb > 1000:  # More than 1 GB
            analysis["recommendations"].append(
                f"CRITICAL: Total log size is {total_mb:.1f} MB. "
                "Consider more aggressive cleanup or archiving."
            )
        elif total_mb > 500:
            analysis["recommendations"].append(
                f"WARNING: Total log size is {total_mb:.1f} MB. "
                "Review retention policies."
            )

        # Check individual log types
        for log_type, stats in analysis["by_type"].items():
            if stats["size_mb"] > 100:
                analysis["recommendations"].append(
                    f"{log_type} logs are {stats['size_mb']:.1f} MB. "
                    "Consider reducing log level or frequency."
                )

        return analysis

    def run_cleanup(
        self,
        compress: bool = True,
        delete: bool = True,
        rotate: bool = True,
        analyze: bool = True,
    ) -> Dict[str, Any]:
        """Run complete cleanup process"""
        logger.info("Starting log cleanup process")

        results = {
            "timestamp": datetime.now().isoformat(),
            "compressed": [],
            "deleted": [],
            "rotated": [],
            "empty_dirs_removed": [],
            "analysis": {},
        }

        try:
            # Step 1: Find and process old logs
            for log_type in self.retention_periods.keys():
                old_logs = self.find_old_logs(log_type)

                if compress and old_logs:
                    compressed = self.compress_old_logs(old_logs)
                    results["compressed"].extend(compressed)

                if delete and old_logs:
                    # Get logs that are very old (including newly compressed ones)
                    very_old_logs = self.find_old_logs(log_type)
                    deleted = self.delete_very_old_logs(very_old_logs)
                    results["deleted"].extend(deleted)

            # Step 2: Rotate large logs
            if rotate:
                rotated = self.rotate_large_logs()
                results["rotated"].extend(rotated)

            # Step 3: Clean up empty directories
            empty_dirs = self.cleanup_empty_directories()
            results["empty_dirs_removed"].extend(empty_dirs)

            # Step 4: Analyze current state
            if analyze:
                analysis = self.analyze_log_sizes()
                results["analysis"] = analysis

            # Summary
            results["summary"] = {
                "compressed_count": len(results["compressed"]),
                "deleted_count": len(results["deleted"]),
                "rotated_count": len(results["rotated"]),
                "empty_dirs_count": len(results["empty_dirs_removed"]),
                "total_size_mb": (
                    results["analysis"].get("total_size", 0) / 1024 / 1024
                    if results["analysis"]
                    else 0
                ),
            }

            logger.info("Log cleanup completed successfully")

        except Exception as e:
            logger.error(f"Cleanup process failed: {e}")
            results["error"] = str(e)

        return results

    def generate_report(self, results: Dict[str, Any]) -> str:
        """Generate a human-readable cleanup report"""
        report = []

        report.append("=" * 60)
        report.append("Beaver's Choice Paper Company - Log Cleanup Report")
        report.append("=" * 60)
        report.append(f"Timestamp: {results.get('timestamp', 'Unknown')}")
        report.append("")

        summary = results.get("summary", {})

        report.append("CLEANUP SUMMARY:")
        report.append(f"  Compressed files: {summary.get('compressed_count', 0)}")
        report.append(f"  Deleted files: {summary.get('deleted_count', 0)}")
        report.append(f"  Rotated files: {summary.get('rotated_count', 0)}")
        report.append(
            f"  Empty directories removed: {summary.get('empty_dirs_count', 0)}"
        )
        report.append(
            f"  Total log size after cleanup: {summary.get('total_size_mb', 0):.1f} MB"
        )
        report.append("")

        # Show some details
        if results.get("compressed"):
            report.append("RECENTLY COMPRESSED (first 5):")
            for log_file in results["compressed"][:5]:
                report.append(f"  • {Path(log_file).name}")
            if len(results["compressed"]) > 5:
                report.append(f"  ... and {len(results['compressed']) - 5} more")
            report.append("")

        if results.get("deleted"):
            report.append("RECENTLY DELETED (first 5):")
            for log_file in results["deleted"][:5]:
                report.append(f"  • {Path(log_file).name}")
            if len(results["deleted"]) > 5:
                report.append(f"  ... and {len(results['deleted']) - 5} more")
            report.append("")

        # Analysis section
        analysis = results.get("analysis", {})
        if analysis:
            report.append("STORAGE ANALYSIS:")
            report.append(
                f"  Total size: {analysis.get('total_size', 0) / 1024 / 1024:.1f} MB"
            )
            report.append("")

            report.append("  Breakdown by log type:")
            for log_type, stats in analysis.get("by_type", {}).items():
                report.append(
                    f"    {log_type}: {stats.get('size_mb', 0):.1f} MB "
                    f"({stats.get('file_count', 0)} files)"
                )

            report.append("")

            # Largest files
            largest_files = analysis.get("largest_files", [])
            if largest_files:
                report.append("  LARGEST FILES:")
                for file_info in largest_files[:5]:
                    size_mb = file_info["size"] / 1024 / 1024
                    report.append(
                        f"    • {Path(file_info['path']).name}: {size_mb:.1f} MB"
                    )

            report.append("")

            # Recommendations
            recommendations = analysis.get("recommendations", [])
            if recommendations:
                report.append("RECOMMENDATIONS:")
                for rec in recommendations:
                    report.append(f"  • {rec}")
                report.append("")

        if results.get("error"):
            report.append("ERRORS:")
            report.append(f"  {results['error']}")
            report.append("")

        report.append("Cleanup log: data/logs/system_logs/cleanup.log")

        return "\n".join(report)


def main():
    """Main cleanup function"""
    import argparse

    parser = argparse.ArgumentParser(
        description="Beaver's Choice Paper Company - Log Cleanup"
    )

    parser.add_argument(
        "--no-compress", action="store_true", help="Skip compression of old logs"
    )

    parser.add_argument(
        "--no-delete", action="store_true", help="Skip deletion of very old logs"
    )

    parser.add_argument(
        "--no-rotate", action="store_true", help="Skip rotation of large logs"
    )

    parser.add_argument(
        "--no-analyze", action="store_true", help="Skip storage analysis"
    )

    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Show what would be done without making changes",
    )

    parser.add_argument("--log-path", default="data/logs", help="Path to log directory")

    parser.add_argument(
        "--output",
        choices=["text", "json", "both"],
        default="text",
        help="Output format",
    )

    parser.add_argument("--save", metavar="FILE", help="Save results to file")

    args = parser.parse_args()

    manager = LogCleanupManager(base_path=args.log_path)

    if args.dry_run:
        logger.info("DRY RUN - No changes will be made")

        # Just analyze
        analysis = manager.analyze_log_sizes()

        results = {
            "timestamp": datetime.now().isoformat(),
            "dry_run": True,
            "analysis": analysis,
        }

    else:
        # Run actual cleanup
        results = manager.run_cleanup(
            compress=not args.no_compress,
            delete=not args.no_delete,
            rotate=not args.no_rotate,
            analyze=not args.no_analyze,
        )

    # Output results
    if args.output in ["text", "both"]:
        print(manager.generate_report(results))

    if args.output in ["json", "both"]:
        import json

        # Convert Path objects to strings for JSON serialization
        def convert_paths(obj):
            if isinstance(obj, Path):
                return str(obj)
            elif isinstance(obj, list):
                return [convert_paths(item) for item in obj]
            elif isinstance(obj, dict):
                return {k: convert_paths(v) for k, v in obj.items()}
            else:
                return obj

        json_results = convert_paths(results)
        print(json.dumps(json_results, indent=2))

    # Save results if requested
    if args.save and not args.dry_run:
        import json

        def convert_paths(obj):
            if isinstance(obj, Path):
                return str(obj)
            elif isinstance(obj, list):
                return [convert_paths(item) for item in obj]
            elif isinstance(obj, dict):
                return {k: convert_paths(v) for k, v in obj.items()}
            else:
                return obj

        with open(args.save, "w") as f:
            json.dump(convert_paths(results), f, indent=2)

        print(f"\nResults saved to: {args.save}")

    return 0


if __name__ == "__main__":
    try:
        exit_code = main()
        sys.exit(exit_code)
    except KeyboardInterrupt:
        print("\nCleanup interrupted by user")
        sys.exit(1)
    except Exception as e:
        logger.error(f"Cleanup script failed: {e}")
        import traceback

        traceback.print_exc()
        sys.exit(1)
