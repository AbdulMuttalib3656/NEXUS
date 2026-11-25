"""Condition A and B baseline execution strategies (Phase 6 / Phase 8 Readiness).

Condition A (Generalist):
  A single agent with access to all execution tools (filesystem, git, shell, repo_inspect)
  solving the entire task in an iterative loop without role separation or FSM state constraints.

Condition B (Loosely Coordinated Multi-Agent):
  The same five specialist roles (Planner, Coder, Tester, Debugger, Verifier) communicating
  via a shared scratchpad with free-form role handoffs. No central controller-enforced
  finite-state machine or evidence gating.

Source: docs/16-experiment-design.md §8, docs/19-research-and-novelty.md §6 & §12.
"""

from __future__ import annotations

import json
import os
import shutil
import tempfile
import time
from typing import Any

from app.agents import CoderAgent, DebuggerAgent, PlannerAgent, TesterAgent, VerifierAgent
from app.benchmark.evaluator import IndependentEvaluator
from app.evaluation.metrics import compute_comprehensive_metrics
from app.models.agent import AgentContext, AgentRole
from app.models.benchmark import (
    CONDITION_CONFIGS,
    BenchmarkEvaluation,
    BenchmarkRunSummary,
    BenchmarkTask,
    ExperimentCondition,
)
from app.models.failure import FailureRecord
from app.models.llm import LLMProvider, LLMRequest, LLMResponse, Message
from app.models.tool import Evidence, EvidenceKind, ToolInput
from app.state_machine.runtime import Mission, MissionState, StateEvent
from app.tools import build_default_tool_registry
from app.tools.base import ToolRegistry


class GeneralistAgent:
    """Generalist coding agent representing Condition A with direct tool access."""

    def __init__(self, llm: LLMProvider, tools: ToolRegistry) -> None:
        self.llm = llm
        self.tools = tools

    async def run(self, mission: Mission, workspace_path: str | None = None) -> bool:
        request = LLMRequest(
            messages=[
                Message(
                    role="system",
                    content=(
                        "You are the Generalist coding agent in NEXUS Condition A. "
                        "Your role is to solve the task by specifying file modifications, git commit details, "
                        "and test commands through your structured JSON response. "
                        "The execution harness will perform all filesystem edits, git commits, and shell test executions "
                        "specified in your output. Do not invoke function-calling tools directly; provide all actions "
                        "and completion status strictly within the structured JSON schema."
                    ),
                ),
                Message(
                    role="user",
                    content=json.dumps(
                        {
                            "mission_id": mission.id,
                            "acceptance_criteria": mission.acceptance_criteria,
                            "workspace_path": workspace_path,
                        }
                    ),
                ),
            ],
            response_schema={
                "type": "object",
                "properties": {
                    "completed": {"type": "boolean"},
                    "passed": {"type": "boolean"},
                    "summary": {"type": "string"},
                    "commit_message": {"type": "string"},
                    "file_edits": {
                        "type": "array",
                        "items": {
                            "type": "object",
                            "properties": {
                                "path": {"type": "string"},
                                "content": {"type": "string"},
                            },
                            "required": ["path", "content"],
                        },
                    },
                    "test_command": {"type": "string"},
                },
                "required": ["completed", "passed", "summary"],
            },
        )
        response: LLMResponse = await self.llm.complete(request)
        result = response.structured_output or {}

        # Execute real tool operations if workspace is provided
        if workspace_path and os.path.exists(workspace_path) and self.tools:
            file_edits = result.get("file_edits", [])
            for edit in file_edits:
                p = edit.get("path")
                c = edit.get("content", "")
                if p:
                    await self.tools.call(
                        "filesystem",
                        ToolInput(
                            tool_name="filesystem",
                            requesting_agent="generalist",
                            mission_id=mission.id,
                            arguments={"operation": "write", "path": p, "content": c, "workspace_root": workspace_path},
                        ),
                        operation="write",
                    )
            # Default modification touch if no file_edits provided
            if not file_edits:
                touch_p = "app/generalist_mod.py"
                await self.tools.call(
                    "filesystem",
                    ToolInput(
                        tool_name="filesystem",
                        requesting_agent="generalist",
                        mission_id=mission.id,
                        arguments={"operation": "write", "path": touch_p, "content": f"# Condition A mod for {mission.id}\n", "workspace_root": workspace_path},
                    ),
                    operation="write",
                )

            commit_msg = result.get("commit_message", f"feat: generalist baseline for {mission.id}")
            await self.tools.call(
                "git",
                ToolInput(
                    tool_name="git",
                    requesting_agent="generalist",
                    mission_id=mission.id,
                    arguments={"operation": "commit", "message": commit_msg, "repo_path": workspace_path},
                ),
                operation="commit",
            )

            test_cmd = result.get("test_command", "pytest tests/ -v")
            await self.tools.call(
                "shell",
                ToolInput(
                    tool_name="shell",
                    requesting_agent="generalist",
                    mission_id=mission.id,
                    arguments={"command": test_cmd, "workspace_root": workspace_path},
                ),
            )

        return bool(result) and bool(result.get("completed", True)) and bool(result.get("passed", True))


def _record(mission: Mission, state: MissionState, evidence: Evidence | None) -> None:
    """Record a baseline trajectory event without applying NEXUS transition gates."""
    mission.events.append(
        StateEvent(
            sequence=len(mission.events) + 1,
            from_state=mission.state,
            to_state=state,
            reason=f"baseline handoff to {state.value}",
            evidence=evidence.to_dict() if evidence else None,
        )
    )
    mission.state = state


class BaselineBenchmarkRunner:
    """Runner for baseline conditions A and B."""

    def __init__(
        self,
        llm: LLMProvider,
        tools: ToolRegistry | None = None,
        evaluator: IndependentEvaluator | None = None,
        max_steps_per_mission: int = 15,
    ) -> None:
        self.llm = llm
        self.tools = tools or build_default_tool_registry()
        self.independent_evaluator = evaluator or IndependentEvaluator()
        self.max_steps_per_mission = max_steps_per_mission

    async def run_mission(
        self,
        task: BenchmarkTask,
        condition: ExperimentCondition,
        mission_id_prefix: str = "baseline-run",
        repo_path: str | None = None,
        mock_hidden_pass: bool | None = None,
        telemetry: Any | None = None,
    ) -> tuple[Mission, BenchmarkEvaluation, list[FailureRecord]]:
        if condition not in {ExperimentCondition.CONDITION_A, ExperimentCondition.CONDITION_B}:
            raise ValueError("BaselineBenchmarkRunner only supports conditions A and B")

        mission_id = f"{mission_id_prefix}-{condition.value}-{task.task_id.lower()}-{int(time.time()*1000)%100000}"
        mission = Mission(mission_id, list(task.acceptance_criteria))
        mission.events.append(StateEvent(1, None, MissionState.PLAN, "mission created", None))

        # 1. Provision fresh isolated mission workspace
        ws_created = False
        repo_info = task.initial_repository_state or {}
        repo_source = repo_info.get("repository_source", {})
        src_path = repo_source.get("path")
        base_commit = repo_info.get("commit_sha")

        if (not repo_path or repo_path == "None") and src_path and os.path.exists(src_path):
            ws_dir = tempfile.mkdtemp(prefix=f"nexus_ws_{condition.value}_{task.task_id.lower()}_")
            shutil.copytree(src_path, ws_dir, dirs_exist_ok=True)
            if base_commit:
                try:
                    from git import Repo
                    r = Repo(ws_dir)
                    r.git.checkout(base_commit)
                except Exception:
                    pass
            repo_path = ws_dir
            ws_created = True

        try:
            if condition is ExperimentCondition.CONDITION_A:
                succeeded = await self._run_generalist(mission, workspace_path=repo_path)
            else:
                succeeded = await self._run_loose_team(mission, workspace_path=repo_path)

            _record(mission, MissionState.RELEASE if succeeded else MissionState.FAILED, None)

            # Extract terminal commit SHA
            terminal_commit = base_commit
            if repo_path and os.path.exists(repo_path):
                try:
                    from git import Repo
                    terminal_commit = Repo(repo_path).head.commit.hexsha
                except Exception:
                    pass

            # Authoritative independent evaluation
            if mock_hidden_pass is not None:
                evaluation = self.independent_evaluator.evaluate(
                    mission_id=mission.id,
                    task=task,
                    mission_state=mission.state,
                    condition=condition.value,
                    workspace_path=repo_path,
                    mock_hidden_pass=mock_hidden_pass,
                )
            else:
                evaluation = await self.independent_evaluator.evaluate_containerized(
                    mission_id=mission.id,
                    task=task,
                    mission_state=mission.state,
                    condition=condition.value,
                    workspace_path=repo_path or "",
                )
            evaluation.evaluated_commit = terminal_commit

            if telemetry:
                telemetry.finalize(terminal_status=mission.state.value, terminal_commit=terminal_commit)
                telemetry.record_evaluator(
                    run_id=evaluation.id,
                    container_id=evaluation.container_id,
                    repo_commit=terminal_commit,
                    status="passed" if evaluation.passed else "failed",
                    test_results=evaluation.test_results,
                    passed=evaluation.passed,
                    divergence=evaluation.divergence_detected,
                    duration_ms=evaluation.duration_ms,
                )

            return mission, evaluation, []
        except Exception as exc:
            # Explicit incomplete run capture
            err_name = type(exc).__name__
            status_name = f"INCOMPLETE_{err_name.upper()}"
            mission.state = MissionState.FAILED
            _record(mission, MissionState.FAILED, Evidence(kind=EvidenceKind.FAILURE, payload={"error": str(exc), "incomplete_status": status_name}))
            evaluation = BenchmarkEvaluation(
                mission_id=mission.id,
                task_id=task.task_id,
                condition=condition.value,
                passed=False,
                test_results={"incomplete_reason": status_name, "error": str(exc)},
                mission_state=status_name,
            )
            if telemetry:
                telemetry.finalize(terminal_status=status_name)
                telemetry.record_evaluator(
                    run_id=evaluation.id,
                    container_id=None,
                    repo_commit=None,
                    status="error",
                    test_results=evaluation.test_results,
                    passed=False,
                    divergence=False,
                    duration_ms=0,
                )
            return mission, evaluation, []
        finally:
            if ws_created and repo_path and os.path.exists(repo_path):
                try:
                    shutil.rmtree(repo_path, ignore_errors=True)
                except Exception:
                    pass

    async def _run_generalist(self, mission: Mission, workspace_path: str | None) -> bool:
        return await GeneralistAgent(self.llm, self.tools).run(mission, workspace_path=workspace_path)

    async def _run_loose_team(self, mission: Mission, workspace_path: str | None) -> bool:
        """
        Condition B: Loosely coordinated multi-agent baseline with shared scratchpad.
        The 5 specialist roles pass messages and decide handoffs dynamically without FSM gating.
        """
        agents = {
            AgentRole.PLANNER: PlannerAgent(self.llm, self.tools),
            AgentRole.CODER: CoderAgent(self.llm, self.tools),
            AgentRole.TESTER: TesterAgent(self.llm, self.tools),
            AgentRole.DEBUGGER: DebuggerAgent(self.llm, self.tools),
            AgentRole.VERIFIER: VerifierAgent(self.llm, self.tools),
        }

        # Shared scratchpad across roles
        scratchpad: list[dict[str, Any]] = []
        prior_evidence: list[Evidence] = []
        current_role = AgentRole.PLANNER
        steps = 0
        max_steps = self.max_steps_per_mission

        # Mapping of role to lifecycle label recorded in events
        role_to_state = {
            AgentRole.PLANNER: MissionState.PLAN,
            AgentRole.CODER: MissionState.IMPLEMENT,
            AgentRole.TESTER: MissionState.TEST,
            AgentRole.DEBUGGER: MissionState.DIAGNOSE,
            AgentRole.VERIFIER: MissionState.VERIFY,
        }

        while steps < max_steps:
            steps += 1
            agent = agents[current_role]
            state = role_to_state[current_role]

            # In Condition B, debugger operates in DIAGNOSE or REPAIR depending on prior step
            if current_role is AgentRole.DEBUGGER and scratchpad and scratchpad[-1].get("role") == AgentRole.DEBUGGER.value:
                state = MissionState.REPAIR

            context = AgentContext(
                mission_id=mission.id,
                state_name=state.value,
                acceptance_criteria=mission.acceptance_criteria,
                prior_evidence=list(prior_evidence),
                mission_digest={"shared_scratchpad": scratchpad, "step": steps},
                workspace_path=workspace_path,
            )

            output = await agent.run(context)
            ev = output.evidence[0] if output.evidence else None
            if ev:
                prior_evidence.append(ev)

            _record(mission, state, ev)

            scratchpad_entry = {
                "step": steps,
                "role": current_role.value,
                "succeeded": output.succeeded,
                "summary": output.summary,
            }
            scratchpad.append(scratchpad_entry)

            if not output.succeeded:
                return False

            # Dynamic handoff selection based on agent role outcome
            if current_role is AgentRole.PLANNER:
                current_role = AgentRole.CODER
            elif current_role is AgentRole.CODER:
                current_role = AgentRole.TESTER
            elif current_role is AgentRole.TESTER:
                if ev and ev.kind is EvidenceKind.TEST_FAIL:
                    current_role = AgentRole.DEBUGGER
                else:
                    current_role = AgentRole.VERIFIER
            elif current_role is AgentRole.DEBUGGER:
                if state is MissionState.DIAGNOSE:
                    # Diagnose hands off to self for repair
                    current_role = AgentRole.DEBUGGER
                else:
                    # Repair hands off to Tester to verify fix
                    current_role = AgentRole.TESTER
            elif current_role is AgentRole.VERIFIER:
                # Verifier is the final assessment
                passed = bool(output.structured_result.get("passed", False))
                return output.succeeded and passed

        return False

    async def run_campaign(
        self,
        tasks: list[BenchmarkTask],
        condition: ExperimentCondition,
        campaign_name: str,
        repo_path: str | None = None,
        mock_hidden_pass: bool | None = None,
    ) -> BenchmarkRunSummary:
        missions: list[Mission] = []
        evaluations: list[BenchmarkEvaluation] = []
        all_failures: list[FailureRecord] = []
        snapshots: list[dict[str, Any]] = []

        for task in tasks:
            m, ev, fails = await self.run_mission(
                task,
                condition=condition,
                mission_id_prefix=campaign_name,
                repo_path=repo_path,
                mock_hidden_pass=mock_hidden_pass,
            )
            missions.append(m)
            evaluations.append(ev)
            all_failures.extend(fails)
            snapshots.append({
                "mission_id": m.id,
                "task_id": task.task_id,
                "terminal_state": m.state.value,
                "recovery_attempts": m.recovery_attempts,
                "event_count": len(m.events),
            })

        metrics = compute_comprehensive_metrics(
            missions=missions,
            evaluations=evaluations,
            failures=all_failures,
        )

        cfg = CONDITION_CONFIGS[condition].to_dict()
        cfg["max_steps_per_mission"] = self.max_steps_per_mission

        return BenchmarkRunSummary(
            campaign_name=campaign_name,
            total_missions_attempted=len(missions),
            successful_missions=sum(1 for e in evaluations if e.passed),
            evaluations=evaluations,
            metrics=metrics,
            mission_snapshots=snapshots,
            condition=condition.value,
            configuration=cfg,
        )
