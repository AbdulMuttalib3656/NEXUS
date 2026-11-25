# 23 — Git Workflow

Cross-references: `08-security-specification.md` §9–10, §21, `14-tool-execution-specification.md` (`git` tool), `13-state-machine-specification.md` (ROLLBACK state).

## 1. Repository Initialization

**Existing-repo mode:** the target repository is cloned/checked out into the mission workspace at a fixed commit SHA (from the benchmark task or user-provided ref).
**From-scratch mode:** NEXUS runs `git init` in a fresh mission workspace directory as part of IMPLEMENT's first commit.

## 2. Existing Repository Support

The mission workspace is always a working copy, never the user's original repository path directly, to guarantee the original is untouched regardless of what happens during the mission (defense in depth alongside the checkpoint mechanism in §9).

## 3. Branch Strategy

NEXUS creates a dedicated mission branch (e.g. `nexus/mission-{mission_id}`) off the starting commit. All mission commits land on this branch. The original branch the user was on is never checked out or modified by NEXUS.

## 4. Commit Strategy

Each meaningful unit of agent-produced change is its own commit (one commit per IMPLEMENT invocation, one per REPAIR attempt), never squashed automatically, so the full history of what the mission did is preserved and auditable.

## 5. Agent Commits

Coder and Debugger (repair mode) are the only agents with commit-capable tool access (per `12-agent-contracts.md`). Commit messages are structured: `[NEXUS][{state}] {agent_generated_summary}`.

## 6. Repair Commits

Repair commits reference the `failures.id` and `repairs.id` they address in the commit message trailer, e.g. `NEXUS-Failure-Id: <uuid>`.

## 7. Verification Commits

The Verifier does not commit (read-only per its contract). If a verification pass warrants a marker, RELEASE creates a lightweight tag (e.g. `nexus/mission-{mission_id}/released`), not a commit.

## 8. Rollback

ROLLBACK restores the working tree and branch pointer to the pre-mission checkpoint (§9), then leaves the mission branch in place (not deleted) so the failed attempt remains inspectable — the user's original branch was never touched, so no restoration is needed there.

## 9. Clean Working Tree Requirements

Before any mission begins, NEXUS verifies the target repository's working tree is clean (no uncommitted changes) and creates a checkpoint (a tag, e.g. `nexus/mission-{mission_id}/checkpoint`) at the starting commit. If the working tree is not clean, the mission fails fast at intake rather than risking mixing NEXUS's changes with pre-existing uncommitted user work (DECISION REQUIRED default: refuse to start rather than stash automatically, since silently stashing user work is itself a safety risk).

## 10. Diff Capture

Every commit's diff is captured and stored in `git_operations.diff_summary` (a bounded summary/patch text, per `11-data-model.md`) for dashboard display and audit purposes.

## 11. Repository Reset

"Reset" in the ROLLBACK sense means checking out the checkpoint tag's tree onto the mission branch (effectively `git reset --hard <checkpoint>` on the mission branch only) — never a reset of the user's original branch, and never a force-push anywhere.

## 12. Failure Recovery

If Git itself errors during a required operation (e.g. checkpoint restoration fails), this is captured as evidence and escalates the mission to `FAILED` (see `13-state-machine-specification.md` ROLLBACK state definition) — NEXUS does not attempt further Git operations on an already-erroring repository state without surfacing the problem.

## Hard Rule

NEXUS must never destroy the original repository state without a recoverable checkpoint existing first. This is enforced structurally: checkpoint creation (§9) is a required, blocking precondition of mission start, not an optional step an agent could skip.
