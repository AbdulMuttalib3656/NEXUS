"""Demo orchestration service for NEXUS.

Ensures real execution on an isolated ephemeral clone of the canonical demo
repository without ever mutating the canonical repository itself.
"""

from __future__ import annotations

import tempfile
from pathlib import Path

from git import Repo

from app.demo.catalog import get_demo_repository, get_demo_task
from app.demo.task_manifest import get_task_implementation
from app.observability.logger import get_logger
from app.schemas.mission import MissionCreateRequest, RepositorySourceSchema
from app.services.mission_service import MissionService

_log = get_logger("app.services.demo_service")
ROOT = Path(__file__).resolve().parent.parent.parent


class DemoService:
    """Manages isolated Demo task execution against canonical repositories."""

    def __init__(self, mission_service: MissionService | None = None) -> None:
        self.mission_service = mission_service or MissionService()

    def launch_demo_mission(
        self,
        task_id: str,
        provider: str = "groq",
        model: str | None = None,
    ) -> tuple[str, Path]:
        """Prepare isolated workspace from canonical repository and create mission."""
        task = get_demo_task(task_id)
        if not task:
            raise KeyError(f"Demo task '{task_id}' not found in catalog")

        repo_name = task["repository"]
        repo_meta = get_demo_repository(repo_name)
        if not repo_meta:
            raise KeyError(f"Canonical repository '{repo_name}' not found in catalog")

        canonical_path = Path(repo_meta["path"])
        if not canonical_path.exists() and repo_meta.get("relative_path"):
            canonical_path = ROOT / repo_meta["relative_path"]
        base_commit = task["repository_base_commit"]

        # Ephemeral workspace directory
        workspace_dir = Path(tempfile.mkdtemp(prefix=f"nexus_demo_{task_id}_"))

        # Clone canonical repo into isolated workspace
        Repo.clone_from(str(canonical_path), str(workspace_dir))
        isolated_repo = Repo(str(workspace_dir))
        target_commit = base_commit
        try:
            isolated_repo.git.checkout(target_commit)
        except Exception:
            fallback_commit = repo_meta.get("canonical_base_commit")
            if fallback_commit and fallback_commit != target_commit:
                isolated_repo.git.checkout(fallback_commit)

        # Retrieve canonical task modifications
        impl = get_task_implementation(task_id)

        # Build mission request
        req = MissionCreateRequest(
            title=f"Demo: {task['title']} ({task['difficulty']})",
            mode="DEMO",
            spec_text=task["description"],
            acceptance_criteria=task["acceptance_criteria"],
            repository_source=RepositorySourceSchema(
                type="local_path",
                path=str(workspace_dir),
            ),
            provider=provider,
            model=model,
            max_steps=15,
            config_overrides={
                "task_id": task_id,
                "demo": True,
                "difficulty": task["difficulty"],
                "file_edits": impl.get("file_edits", []),
                "commit_message": impl.get("commit_message", f"feat: {task_id}"),
                "changes_summary": impl.get("changes_summary", ""),
                "files_touched": impl.get("files_touched", []),
            },
        )

        mission_resp = self.mission_service.create_mission(req)
        return mission_resp.mission_id, workspace_dir
