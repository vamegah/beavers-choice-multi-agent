# src/utils/helpers/file_helpers.py
"""
File handling utilities for Beaver's Choice Paper Company
"""
import csv
import gzip
import hashlib
import json
import logging
import os
import pickle
import shutil
from datetime import datetime
from pathlib import Path
from typing import Any, BinaryIO, Dict, List, Optional, Union

import yaml

logger = logging.getLogger(__name__)


class FileHelper:
    """Base file helper with common operations"""

    @staticmethod
    def ensure_directory(path: Union[str, Path]) -> Path:
        """Ensure directory exists, create if not"""
        path = Path(path)
        path.mkdir(parents=True, exist_ok=True)
        return path

    @staticmethod
    def get_file_hash(file_path: Union[str, Path], algorithm: str = "sha256") -> str:
        """Calculate file hash"""
        file_path = Path(file_path)
        if not file_path.exists():
            raise FileNotFoundError(f"File not found: {file_path}")

        hash_func = hashlib.new(algorithm)

        with open(file_path, "rb") as f:
            for chunk in iter(lambda: f.read(4096), b""):
                hash_func.update(chunk)

        return hash_func.hexdigest()

    @staticmethod
    def backup_file(
        file_path: Union[str, Path],
        backup_dir: Optional[Union[str, Path]] = None,
        keep_versions: int = 5,
    ) -> Path:
        """Create a backup of a file"""
        file_path = Path(file_path)

        if not file_path.exists():
            raise FileNotFoundError(f"File not found: {file_path}")

        # Create backup directory
        if backup_dir is None:
            backup_dir = file_path.parent / "backups"
        backup_dir = Path(backup_dir)
        backup_dir.mkdir(parents=True, exist_ok=True)

        # Create backup filename with timestamp
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        backup_name = f"{file_path.stem}_{timestamp}{file_path.suffix}"
        backup_path = backup_dir / backup_name

        # Copy file
        shutil.copy2(file_path, backup_path)
        logger.info(f"Backup created: {backup_path}")

        # Clean up old backups
        FileHelper._cleanup_old_backups(backup_dir, keep_versions)

        return backup_path

    @staticmethod
    def _cleanup_old_backups(backup_dir: Path, keep_versions: int):
        """Clean up old backup files"""
        backup_files = sorted(
            backup_dir.glob("*.*"), key=lambda x: x.stat().st_mtime, reverse=True
        )

        for old_backup in backup_files[keep_versions:]:
            try:
                old_backup.unlink()
                logger.debug(f"Removed old backup: {old_backup}")
            except Exception as e:
                logger.warning(f"Failed to remove old backup {old_backup}: {e}")

    @staticmethod
    def compress_file(
        file_path: Union[str, Path], remove_original: bool = False
    ) -> Path:
        """Compress a file using gzip"""
        file_path = Path(file_path)

        if not file_path.exists():
            raise FileNotFoundError(f"File not found: {file_path}")

        compressed_path = file_path.with_suffix(file_path.suffix + ".gz")

        with open(file_path, "rb") as f_in:
            with gzip.open(compressed_path, "wb") as f_out:
                shutil.copyfileobj(f_in, f_out)

        if remove_original:
            file_path.unlink()

        logger.info(f"File compressed: {compressed_path}")
        return compressed_path

    @staticmethod
    def decompress_file(
        file_path: Union[str, Path], remove_compressed: bool = False
    ) -> Path:
        """Decompress a gzipped file"""
        file_path = Path(file_path)

        if not file_path.exists():
            raise FileNotFoundError(f"File not found: {file_path}")

        if file_path.suffix != ".gz":
            raise ValueError(f"File is not gzipped: {file_path}")

        decompressed_path = file_path.with_suffix("")  # Remove .gz

        with gzip.open(file_path, "rb") as f_in:
            with open(decompressed_path, "wb") as f_out:
                shutil.copyfileobj(f_in, f_out)

        if remove_compressed:
            file_path.unlink()

        logger.info(f"File decompressed: {decompressed_path}")
        return decompressed_path


class CSVHelper:
    """CSV file operations helper"""

    @staticmethod
    def read_csv(
        file_path: Union[str, Path], encoding: str = "utf-8", delimiter: str = ","
    ) -> List[Dict[str, Any]]:
        """Read CSV file into list of dictionaries"""
        file_path = Path(file_path)

        if not file_path.exists():
            raise FileNotFoundError(f"CSV file not found: {file_path}")

        rows = []
        with open(file_path, "r", encoding=encoding) as f:
            reader = csv.DictReader(f, delimiter=delimiter)
            for row in reader:
                rows.append(row)

        logger.debug(f"Read {len(rows)} rows from {file_path}")
        return rows

    @staticmethod
    def write_csv(
        data: List[Dict[str, Any]],
        file_path: Union[str, Path],
        fieldnames: Optional[List[str]] = None,
        encoding: str = "utf-8",
        delimiter: str = ",",
    ) -> Path:
        """Write list of dictionaries to CSV file"""
        file_path = Path(file_path)

        # Ensure directory exists
        file_path.parent.mkdir(parents=True, exist_ok=True)

        if not fieldnames and data:
            fieldnames = list(data[0].keys())

        with open(file_path, "w", encoding=encoding, newline="") as f:
            writer = csv.DictWriter(f, fieldnames=fieldnames, delimiter=delimiter)
            writer.writeheader()
            writer.writerows(data)

        logger.debug(f"Wrote {len(data)} rows to {file_path}")
        return file_path

    @staticmethod
    def append_csv(
        data: List[Dict[str, Any]],
        file_path: Union[str, Path],
        fieldnames: Optional[List[str]] = None,
        encoding: str = "utf-8",
        delimiter: str = ",",
    ) -> Path:
        """Append data to existing CSV file"""
        file_path = Path(file_path)

        if not fieldnames and data:
            fieldnames = list(data[0].keys())

        file_exists = file_path.exists()

        with open(file_path, "a", encoding=encoding, newline="") as f:
            writer = csv.DictWriter(f, fieldnames=fieldnames, delimiter=delimiter)

            if not file_exists:
                writer.writeheader()

            writer.writerows(data)

        logger.debug(f"Appended {len(data)} rows to {file_path}")
        return file_path


class JSONHelper:
    """JSON file operations helper"""

    @staticmethod
    def read_json(
        file_path: Union[str, Path], encoding: str = "utf-8"
    ) -> Union[Dict[str, Any], List[Any]]:
        """Read JSON file"""
        file_path = Path(file_path)

        if not file_path.exists():
            raise FileNotFoundError(f"JSON file not found: {file_path}")

        with open(file_path, "r", encoding=encoding) as f:
            data = json.load(f)

        logger.debug(f"Read JSON from {file_path}")
        return data

    @staticmethod
    def write_json(
        data: Union[Dict[str, Any], List[Any]],
        file_path: Union[str, Path],
        indent: int = 2,
        encoding: str = "utf-8",
    ) -> Path:
        """Write data to JSON file"""
        file_path = Path(file_path)

        # Ensure directory exists
        file_path.parent.mkdir(parents=True, exist_ok=True)

        with open(file_path, "w", encoding=encoding) as f:
            json.dump(data, f, indent=indent, default=str)

        logger.debug(f"Wrote JSON to {file_path}")
        return file_path

    @staticmethod
    def read_jsonl(
        file_path: Union[str, Path], encoding: str = "utf-8"
    ) -> List[Dict[str, Any]]:
        """Read JSONL (JSON Lines) file"""
        file_path = Path(file_path)

        if not file_path.exists():
            raise FileNotFoundError(f"JSONL file not found: {file_path}")

        data = []
        with open(file_path, "r", encoding=encoding) as f:
            for line in f:
                line = line.strip()
                if line:
                    try:
                        data.append(json.loads(line))
                    except json.JSONDecodeError as e:
                        logger.warning(f"Failed to parse JSON line: {e}")

        logger.debug(f"Read {len(data)} lines from JSONL file {file_path}")
        return data

    @staticmethod
    def write_jsonl(
        data: List[Dict[str, Any]], file_path: Union[str, Path], encoding: str = "utf-8"
    ) -> Path:
        """Write data to JSONL file"""
        file_path = Path(file_path)

        # Ensure directory exists
        file_path.parent.mkdir(parents=True, exist_ok=True)

        with open(file_path, "w", encoding=encoding) as f:
            for item in data:
                json.dump(item, f, default=str)
                f.write("\n")

        logger.debug(f"Wrote {len(data)} lines to JSONL file {file_path}")
        return file_path


class YAMLHelper:
    """YAML file operations helper"""

    @staticmethod
    def read_yaml(
        file_path: Union[str, Path], encoding: str = "utf-8"
    ) -> Union[Dict[str, Any], List[Any]]:
        """Read YAML file"""
        file_path = Path(file_path)

        if not file_path.exists():
            raise FileNotFoundError(f"YAML file not found: {file_path}")

        with open(file_path, "r", encoding=encoding) as f:
            data = yaml.safe_load(f)

        logger.debug(f"Read YAML from {file_path}")
        return data

    @staticmethod
    def write_yaml(
        data: Union[Dict[str, Any], List[Any]],
        file_path: Union[str, Path],
        default_flow_style: bool = False,
        encoding: str = "utf-8",
    ) -> Path:
        """Write data to YAML file"""
        file_path = Path(file_path)

        # Ensure directory exists
        file_path.parent.mkdir(parents=True, exist_ok=True)

        with open(file_path, "w", encoding=encoding) as f:
            yaml.dump(
                data, f, default_flow_style=default_flow_style, default_style=None
            )

        logger.debug(f"Wrote YAML to {file_path}")
        return file_path


class PickleHelper:
    """Pickle file operations helper (for Python objects)"""

    @staticmethod
    def save_pickle(
        obj: Any, file_path: Union[str, Path], protocol: int = pickle.HIGHEST_PROTOCOL
    ) -> Path:
        """Save Python object to pickle file"""
        file_path = Path(file_path)

        # Ensure directory exists
        file_path.parent.mkdir(parents=True, exist_ok=True)

        with open(file_path, "wb") as f:
            pickle.dump(obj, f, protocol=protocol)

        logger.debug(f"Saved pickle to {file_path}")
        return file_path

    @staticmethod
    def load_pickle(file_path: Union[str, Path]) -> Any:
        """Load Python object from pickle file"""
        file_path = Path(file_path)

        if not file_path.exists():
            raise FileNotFoundError(f"Pickle file not found: {file_path}")

        with open(file_path, "rb") as f:
            obj = pickle.load(f)

        logger.debug(f"Loaded pickle from {file_path}")
        return obj

    @staticmethod
    def save_compressed_pickle(
        obj: Any, file_path: Union[str, Path], protocol: int = pickle.HIGHEST_PROTOCOL
    ) -> Path:
        """Save Python object to compressed pickle file"""
        file_path = Path(file_path)

        # Ensure directory exists
        file_path.parent.mkdir(parents=True, exist_ok=True)

        with gzip.open(file_path, "wb") as f:
            pickle.dump(obj, f, protocol=protocol)

        logger.debug(f"Saved compressed pickle to {file_path}")
        return file_path

    @staticmethod
    def load_compressed_pickle(file_path: Union[str, Path]) -> Any:
        """Load Python object from compressed pickle file"""
        file_path = Path(file_path)

        if not file_path.exists():
            raise FileNotFoundError(f"Compressed pickle file not found: {file_path}")

        with gzip.open(file_path, "rb") as f:
            obj = pickle.load(f)

        logger.debug(f"Loaded compressed pickle from {file_path}")
        return obj
