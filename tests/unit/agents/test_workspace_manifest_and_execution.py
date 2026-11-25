"""Regression tests for workspace manifest generation, real tester execution, and verifier guardrails."""

import os
import tempfile
from pathlib import Path
import pytest

from app.agents.tester import TesterAgent
from app.agents.verifier import VerifierAgent
from app.controller.lifecycle import build_workspace_manifest
from app.models.agent import AgentContext, AgentRole
from app.models.llm import LLMResponse, StubLLMProvider
from app.models.tool import Evidence, EvidenceKind
from app.tools.base import ToolRegistry


def test_build_workspace_manifest_categorization():
    with tempfile.TemporaryDirectory() as tmpdir:
        root = Path(tmpdir)
        (root / "src").mkdir()
        (root / "tests").mkdir()
        
        (root / "src" / "models.py").write_text("class Item: pass\n", encoding="utf-8")
        (root / "src" / "service.py").write_text("def run(): pass\n", encoding="utf-8")
        (root / "tests" / "test_models.py").write_text("def test_item(): assert True\n", encoding="utf-8")
        (root / "README.md").write_text("# Project\nDescription\n", encoding="utf-8")
        (root / "Dockerfile").write_text("FROM python:3.11-slim\n", encoding="utf-8")
        (root / "requirements.txt").write_text("fastapi>=0.100.0\npydantic>=2.0.0\n", encoding="utf-8")
        
        manifest = build_workspace_manifest(str(root))
        
        assert "src/models.py" in manifest["source_files"]
        assert "src/service.py" in manifest["source_files"]
        assert "tests/test_models.py" in manifest["test_files"]
        assert "requirements.txt" in manifest["config_files"]
        assert "README.md" in manifest["metadata_files"]
        assert "Dockerfile" in manifest["metadata_files"]
        assert "fastapi>=0.100.0" in manifest["declared_dependencies"]
        assert "pydantic>=2.0.0" in manifest["declared_dependencies"]
        assert manifest["total_files"] == 6


@pytest.mark.asyncio
async def test_tester_agent_discovers_and_executes_real_tests():
    with tempfile.TemporaryDirectory() as tmpdir:
        root = Path(tmpdir)
        (root / "tests").mkdir()
        (root / "tests" / "test_success.py").write_text(
            "def test_passes():\n    assert 1 + 1 == 2\n",
            encoding="utf-8",
        )
        
        tools = ToolRegistry()
        llm = StubLLMProvider(LLMResponse())
        tester = TesterAgent(llm, tools)
        
        ctx = AgentContext(
            mission_id="m-test-real",
            state_name="TEST",
            acceptance_criteria=["Tests must pass"],
            workspace_path=str(root),
        )
        
        out = await tester.run(ctx)
        assert out.succeeded is True
        assert len(out.evidence) == 1
        ev = out.evidence[0]
        assert ev.kind == EvidenceKind.TEST_PASS
        assert ev.payload["passed_count"] == 1
        assert ev.payload["failed_count"] == 0
        assert "tests/test_success.py" in ev.payload["tests_written_or_used"]
        assert ev.payload["exit_code"] == 0


@pytest.mark.asyncio
async def test_tester_agent_rejects_empty_workspace_with_no_tests():
    with tempfile.TemporaryDirectory() as tmpdir:
        tools = ToolRegistry()
        llm = StubLLMProvider(LLMResponse())
        tester = TesterAgent(llm, tools)
        
        ctx = AgentContext(
            mission_id="m-test-empty",
            state_name="TEST",
            acceptance_criteria=["Tests must pass"],
            workspace_path=tmpdir,
        )
        
        out = await tester.run(ctx)
        assert not out.succeeded or out.evidence[0].kind == EvidenceKind.TEST_FAIL
        assert out.evidence[0].kind == EvidenceKind.TEST_FAIL
        assert out.evidence[0].payload["passed_count"] == 0


@pytest.mark.asyncio
async def test_verifier_rejects_zero_passing_tests_deterministically():
    tools = ToolRegistry()
    # LLM claims passed=True, but prior evidence has 0 passed count
    llm = StubLLMProvider(
        LLMResponse(
            structured_output={
                "passed": True,
                "evidence_reviewed": ["claim"],
                "notes": "Looks good",
            }
        )
    )
    verifier = VerifierAgent(llm, tools)
    
    ctx = AgentContext(
        mission_id="m-zero-test",
        state_name="VERIFY",
        acceptance_criteria=["Tests pass"],
        prior_evidence=[
            Evidence(
                kind=EvidenceKind.TEST_PASS,
                payload={"passed_count": 0, "failed_count": 0, "tests_written_or_used": []},
            )
        ],
    )
    
    out = await verifier.run(ctx)
    assert out.succeeded is True
    # Deterministic guardrail must force TEST_FAIL
    assert out.evidence[0].kind == EvidenceKind.TEST_FAIL
    assert out.evidence[0].payload["passed"] is False
    assert "zero passing assertions" in out.evidence[0].payload["notes"]
