"""
Deterministic state-aware LLM stub for V1 engineering-validation campaigns.

Returns structured outputs that satisfy agent schemas so the lifecycle can
progress PLAN→IMPLEMENT→TEST→DEPLOY→OBSERVE→VERIFY→RELEASE without a live
provider. Not a substitute for Groq-backed research runs.

Source: docs/15-benchmark-specification.md (V1 engineering validation)
"""

from __future__ import annotations

import json
from typing import Any

from app.models.llm import LLMRequest, LLMResponse, TokenUsage

_STATE_RESPONSES: dict[str, dict[str, Any]] = {
    "planner": {
        "plan_steps": [
            {
                "id": "step-1",
                "description": "Analyze codebase and understand acceptance criteria",
                "maps_to_criteria": ["criterion A"],
            },
            {
                "id": "step-2",
                "description": "Implement required changes",
                "maps_to_criteria": ["criterion A", "criterion B"],
            },
            {
                "id": "step-3",
                "description": "Validate implementation against all criteria",
                "maps_to_criteria": ["criterion B"],
            },
        ],
        "risk_notes": ["Check for edge cases in implementation"],
    },
    "coder": {
        "changes_summary": "Implemented required feature per acceptance criteria",
        "files_touched": ["app/main.py", "tests/test_main.py"],
        "commit_message": "feat: implement required changes for benchmark mission",
        "diff": "+++ b/app/main.py\n@@ -0,0 +1,10 @@\n+def new_feature():\n+    return True",
    },
    "tester": {
        "passed_count": 5,
        "failed_count": 0,
        "tests_written_or_used": ["tests/test_main.py"],
        "test_output": "5 passed in 0.42s",
        "test_command": "pytest tests/ -v",
    },
    "verifier": {
        "passed": True,
        "evidence_reviewed": [
            "Git commit evidence",
            "Test pass evidence",
            "Acceptance criteria review",
        ],
        "notes": "All acceptance criteria satisfied; implementation verified",
    },
    "debugger_diagnose": {
        "root_cause_hypothesis": "Implementation missing edge case handler",
        "confidence": "high",
        "diagnosis_notes": "Traced failure to missing null check",
    },
    "debugger_repair": {
        "originating_test_passed": True,
        "changes_applied": "Added null check to edge case handler",
        "diff": "+++ b/app/main.py\n@@ -5,0 +5,2 @@\n+    if x is None:\n+        return default",
    },
}


class StateAwareStubLLM:
    """Deterministic LLM stub keyed off agent schema / system prompt."""

    def __init__(self) -> None:
        self.call_count = 0

    async def complete(self, request: LLMRequest) -> LLMResponse:
        self.call_count += 1
        system_content = request.messages[0].content if request.messages else ""
        schema = str(request.response_schema)

        if "Generalist" in system_content or "completed" in schema:
            data = {
                "completed": True,
                "passed": True,
                "summary": "Generalist agent completed changes and verified criteria",
                "commit_message": "feat: generalist baseline modification",
                "file_edits": [],
            }
        elif "Planner" in system_content or "plan_steps" in schema:
            data = _STATE_RESPONSES["planner"]
        elif "Coder" in system_content or "commit_message" in schema:
            data = dict(_STATE_RESPONSES["coder"])
            try:
                user_msg = request.messages[1].content if len(request.messages) > 1 else ""
                parsed = json.loads(user_msg) if user_msg else {}
                m_id = parsed.get("mission_id", "")
                criteria_str = " ".join(parsed.get("acceptance_criteria", []))
                from app.demo.task_manifest import (
                    DEMO_TASK_IMPLEMENTATIONS,
                    get_task_implementation,
                )
                for task_id in DEMO_TASK_IMPLEMENTATIONS:
                    if task_id in m_id or task_id in criteria_str:
                        impl = get_task_implementation(task_id)
                        data["file_edits"] = impl.get("file_edits", [])
                        data["commit_message"] = impl.get("commit_message", data["commit_message"])
                        data["changes_summary"] = impl.get("changes_summary", data["changes_summary"])
                        data["files_touched"] = impl.get("files_touched", data["files_touched"])
                        break
            except Exception:
                pass
        elif "Tester" in system_content or "passed_count" in schema:
            data = _STATE_RESPONSES["tester"]
        elif "Verifier" in system_content or (
            "passed" in schema and "evidence_reviewed" in schema
        ):
            data = _STATE_RESPONSES["verifier"]
        elif "originating_test_passed" in schema:
            data = _STATE_RESPONSES["debugger_repair"]
        elif "Debugger" in system_content or "root_cause" in schema:
            data = _STATE_RESPONSES["debugger_diagnose"]
        else:
            data = _STATE_RESPONSES["planner"]

        return LLMResponse(
            content=json.dumps(data),
            structured_output=data,
            usage=TokenUsage(prompt_tokens=50, completion_tokens=100, total_tokens=150),
            raw_provider_response={"model": "stub-v1"},
        )
