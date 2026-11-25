"""Persistent repository for NEXUS missions (Phase 9).

Stores mission state, events, telemetry, git diffs, and evaluation results on disk
so missions survive server restarts and can be inspected historically.

Source: docs/ARCHITECTURE.md, docs/ARCHITECTURE.md
"""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any


class MissionRepository:
    """JSON file-backed mission repository with atomic write operations."""

    def __init__(self, storage_dir: str | Path | None = None) -> None:
        if storage_dir is None:
            storage_dir = Path(os.getenv("NEXUS_DATA_DIR", "data")) / "missions"
        self.storage_dir = Path(storage_dir)
        self.storage_dir.mkdir(parents=True, exist_ok=True)

    def _file_path(self, mission_id: str) -> Path:
        safe_id = "".join(c for c in mission_id if c.isalnum() or c in ("-", "_"))
        return self.storage_dir / f"{safe_id}.json"

    def save(self, record: dict[str, Any]) -> None:
        """Persist a mission record atomically to disk with retry for Windows file locks."""
        import time

        mission_id = record.get("mission_id")
        if not mission_id:
            raise ValueError("Record must contain 'mission_id'")

        dest = self._file_path(mission_id)
        tmp = dest.with_suffix(f".tmp.{os.getpid()}")
        content = json.dumps(record, indent=2, default=str)
        tmp.write_text(content, encoding="utf-8")

        # On Windows, os.replace can fail with WinError 5 if dest is currently open for reading.
        for attempt in range(10):
            try:
                os.replace(tmp, dest)
                return
            except PermissionError:
                if attempt < 9:
                    time.sleep(0.05 * (attempt + 1))
                else:
                    # Fallback: direct write if replace is blocked
                    try:
                        dest.write_text(content, encoding="utf-8")
                    except Exception:
                        pass
                    try:
                        tmp.unlink(missing_ok=True)
                    except Exception:
                        pass

    def get(self, mission_id: str) -> dict[str, Any] | None:
        """Retrieve a persisted mission record by ID with retry for transient file locks."""
        import time

        dest = self._file_path(mission_id)
        if not dest.exists():
            return None
        for attempt in range(5):
            try:
                return json.loads(dest.read_text(encoding="utf-8"))
            except (PermissionError, json.JSONDecodeError):
                if attempt < 4:
                    time.sleep(0.05)
            except Exception:
                return None
        return None

    def list_all(self) -> list[dict[str, Any]]:
        """List all persisted mission records sorted newest to oldest."""
        records: list[dict[str, Any]] = []
        if not self.storage_dir.exists():
            return records

        for file_path in self.storage_dir.glob("*.json"):
            try:
                data = json.loads(file_path.read_text(encoding="utf-8"))
                records.append(data)
            except Exception:
                continue

        # Sort by created_at descending
        records.sort(key=lambda r: r.get("created_at", 0), reverse=True)
        return records

    def delete(self, mission_id: str) -> bool:
        """Delete a mission record from disk."""
        dest = self._file_path(mission_id)
        if dest.exists():
            dest.unlink()
            return True
        return False

    def mark_interrupted(self) -> int:
        """Flag missions left 'running' by a previous process.

        Called once at startup: nothing can still be executing them, so leaving
        them as 'running' would show ghost missions forever. The lifecycle state
        is left as-is so the record still shows where the mission stopped.
        """
        count = 0
        for record in self.list_all():
            if record.get("status") == "running":
                record["status"] = "interrupted"
                record["latest_action"] = "Server stopped before the mission finished"
                self.save(record)
                count += 1
        return count
