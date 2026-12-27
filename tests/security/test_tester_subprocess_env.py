"""Security test: TesterAgent non-Docker subprocess fallback must scrub secret env vars."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from app.agents.tester import TesterAgent
from app.models.agent import AgentContext
from app.models.llm import LLMResponse, StubLLMProvider
from app.tools.base import ToolRegistry


@pytest.mark.asyncio
async def test_tester_subprocess_fallback_scrubs_secrets(tmp_path: Path, monkeypatch) -> None:
    """When TesterAgent falls back to local subprocess pytest, secrets are never inherited."""
    monkeypatch.setenv("GROQ_API_KEY", "gsk_secret_do_not_leak")
    monkeypatch.setenv("NEXUS_API_KEY", "nexus_secret_do_not_leak")
    monkeypatch.setenv("DATABASE_URL", "postgres://user:pass@localhost/db")
    monkeypatch.setenv("GITHUB_TOKEN", "ghp_secret_do_not_leak")

    tests_dir = tmp_path / "tests"
    tests_dir.mkdir()
    (tests_dir / "test_env_clean.py").write_text(
        "import os\n"
        "def test_no_secrets_in_env():\n"
        "    for k in ('GROQ_API_KEY', 'NEXUS_API_KEY', 'DATABASE_URL', 'GITHUB_TOKEN'):\n"
        "        assert k not in os.environ\n",
        encoding="utf-8",
    )

    provider = StubLLMProvider(
        LLMResponse(
            content=json.dumps(
                {
                    "tests_written_or_used": ["tests/test_env_clean.py"],
                    "test_command": "pytest tests/test_env_clean.py",
                    "passed_count": 1,
                    "failed_count": 0,
                }
            )
        )
    )
    tester = TesterAgent(provider, ToolRegistry())
    ctx = AgentContext(
        mission_id="m-env-scrub",
        state_name="TEST",
        acceptance_criteria=["No secrets in test env"],
        prior_evidence=[],
        mission_digest={},
        workspace_path=str(tmp_path),
    )

    out = await tester.run(ctx)
    assert out.succeeded is True
    assert out.structured_result["passed_count"] == 1
    assert out.structured_result["failed_count"] == 0
