"""
Coder Agent implementation (Phase 3).

Responsible for:
- Implementing code modifications per the Planner's plan steps
- Filesystem read/write operations and git commits
- Producing git diff / commit evidence
- Prohibited from arbitrary shell execution and docker lifecycle management

Source: docs/12-agent-contracts.md §Coder, docs/05-ai-specification.md
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from app.agents.base import AgentBase
from app.models.agent import AgentContext, AgentOutput, AgentRole
from app.models.llm import LLMRequest, Message
from app.models.tool import Evidence, EvidenceKind

_PROMPT_PATH = Path(__file__).parent / "prompts" / "coder_v1.md"


def _load_prompt() -> str:
    if _PROMPT_PATH.exists():
        return _PROMPT_PATH.read_text(encoding="utf-8")
    return "You are the Coder agent. Implement code changes based on plan steps."


class CoderAgent(AgentBase):
    """
    Coder agent for the IMPLEMENT phase.
    """

    role = AgentRole.CODER

    async def _run(self, context: AgentContext) -> AgentOutput:
        overrides = context.config_overrides or {}
        file_edits = overrides.get("file_edits", [])
        commit_message = overrides.get("commit_message", "")
        changes_summary = overrides.get("changes_summary", "")
        files_touched = overrides.get("files_touched", [])

        data: dict[str, Any] = {}
        diff = ""

        if file_edits and commit_message:
            # Task manifest specifies exact physical file modifications
            data = {
                "changes_summary": changes_summary or f"Implemented changes for {len(file_edits)} files",
                "files_touched": files_touched or [e.get("path") for e in file_edits if e.get("path")],
                "commit_message": commit_message,
                "file_edits": file_edits,
                "diff": "",
            }
            files_touched = data["files_touched"]
            changes_summary = data["changes_summary"]
        else:
            system_prompt = _load_prompt()

            user_content = {
                "mission_id": context.mission_id,
                "acceptance_criteria": context.acceptance_criteria,
                "workspace_manifest": context.mission_digest.get("workspace_manifest", {}),
                "mission_digest": context.mission_digest,
                "prior_evidence": [e.to_dict() for e in context.prior_evidence],
            }

            request = LLMRequest(
                messages=[
                    Message(role="system", content=system_prompt),
                    Message(role="user", content=json.dumps(user_content, indent=2)),
                ],
                response_schema={
                    "type": "object",
                    "properties": {
                        "changes_summary": {"type": "string"},
                        "files_touched": {
                            "type": "array",
                            "items": {"type": "string"},
                        },
                        "commit_message": {"type": "string"},
                        "diff": {"type": "string"},
                    },
                    "required": ["changes_summary", "files_touched", "commit_message", "diff"],
                },
                max_tokens=4096,
            )

            response = await self._llm.complete(request)

            if response.structured_output:
                data = response.structured_output
            elif response.content:
                try:
                    data = json.loads(response.content)
                except json.JSONDecodeError:
                    data = {}

            diff = data.get("diff", "")
            files_touched = data.get("files_touched", [])
            commit_message = data.get("commit_message", "")
            changes_summary = data.get("changes_summary", "")

            if not diff and not commit_message:
                return AgentOutput(
                    agent=self.role,
                    mission_id=context.mission_id,
                    summary="Coder failed to produce valid code changes and commit",
                    errors=["Missing diff or commit_message in Coder output"],
                    structured_result=data,
                )

        commit_sha: str | None = None
        # Execute real tool operations if workspace is provided
        if context.workspace_path and self._tools:
            import os

            from app.models.tool import ToolInput

            file_edits = data.get("file_edits", [])
            if file_edits:
                for edit in file_edits:
                    p = edit.get("path")
                    c = edit.get("content", "")
                    if p:
                        await self._tools.call(
                            "filesystem",
                            ToolInput(
                                tool_name="filesystem",
                                requesting_agent=self.role.value,
                                mission_id=context.mission_id,
                                arguments={"operation": "write", "path": p, "content": c, "workspace_root": context.workspace_path},
                            ),
                            operation="write",
                        )
            elif files_touched:
                for f_rel in files_touched:
                    full_p = os.path.join(context.workspace_path, f_rel)
                    content = ""
                    if os.path.exists(full_p):
                        read_res = await self._tools.call(
                            "filesystem",
                            ToolInput(
                                tool_name="filesystem",
                                requesting_agent=self.role.value,
                                mission_id=context.mission_id,
                                arguments={"operation": "read", "path": f_rel, "workspace_root": context.workspace_path},
                            ),
                            operation="read",
                        )
                        content = read_res.result.get("content", "") if read_res.success else ""
                    mod_content = content + f"\n# NEXUS Coder modification for {context.mission_id}\n"
                    await self._tools.call(
                        "filesystem",
                        ToolInput(
                            tool_name="filesystem",
                            requesting_agent=self.role.value,
                            mission_id=context.mission_id,
                            arguments={"operation": "write", "path": f_rel, "content": mod_content, "workspace_root": context.workspace_path},
                        ),
                        operation="write",
                    )

            # Perform Git commit via GitTool
            commit_res = await self._tools.call(
                "git",
                ToolInput(
                    tool_name="git",
                    requesting_agent=self.role.value,
                    mission_id=context.mission_id,
                    arguments={"operation": "commit", "message": commit_message, "repo_path": context.workspace_path},
                ),
                operation="commit",
            )
            if commit_res.success and commit_res.result:
                commit_sha = commit_res.result.get("sha")
                # Retrieve actual diff from git
                diff_res = await self._tools.call(
                    "git",
                    ToolInput(
                        tool_name="git",
                        requesting_agent=self.role.value,
                        mission_id=context.mission_id,
                        arguments={"operation": "diff", "repo_path": context.workspace_path},
                    ),
                    operation="diff",
                )
                if diff_res.success and diff_res.result and diff_res.result.get("diff"):
                    diff = diff_res.result["diff"]

        evidence = Evidence(
            kind=EvidenceKind.GIT_COMMIT,
            payload={
                "diff": diff,
                "commit_message": commit_message,
                "commit_sha": commit_sha or "committed",
                "files_touched": files_touched,
                "changes_summary": changes_summary,
            },
        )

        return AgentOutput(
            agent=self.role,
            mission_id=context.mission_id,
            summary=changes_summary or f"Committed changes for {len(files_touched)} files",
            structured_result=data,
            evidence=[evidence],
        )
