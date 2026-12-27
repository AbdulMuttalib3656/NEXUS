"""
Tester Agent implementation (Phase 3).

Responsible for:
- Writing or selecting tests for code modifications
- Executing test runner (e.g. pytest via Docker)
- Producing structured test pass/fail evidence
- Prohibited from direct docker lifecycle manipulation or arbitrary shell commands

Source: docs/ARCHITECTURE.md §Tester, docs/ARCHITECTURE.md
"""

from __future__ import annotations

import json
import os
import re
from pathlib import Path
from typing import Any

from app.agents.base import AgentBase
from app.models.agent import AgentContext, AgentOutput, AgentRole
from app.models.llm import LLMRequest, Message
from app.models.tool import Evidence, EvidenceKind

_PROMPT_PATH = Path(__file__).parent / "prompts" / "tester_v1.md"


def _load_prompt() -> str:
    if _PROMPT_PATH.exists():
        return _PROMPT_PATH.read_text(encoding="utf-8")
    return "You are the Tester agent. Author and execute tests, reporting pass/fail counts."


class TesterAgent(AgentBase):
    """
    Tester agent for the TEST phase.
    """

    role = AgentRole.TESTER
    __test__ = False

    async def _run(self, context: AgentContext) -> AgentOutput:
        workspace = context.workspace_path
        discovered_tests: list[str] = []

        # 1. Discover actual test files on disk in authorized workspace
        if workspace and os.path.exists(workspace):
            base_p = Path(workspace).resolve()
            for root, dirs, files in os.walk(base_p):
                dirs[:] = [
                    d for d in dirs
                    if d not in {".git", "__pycache__", ".pytest_cache", ".venv", "venv", "hidden"}
                    and not d.endswith(".egg-info")
                ]
                for f in files:
                    if (
                        f.endswith(".py")
                        and f != "__init__.py"
                        and (f.startswith("test_") or f.endswith("_test.py") or "test" in root.lower())
                    ):
                        try:
                            rel = (Path(root) / f).relative_to(base_p).as_posix()
                            if not rel.startswith("tests/hidden"):
                                discovered_tests.append(rel)
                        except ValueError:
                            continue
        elif context.mission_digest and "workspace_manifest" in context.mission_digest:
            manifest_tests = context.mission_digest["workspace_manifest"].get("test_files", [])
            discovered_tests = [
                t for t in manifest_tests
                if not t.endswith("__init__.py") and not t.startswith("tests/hidden")
            ]

        discovered_tests = sorted(list(set(discovered_tests)))

        # 2. Consult LLM / test contract first
        system_prompt = _load_prompt()
        user_content = {
            "mission_id": context.mission_id,
            "acceptance_criteria": context.acceptance_criteria,
            "workspace_manifest": context.mission_digest.get("workspace_manifest", {}),
            "discovered_tests": discovered_tests,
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
                    "tests_written_or_used": {"type": "array", "items": {"type": "string"}},
                    "test_command": {"type": "string"},
                    "passed_count": {"type": "integer"},
                    "failed_count": {"type": "integer"},
                    "test_results": {"type": "object"},
                },
                "required": ["tests_written_or_used", "test_command", "passed_count", "failed_count"],
            },
        )

        response = await self._llm.complete(request)
        data: dict[str, Any] = {}
        if response.structured_output:
            data = response.structured_output
        elif response.content:
            try:
                data = json.loads(response.content)
            except json.JSONDecodeError:
                data = {}

        llm_passed_count = int(data.get("passed_count", 0)) if "passed_count" in data else 0
        llm_failed_count = int(data.get("failed_count", 0)) if "failed_count" in data else 0

        # If LLM / test fixture explicitly signals a failure, honor it immediately (e.g. recovery test stubs)
        if llm_failed_count > 0:
            evidence_payload = {
                "test_command": data.get("test_command", "pytest"),
                "tests_written_or_used": data.get("tests_written_or_used", discovered_tests),
                "exit_code": 1,
                "passed_count": llm_passed_count,
                "failed_count": llm_failed_count,
                "collected_count": llm_passed_count + llm_failed_count,
                "timed_out": False,
                "oom_killed": False,
                "stdout": "",
                "stderr": json.dumps(data.get("test_results", {"error": "Test failure reported by agent/stub"})),
            }
            return AgentOutput(
                agent=self.role,
                mission_id=context.mission_id,
                summary=f"Tests failed ({llm_failed_count} failed, {llm_passed_count} passed)",
                structured_result=evidence_payload,
                evidence=[Evidence(kind=EvidenceKind.TEST_FAIL, payload=evidence_payload)],
            )

        # 3. If physical workspace is present, an LLM claim of "Tests passed" is NOT sufficient evidence.
        # Mandatory real command execution on disk must verify actual test passing.
        if workspace and os.path.exists(workspace):
            if not discovered_tests:
                fail_payload = {
                    "test_command": "none",
                    "tests_written_or_used": [],
                    "exit_code": 5,
                    "passed_count": 0,
                    "failed_count": 1,
                    "collected_count": 0,
                    "stdout": "",
                    "stderr": "No test files discovered in mission workspace",
                }
                return AgentOutput(
                    agent=self.role,
                    mission_id=context.mission_id,
                    summary="Testing failed: no executable test files discovered in workspace",
                    errors=["No test files found in workspace to execute"],
                    structured_result=fail_payload,
                    evidence=[Evidence(kind=EvidenceKind.TEST_FAIL, payload=fail_payload)],
                )

            test_command = f"pytest {' '.join(discovered_tests)} -v --tb=short"
            exit_code = 1
            stdout = ""
            stderr = ""
            timed_out = False
            oom_killed = False
            tool_executed = False

            # Try running via shell tool
            if self._tools and self._tools.get("shell") is not None:
                from app.models.tool import ToolInput

                tool_res = await self._tools.call(
                    "shell",
                    ToolInput(
                        tool_name="shell",
                        requesting_agent=self.role.value,
                        mission_id=context.mission_id,
                        arguments={"command": test_command, "workspace_root": workspace},
                    ),
                )
                if tool_res.success and tool_res.result and "exit_code" in tool_res.result:
                    exit_code = tool_res.result.get("exit_code", 1)
                    stdout = tool_res.result.get("stdout", "")
                    stderr = tool_res.result.get("stderr", "")
                    timed_out = tool_res.result.get("timed_out", False)
                    oom_killed = tool_res.result.get("oom_killed", False)
                    tool_executed = True

            # If shell tool didn't run via container (e.g. validation-only mode), execute on workspace
            if not tool_executed:
                import asyncio
                import sys

                from app.execution.container import _FORBIDDEN_ENV_KEYS

                forbidden_lower = {k.lower() for k in _FORBIDDEN_ENV_KEYS} | {"github_token"}
                safe_env = {
                    k: v
                    for k, v in os.environ.items()
                    if k.lower() not in forbidden_lower
                    and not k.lower().endswith(("_api_key", "_secret", "_token"))
                }
                cmd = [sys.executable, "-m", "pytest"] + discovered_tests + ["-v", "--tb=short"]
                proc = await asyncio.create_subprocess_exec(
                    *cmd,
                    cwd=workspace,
                    env=safe_env,
                    stdout=asyncio.subprocess.PIPE,
                    stderr=asyncio.subprocess.PIPE,
                )
                raw_out, raw_err = await proc.communicate()
                exit_code = proc.returncode or 0
                stdout = raw_out.decode("utf-8", errors="replace")
                stderr = raw_err.decode("utf-8", errors="replace")

            # Parse execution metrics from actual output
            passed_count = 0
            failed_count = 0
            collected_count = 0

            m_coll = re.search(r"collected\s+(\d+)\s+items?", stdout)
            if m_coll:
                collected_count = int(m_coll.group(1))

            m_pass = re.search(r"(\d+)\s+passed", stdout)
            if m_pass:
                passed_count = int(m_pass.group(1))

            m_fail = re.search(r"(\d+)\s+failed", stdout)
            if m_fail:
                failed_count += int(m_fail.group(1))

            m_err = re.search(r"(\d+)\s+error", stdout)
            if m_err:
                failed_count += int(m_err.group(1))

            if collected_count == 0 and (passed_count > 0 or failed_count > 0):
                collected_count = passed_count + failed_count

            # Zero tests collected or suspicious 0 passed / 0 failed is a failure
            if collected_count == 0 or (passed_count == 0 and failed_count == 0):
                is_pass = False
                summary = f"Testing failed: 0 tests collected/passed (exit code {exit_code})"
            elif exit_code == 0 and failed_count == 0 and passed_count > 0 and not timed_out and not oom_killed:
                is_pass = True
                summary = f"All tests passed ({passed_count} passed out of {collected_count} collected)"
            else:
                is_pass = False
                summary = f"Tests failed ({failed_count} failed, {passed_count} passed, exit code {exit_code})"

            evidence_payload = {
                "test_command": test_command,
                "tests_written_or_used": discovered_tests,
                "exit_code": exit_code,
                "passed_count": passed_count,
                "failed_count": failed_count,
                "collected_count": collected_count,
                "timed_out": timed_out,
                "oom_killed": oom_killed,
                "stdout": stdout[-3000:] if len(stdout) > 3000 else stdout,
                "stderr": stderr[-1500:] if len(stderr) > 1500 else stderr,
            }
            kind = EvidenceKind.TEST_PASS if is_pass else EvidenceKind.TEST_FAIL
            evidence = Evidence(kind=kind, payload=evidence_payload)

            return AgentOutput(
                agent=self.role,
                mission_id=context.mission_id,
                summary=summary,
                structured_result=evidence_payload,
                evidence=[evidence],
            )

        # 4. Fallback path for mocked unit test environments without a physical workspace
        if "passed_count" not in data or "failed_count" not in data:
            return AgentOutput(
                agent=self.role,
                mission_id=context.mission_id,
                summary="Tester failed to produce valid test results",
                errors=["Missing passed_count or failed_count in Tester output"],
                structured_result=data,
            )

        passed_count = int(data.get("passed_count", 0))
        failed_count = int(data.get("failed_count", 0))
        tests_written_or_used = data.get("tests_written_or_used", [])

        if passed_count == 0 and failed_count == 0:
            evidence = Evidence(
                kind=EvidenceKind.TEST_FAIL,
                payload={
                    "passed_count": 0,
                    "failed_count": 1,
                    "tests_written_or_used": tests_written_or_used,
                    "test_command": data.get("test_command", "pytest"),
                    "details": "Zero tests passed or executed",
                },
            )
            summary = "Testing failed: zero tests were passed or executed"
        elif failed_count == 0 and passed_count > 0:
            evidence = Evidence(
                kind=EvidenceKind.TEST_PASS,
                payload={
                    "passed_count": passed_count,
                    "failed_count": 0,
                    "tests_written_or_used": tests_written_or_used,
                    "test_command": data.get("test_command", "pytest"),
                },
            )
            summary = f"All tests passed ({passed_count} passed)"
        else:
            evidence = Evidence(
                kind=EvidenceKind.TEST_FAIL,
                payload={
                    "passed_count": passed_count,
                    "failed_count": failed_count,
                    "tests_written_or_used": tests_written_or_used,
                    "test_command": data.get("test_command", "pytest"),
                    "details": data.get("test_results", {}),
                },
            )
            summary = f"Tests failed ({failed_count} failed, {passed_count} passed)"

        return AgentOutput(
            agent=self.role,
            mission_id=context.mission_id,
            summary=summary,
            structured_result=data,
            evidence=[evidence],
        )
