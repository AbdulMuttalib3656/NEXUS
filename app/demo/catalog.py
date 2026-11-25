"""Demo catalog loading service for NEXUS.

Reads repositories from demo/catalog/repositories.json and tasks from
demo/catalog/tasks.json.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent.parent
CATALOG_DIR = ROOT / "demo" / "catalog"
REPOS_PATH = CATALOG_DIR / "repositories.json"
TASKS_PATH = CATALOG_DIR / "tasks.json"


def get_demo_repositories() -> list[dict[str, Any]]:
    """Return list of all 6 canonical demo repositories."""
    if not REPOS_PATH.exists():
        return []
    with open(REPOS_PATH, "r", encoding="utf-8") as f:
        data = json.load(f)
    return list(data.values())


def get_demo_repository(name: str) -> dict[str, Any] | None:
    """Return single repository manifest by name."""
    repos = {r["name"]: r for r in get_demo_repositories()}
    return repos.get(name)


def get_demo_tasks(repository_name: str | None = None) -> list[dict[str, Any]]:
    """Return all 20 demo tasks, optionally filtered by repository."""
    if not TASKS_PATH.exists():
        return []
    with open(TASKS_PATH, "r", encoding="utf-8") as f:
        tasks = json.load(f)
    if repository_name:
        return [t for t in tasks if t.get("repository") == repository_name]
    return tasks


def get_demo_task(task_id: str) -> dict[str, Any] | None:
    """Return single demo task by task_id."""
    tasks = get_demo_tasks()
    for t in tasks:
        if t["task_id"] == task_id:
            return t
    return None
