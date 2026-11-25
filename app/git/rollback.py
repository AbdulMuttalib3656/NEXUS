"""
Git rollback — restore mission workspace to pre-mission checkpoint.

Source: docs/23-git-workflow.md §8, §11, §12
Security: docs/08-security-specification.md §21

Rollback rules:
  - Restores ONLY the mission branch to the checkpoint SHA
  - User's original branch is NEVER touched
  - Mission branch is preserved (not deleted) for post-mortem inspection
  - Git error during restoration → RollbackError → mission escalates to FAILED
  - Only callable by the controller (enforced in ToolRegistry.call)

Implementation of docs/23-git-workflow.md §11:
  "Reset in the ROLLBACK sense means checking out the checkpoint tag's tree
   onto the mission branch (effectively git reset --hard <checkpoint> on the
   mission branch only)"
"""

from __future__ import annotations

from dataclasses import dataclass

import git as gitlib
from git import GitCommandError, InvalidGitRepositoryError, Repo

from app.git.checkpoint import checkpoint_tag_name, mission_branch_name, verify_checkpoint_exists
from app.observability.logger import get_logger

_log = get_logger("app.git.rollback")


class RollbackError(Exception):
    """
    Raised when rollback itself fails.

    Per docs/23-git-workflow.md §12, this is a high-severity case:
    the mission escalates to FAILED with this as evidence.
    NEXUS does not attempt further Git operations on an already-erroring state.
    """


@dataclass
class RollbackResult:
    """Result of a successful rollback."""
    mission_id: str
    restored_sha: str
    mission_branch: str
    checkpoint_tag: str


def restore_checkpoint(repo_path: str, mission_id: str) -> RollbackResult:
    """
    Restore the mission branch to the pre-mission checkpoint.

    Steps:
    1. Verify checkpoint tag exists
    2. Check out the mission branch
    3. git reset --hard <checkpoint_tag>
    4. Verify restored SHA matches checkpoint SHA

    IMPORTANT:
    - Only the mission branch is modified
    - The user's original branch is never checked out or modified
    - The mission branch is NOT deleted (preserved for inspection)

    Raises RollbackError on any failure.
    """
    if not verify_checkpoint_exists(repo_path, mission_id):
        raise RollbackError(
            f"Checkpoint tag does not exist for mission {mission_id}. "
            "Cannot rollback without a checkpoint "
            "(docs/23-git-workflow.md Hard Rule)."
        )

    try:
        repo = Repo(repo_path)
    except (InvalidGitRepositoryError, gitlib.exc.NoSuchPathError) as exc:
        raise RollbackError(f"Cannot open repository at '{repo_path}': {exc}") from exc

    tag_name = checkpoint_tag_name(mission_id)
    branch_name = mission_branch_name(mission_id)

    # 1. Resolve checkpoint tag to SHA
    try:
        tag_ref = repo.tags[tag_name]
        checkpoint_sha = tag_ref.commit.hexsha
    except (IndexError, KeyError, AttributeError) as exc:
        raise RollbackError(f"Cannot resolve checkpoint tag '{tag_name}': {exc}") from exc

    # 2. Ensure we are on the mission branch (or check it out)
    try:
        current_branch_name = repo.active_branch.name
    except TypeError:
        current_branch_name = None  # detached HEAD

    if current_branch_name != branch_name:
        try:
            mission_branch = repo.heads[branch_name]
            mission_branch.checkout()
        except (IndexError, GitCommandError) as exc:
            raise RollbackError(
                f"Cannot check out mission branch '{branch_name}': {exc}"
            ) from exc

    # 3. Reset --hard to checkpoint
    try:
        repo.git.reset("--hard", checkpoint_sha)
    except GitCommandError as exc:
        raise RollbackError(
            f"git reset --hard {checkpoint_sha[:8]} failed: {exc}"
        ) from exc

    # 4. Verify restored state
    restored_sha = repo.head.commit.hexsha
    if restored_sha != checkpoint_sha:
        raise RollbackError(
            f"Rollback verification failed: expected {checkpoint_sha[:8]}, "
            f"got {restored_sha[:8]}"
        )

    result = RollbackResult(
        mission_id=mission_id,
        restored_sha=restored_sha,
        mission_branch=branch_name,
        checkpoint_tag=tag_name,
    )

    _log.info(
        f"Rollback complete for mission {mission_id}: "
        f"restored to {restored_sha[:8]} on branch '{branch_name}'",
        extra={
            "mission_id": mission_id,
            "restored_sha": restored_sha,
            "mission_branch": branch_name,
            "checkpoint_tag": tag_name,
        },
    )
    return result
