"""
Focused regression test for Condition A Generalist prompt/request contract.

Verifies that the Generalist prompt and request contract do NOT request or encourage
unsupported API tool calls when the request has no tool schemas, and confirms that
actions are specified via structured JSON executed by the harness.
"""

from __future__ import annotations

import os

import git
import pytest

from app.benchmark.baselines import GeneralistAgent
from app.models.llm import LLMRequest, LLMResponse
from app.state_machine.runtime import Mission
from app.tools.base import ToolRegistry
from app.tools.filesystem import FilesystemTool
from app.tools.git import GitTool
from app.tools.shell import ShellTool


def _create_dummy_repo(path: str) -> str:
    repo = git.Repo.init(path)
    readme = os.path.join(path, "README.md")
    with open(readme, "w", encoding="utf-8") as f:
        f.write("# Dummy Repo\n")
    repo.index.add(["README.md"])
    commit = repo.index.commit("Initial commit")
    return commit.hexsha


@pytest.mark.asyncio
async def test_condition_a_generalist_contract_no_unsupported_api_tools(tmp_path):
    """
    Focused regression test: Generalist prompt/request contract must NOT request
    or encourage unsupported API tool calls when the request has no tool schemas.
    """
    captured_requests: list[LLMRequest] = []

    class CapturingLLM:
        async def complete(self, request: LLMRequest) -> LLMResponse:
            captured_requests.append(request)
            return LLMResponse(
                structured_output={
                    "completed": True,
                    "passed": True,
                    "summary": "Completed via structured schema",
                    "commit_message": "feat: test change",
                    "file_edits": [{"path": "sample.py", "content": "# test\n"}],
                    "test_command": "pytest",
                }
            )

    repo_path = str(tmp_path / "contract_repo")
    os.makedirs(repo_path, exist_ok=True)
    _create_dummy_repo(repo_path)

    registry = ToolRegistry()
    registry.register(FilesystemTool())
    registry.register(GitTool())
    registry.register(ShellTool())

    agent = GeneralistAgent(llm=CapturingLLM(), tools=registry)
    mission = Mission("m-contract-01", ["Acceptance criterion"])

    success = await agent.run(mission, workspace_path=repo_path)
    assert success is True

    assert len(captured_requests) == 1
    req = captured_requests[0]

    # 1. No API tool schemas are provided in the request
    assert req.tools is None, "Condition A request must not supply API tool schemas"

    # 2. Response schema is structured output
    assert req.response_schema is not None
    assert "file_edits" in req.response_schema["properties"]
    assert "commit_message" in req.response_schema["properties"]
    assert "test_command" in req.response_schema["properties"]

    # 3. System prompt does not claim direct tool execution privilege
    system_prompt = req.messages[0].content
    assert "You have full access to filesystem, git, and shell tools" not in system_prompt
    assert "Do not invoke function-calling tools directly" in system_prompt
    assert "structured JSON" in system_prompt

    # 4. Verify harness executed the actions on behalf of the agent
    assert os.path.exists(os.path.join(repo_path, "sample.py"))
