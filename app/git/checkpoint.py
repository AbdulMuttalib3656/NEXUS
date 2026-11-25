"""
Git checkpoint — create pre-mission recovery points.

Source: docs/23-git-workflow.md §2–3, §9
Security: docs/08-security-specification.md §9

Checkpoint is a REQUIRED, blocking precondition of mission start:
  1. Verify working tree is clean (dirty → CheckpointError, mission refuses)
  2. Create mission branch: nexus/mission-{mission_id}
  3. Create checkpoint tag: nexus/mission-{mission_id}/checkpoint

The user's original branch is never modified.
"""

from __future__ import annotations

from dataclasses import dataclass

import git as gitlib
from git import GitCommandError, InvalidGitRepositoryError, Repo

from app.observability.logger import get_logger

_log = get_logger("app.git.checkpoint")


class CheckpointError(Exception):
    """Raised when checkpoint creation fails (dirty tree, git error, etc.)."""


@dataclass
class CheckpointResult:
    """Result of a successful checkpoint creation."""
    mission_id: str
    checkpoint_tag: str
    mission_branch: str
    starting_sha: str
    original_branch: str | None  # None if HEAD was detached


def mission_branch_name(mission_id: str) -> str:
    return f"nexus/mission-{mission_id}"


def checkpoint_tag_name(mission_id: str) -> str:
    return f"nexus/mission-{mission_id}/checkpoint"


def create_checkpoint(repo_path: str, mission_id: str) -> CheckpointResult:
    """
    Create a Git checkpoint for the given mission.

    Steps:
    1. Open repo
    2. Verify working tree is clean
    3. Record starting SHA and current branch
    4. Create mission branch off starting commit
    5. Create checkpoint tag at starting commit

    Raises CheckpointError on any failure.
    """
    try:
        repo = Repo(repo_path)
    except (InvalidGitRepositoryError, gitlib.exc.NoSuchPathError) as exc:
        raise CheckpointError(f"Cannot open repository at '{repo_path}': {exc}") from exc

    # 1. Verify clean working tree
    if repo.is_dirty(untracked_files=True):
        untracked = repo.untracked_files
        changed = [item.a_path for item in repo.index.diff(None)]
        raise CheckpointError(
            f"Working tree is not clean — cannot create checkpoint. "
            f"Uncommitted changes: {changed}. Untracked files: {untracked}. "
            "Commit or stash changes before starting a NEXUS mission "
            "(docs/23-git-workflow.md §9)."
        )

    # 2. Record starting state
    try:
        starting_sha = repo.head.commit.hexsha
    except ValueError as exc:
        raise CheckpointError(
            f"Repository has no commits — cannot create checkpoint: {exc}"
        ) from exc

    try:
        original_branch = repo.active_branch.name
    except TypeError:
        # Detached HEAD
        original_branch = None

    branch_name = mission_branch_name(mission_id)
    tag_name = checkpoint_tag_name(mission_id)

    # 3. Create mission branch
    try:
        if branch_name in [b.name for b in repo.branches]:
            raise CheckpointError(
                f"Mission branch '{branch_name}' already exists — "
                "mission_id collision or prior incomplete mission."
            )
        mission_branch = repo.create_head(branch_name, commit=starting_sha)
        mission_branch.checkout()
    except GitCommandError as exc:
        raise CheckpointError(f"Failed to create mission branch '{branch_name}': {exc}") from exc

    # 4. Create checkpoint tag
    try:
        if tag_name in [t.name for t in repo.tags]:
            raise CheckpointError(
                f"Checkpoint tag '{tag_name}' already exists."
            )
        repo.create_tag(tag_name, ref=starting_sha, message=f"NEXUS checkpoint for mission {mission_id}")
    except GitCommandError as exc:
        raise CheckpointError(f"Failed to create checkpoint tag '{tag_name}': {exc}") from exc

    result = CheckpointResult(
        mission_id=mission_id,
        checkpoint_tag=tag_name,
        mission_branch=branch_name,
        starting_sha=starting_sha,
        original_branch=original_branch,
    )

    _log.info(
        f"Checkpoint created for mission {mission_id}: "
        f"tag={tag_name} branch={branch_name} sha={starting_sha[:8]}",
        extra={
            "mission_id": mission_id,
            "checkpoint_tag": tag_name,
            "mission_branch": branch_name,
            "starting_sha": starting_sha,
        },
    )
    return result


def verify_checkpoint_exists(repo_path: str, mission_id: str) -> bool:
    """
    Return True if the checkpoint tag for mission_id exists in the repo.
    Used as a precondition check before ROLLBACK.
    """
    try:
        repo = Repo(repo_path)
        tag_name = checkpoint_tag_name(mission_id)
        return tag_name in [t.name for t in repo.tags]
    except Exception:  # noqa: BLE001
        return False
