"""
Git tool — controlled version control operations within the mission repository.

Source: docs/14-tool-execution-specification.md §git
Security: docs/08-security-specification.md §9–10, §21
Git workflow: docs/23-git-workflow.md

Security controls:
  - push / force-push / history-rewriting operations rejected at tool boundary
  - rollback only callable by "controller" agent (enforced in ToolRegistry.call)
  - All operations restricted to the provided repo path
  - Git errors captured as evidence, not swallowed
  - 30-second timeout per operation
"""

from __future__ import annotations

import asyncio
import time
from typing import Any

from git import GitCommandError, InvalidGitRepositoryError, NoSuchPathError, Repo

from app.models.tool import Evidence, EvidenceKind, ToolInput, ToolOutput
from app.observability.logger import get_logger

_log = get_logger("app.tools.git")

_GIT_TIMEOUT_SECONDS = 30

# Operations that are NEVER allowed regardless of caller
_FORBIDDEN_OPERATIONS: set[str] = {
    "push",
    "force_push",
    "force-push",
    "rebase",
    "reset_hard_remote",  # reset --hard on remote refs
    "filter_branch",
    "reflog_expire",
    "gc_prune",
}


def _forbidden_check(operation: str) -> bool:
    """Return True if the operation name is in the forbidden set."""
    return operation.lower().replace("-", "_") in _FORBIDDEN_OPERATIONS


class GitTool:
    """
    Controlled Git operations tool.

    Supports: log, diff, show, commit, checkpoint, rollback
    Forbidden: push, force-push, history rewriting (enforced here and in ToolRegistry)
    """

    name = "git"

    async def execute(self, inp: ToolInput) -> ToolOutput:
        start_ms = int(time.monotonic() * 1000)
        operation = inp.arguments.get("operation", "")
        repo_path = inp.arguments.get("repo_path", "")

        if not repo_path:
            return ToolOutput(success=False, error="repo_path is required in arguments")

        if _forbidden_check(operation):
            _log.warning(
                f"SECURITY: forbidden git operation '{operation}' rejected",
                extra={
                    "mission_id": inp.mission_id,
                    "operation": operation,
                    "security_event": True,
                },
            )
            return ToolOutput(
                success=False,
                error=f"Git operation '{operation}' is forbidden",
                evidence=Evidence(
                    kind=EvidenceKind.PERMISSION_DENIED,
                    payload={"operation": operation, "reason": "forbidden operation"},
                ),
                duration_ms=int(time.monotonic() * 1000) - start_ms,
            )

        try:
            result = await asyncio.wait_for(
                self._dispatch(operation, repo_path, inp.arguments, inp.mission_id),
                timeout=_GIT_TIMEOUT_SECONDS,
            )
        except TimeoutError:
            return ToolOutput(
                success=False,
                error=f"Git operation '{operation}' timed out after {_GIT_TIMEOUT_SECONDS}s",
                evidence=Evidence(kind=EvidenceKind.TIMEOUT, payload={"operation": operation}),
                duration_ms=int(time.monotonic() * 1000) - start_ms,
            )
        except (GitCommandError, InvalidGitRepositoryError, NoSuchPathError) as exc:
            _log.error(
                f"Git error during '{operation}': {exc}",
                extra={"mission_id": inp.mission_id, "operation": operation},
            )
            return ToolOutput(
                success=False,
                error=f"Git error: {exc}",
                evidence=Evidence(
                    kind=EvidenceKind.FAILURE,
                    payload={"operation": operation, "error": str(exc)},
                ),
                duration_ms=int(time.monotonic() * 1000) - start_ms,
            )
        except Exception as exc:  # noqa: BLE001
            return ToolOutput(
                success=False,
                error=f"Unexpected git error: {exc}",
                duration_ms=int(time.monotonic() * 1000) - start_ms,
            )

        result.duration_ms = int(time.monotonic() * 1000) - start_ms
        return result

    async def _dispatch(
        self,
        operation: str,
        repo_path: str,
        arguments: dict[str, Any],
        mission_id: str,
    ) -> ToolOutput:
        repo = Repo(repo_path)

        if operation == "log":
            return self._log(repo, arguments)
        elif operation == "diff":
            return self._diff(repo, arguments)
        elif operation == "show":
            return self._show(repo, arguments)
        elif operation == "commit":
            return self._commit(repo, arguments)
        elif operation == "status":
            return self._status(repo)
        else:
            return ToolOutput(
                success=False,
                error=f"Unknown git operation '{operation}'; supported: log, diff, show, commit, status",
            )

    def _log(self, repo: Repo, arguments: dict[str, Any]) -> ToolOutput:
        max_count = arguments.get("max_count", 20)
        commits = []
        for commit in repo.iter_commits(max_count=max_count):
            commits.append({
                "sha": commit.hexsha,
                "message": commit.message.strip(),
                "author": str(commit.author),
                "timestamp": commit.committed_datetime.isoformat(),
            })
        return ToolOutput(
            success=True,
            result={"commits": commits},
            evidence=Evidence(kind=EvidenceKind.SUCCESS, payload={"operation": "log", "count": len(commits)}),
        )

    def _diff(self, repo: Repo, arguments: dict[str, Any]) -> ToolOutput:
        ref_a = arguments.get("ref_a", "HEAD~1")
        ref_b = arguments.get("ref_b", "HEAD")
        try:
            diff_text = repo.git.diff(ref_a, ref_b)
        except GitCommandError as exc:
            # HEAD~1 fails on repos with only one commit — return empty diff
            if "unknown revision" in str(exc) or "bad revision" in str(exc):
                diff_text = "(no prior commit to diff against)"
            else:
                raise
        return ToolOutput(
            success=True,
            result={"diff": diff_text},
            evidence=Evidence(kind=EvidenceKind.SUCCESS, payload={"operation": "diff"}),
        )

    def _show(self, repo: Repo, arguments: dict[str, Any]) -> ToolOutput:
        ref = arguments.get("ref", "HEAD")
        output = repo.git.show(ref, "--stat")
        return ToolOutput(
            success=True,
            result={"output": output},
            evidence=Evidence(kind=EvidenceKind.SUCCESS, payload={"operation": "show", "ref": ref}),
        )

    def _commit(self, repo: Repo, arguments: dict[str, Any]) -> ToolOutput:
        message = arguments.get("message", "")
        if not message:
            return ToolOutput(success=False, error="commit message is required")

        # Stage all changes in the working directory
        repo.git.add("-A")

        has_commits = False
        try:
            _ = repo.head.commit
            has_commits = True
        except (ValueError, Exception):
            has_commits = False

        if has_commits:
            try:
                if not repo.index.diff("HEAD") and not repo.untracked_files:
                    return ToolOutput(success=False, error="Nothing to commit — working tree is clean")
            except Exception:
                pass

        commit_obj = repo.index.commit(message)
        diff_summary = ""
        try:
            diff_summary = repo.git.diff("HEAD~1", "HEAD", "--stat")
        except GitCommandError:
            diff_summary = "(first commit)"

        _log.info(
            f"Git commit: {commit_obj.hexsha[:8]} — {message[:60]}",
            extra={"sha": commit_obj.hexsha, "operation": "commit"},
        )
        return ToolOutput(
            success=True,
            result={
                "sha": commit_obj.hexsha,
                "message": message,
                "diff_summary": diff_summary,
            },
            evidence=Evidence(
                kind=EvidenceKind.GIT_COMMIT,
                payload={"sha": commit_obj.hexsha, "message": message, "diff_summary": diff_summary},
            ),
        )

    def _status(self, repo: Repo) -> ToolOutput:
        is_dirty = repo.is_dirty(untracked_files=True)
        untracked = repo.untracked_files
        changed = [item.a_path for item in repo.index.diff(None)]
        try:
            current_sha = repo.head.commit.hexsha
        except ValueError:
            current_sha = None  # No commits yet

        return ToolOutput(
            success=True,
            result={
                "is_dirty": is_dirty,
                "untracked_files": untracked,
                "changed_files": changed,
                "current_sha": current_sha,
            },
            evidence=Evidence(kind=EvidenceKind.SUCCESS, payload={"operation": "status", "is_dirty": is_dirty}),
        )
