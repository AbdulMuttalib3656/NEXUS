"""
Deterministic Lifecycle Runner (Phase 3 + Phase 4).

Coordinates agent execution, failure recovery, anti-loop protection, and lifecycle state progression:
1. Assembles per-invocation AgentContext from persisted mission state
2. Invokes the specialized agent bound to the current lifecycle state
3. Validates and extracts structured Evidence from AgentOutput
4. Sole authority driving state transitions via TransitionEvaluator(actor="controller")
5. Bounded recovery cycle: DIAGNOSE -> REPAIR -> VERIFY with retry budget enforcement
6. Anti-loop protection: consecutive identical hypothesis escalates immediately to ROLLBACK
7. Git checkpoint rollback restoration; escalation to FAILED if rollback fails
8. Safe mission cancellation and explainable terminal states
9. Provider failure classification: LLM/API infrastructure errors (rate-limits, network, 4xx/5xx)
   are recorded as FailureCategory.PROVIDER and do NOT produce engineering recovery events.

Crucial Architectural Rule:
Agents propose results and produce evidence; AGENTS NEVER CALL transition().
Only the controller transitions the state machine.

Source: docs/ARCHITECTURE.md, docs/ARCHITECTURE.md, docs/ARCHITECTURE.md
"""

from __future__ import annotations

from typing import Any

from app.agents.base import Agent
from app.agents.coder import CoderAgent
from app.agents.debugger import DebuggerAgent
from app.agents.planner import PlannerAgent
from app.agents.tester import TesterAgent
from app.agents.verifier import VerifierAgent
from app.git.rollback import RollbackError, restore_checkpoint
from app.models.agent import AgentContext, AgentOutput, AgentRole
from app.models.failure import FailureCategory, FailureRecord
from app.models.llm import LLMProvider
from app.models.tool import Evidence, EvidenceKind
from app.observability.logger import get_logger
from app.state_machine.runtime import (
    Mission,
    MissionState,
    TransitionError,
    TransitionEvaluator,
)
from app.tools.base import ToolRegistry

_log = get_logger("app.controller.lifecycle")

# Canonical substrings present in provider error messages emitted by GroqProvider
# (and any future LLM provider that follows the same conventions).
_PROVIDER_ERROR_SIGNATURES: tuple[str, ...] = (
    "GroqProvider failed after",
    "GROQ_API_KEY is not configured",
    "No LLM model specified",
    "HTTP 429",
    "HTTP 5",          # 500-599 server errors
    "HTTP 400",
    "failed to generate json",
    "failed to validate json",
    "rate limit",
    "provider infrastructure",
)


def build_workspace_manifest(workspace_path: str | None) -> dict[str, Any]:
    """
    Generate a concise, safe manifest of the mission workspace.
    
    Inspects physical files on disk within workspace boundaries:
    - source_files: non-test executable code files
    - test_files: files matching test patterns
    - config_files: build, package, and environment configurations
    - metadata_files: README, Dockerfile, etc.
    - declared_dependencies: list of dependencies declared in config files
    """
    import os
    from pathlib import Path

    manifest: dict[str, Any] = {
        "source_files": [],
        "test_files": [],
        "config_files": [],
        "metadata_files": [],
        "all_files": [],
        "declared_dependencies": [],
        "total_files": 0,
    }
    if not workspace_path or not os.path.exists(workspace_path):
        return manifest

    base_path = Path(workspace_path).resolve()
    ignored_dirs = {".git", "__pycache__", ".pytest_cache", ".venv", "venv", "node_modules", ".tox", ".mypy_cache"}
    source_exts = {".py", ".js", ".ts", ".go", ".rs", ".java", ".c", ".cpp"}
    config_names = {"pyproject.toml", "requirements.txt", "setup.py", "package.json", "Cargo.toml", "go.mod"}
    metadata_names = {"readme.md", "dockerfile", "docker-compose.yml", "license", ".env.example"}
    
    file_list: list[str] = []
    
    for root, dirs, files in os.walk(base_path):
        dirs[:] = [d for d in dirs if d not in ignored_dirs and not d.endswith(".egg-info")]
        for f in files:
            full_file = Path(root) / f
            try:
                rel_posix = full_file.relative_to(base_path).as_posix()
            except ValueError:
                continue
            
            file_list.append(rel_posix)
            lower_f = f.lower()
            lower_rel = rel_posix.lower()
            
            if lower_f in config_names:
                manifest["config_files"].append(rel_posix)
                if lower_f == "requirements.txt":
                    try:
                        lines = full_file.read_text(encoding="utf-8", errors="ignore").splitlines()
                        for line in lines:
                            line = line.strip()
                            if line and not line.startswith("#"):
                                manifest["declared_dependencies"].append(line)
                    except Exception:
                        pass
                elif lower_f == "pyproject.toml":
                    try:
                        text = full_file.read_text(encoding="utf-8", errors="ignore")
                        in_deps = False
                        for line in text.splitlines():
                            line_s = line.strip()
                            if "dependencies = [" in line_s:
                                in_deps = True
                                continue
                            if in_deps:
                                if "]" in line_s:
                                    in_deps = False
                                    continue
                                dep = line_s.strip('",\' ')
                                if dep and dep not in manifest["declared_dependencies"]:
                                    manifest["declared_dependencies"].append(dep)
                    except Exception:
                        pass
            elif lower_f in metadata_names or lower_f.startswith("dockerfile"):
                manifest["metadata_files"].append(rel_posix)
            elif "test" in lower_rel or lower_f.startswith("test_") or lower_f.endswith("_test.py"):
                manifest["test_files"].append(rel_posix)
            elif full_file.suffix.lower() in source_exts:
                manifest["source_files"].append(rel_posix)

    manifest["source_files"].sort()
    manifest["test_files"].sort()
    manifest["config_files"].sort()
    manifest["metadata_files"].sort()
    manifest["all_files"] = sorted(file_list)[:60]
    manifest["total_files"] = len(file_list)
    return manifest


def _is_provider_error(output: AgentOutput) -> bool:
    """
    Return True when the agent output clearly originates from an LLM/API provider
    infrastructure failure rather than an engineering defect in the code being modified.

    Detection is string-based against the error messages captured by AgentBase when
    GroqProvider raises a RuntimeError.  This is intentionally conservative:
    when uncertain, the error is treated as an engineering failure so that genuine
    code bugs are never silently ignored.
    """
    all_text = " ".join(
        ([output.summary] if output.summary else [])
        + (output.errors or [])
    ).lower()
    return any(sig.lower() in all_text for sig in _PROVIDER_ERROR_SIGNATURES)


class LifecycleRunner:
    """
    Lifecycle runner coordinating agent execution and bounded recovery.
    """

    def __init__(
        self,
        evaluator: TransitionEvaluator,
        tools: ToolRegistry,
        llm: LLMProvider,
        repo_path: str | None = None,
    ) -> None:
        self.evaluator = evaluator
        self.tools = tools
        self.llm = llm
        self.repo_path = repo_path

        # Failure injection simulation flags
        self.simulate_deploy_failure: bool = False
        self.simulate_observe_failure: bool = False
        self.simulate_regression_failure: bool = False

        # Anti-loop tracking: mission_id -> list of normalized root_cause_hypotheses
        self.hypotheses_history: dict[str, list[str]] = {}

        # Persisted failure records
        self.failures: list[FailureRecord] = []

        # Instantiate the 5 specialized agents
        self.agents: dict[AgentRole, Agent] = {
            AgentRole.PLANNER: PlannerAgent(llm, tools),
            AgentRole.CODER: CoderAgent(llm, tools),
            AgentRole.TESTER: TesterAgent(llm, tools),
            AgentRole.DEBUGGER: DebuggerAgent(llm, tools),
            AgentRole.VERIFIER: VerifierAgent(llm, tools),
        }

    def record_failure(
        self,
        mission_id: str,
        state_origin: MissionState,
        category: FailureCategory,
        raw_output: dict[str, Any],
        hypothesis: str | None = None,
        confidence: str | None = None,
    ) -> FailureRecord:
        """Record a structured failure event."""
        rec = FailureRecord(
            mission_id=mission_id,
            state_origin=state_origin.value,
            category=category,
            raw_output=raw_output,
            root_cause_hypothesis=hypothesis,
            confidence=confidence,
        )
        self.failures.append(rec)
        return rec

    def _get_agent_for_state(self, state: MissionState) -> Agent | None:
        """Map lifecycle state to responsible specialist agent."""
        mapping = {
            MissionState.PLAN: AgentRole.PLANNER,
            MissionState.IMPLEMENT: AgentRole.CODER,
            MissionState.TEST: AgentRole.TESTER,
            MissionState.DIAGNOSE: AgentRole.DEBUGGER,
            MissionState.REPAIR: AgentRole.DEBUGGER,
            MissionState.VERIFY: AgentRole.VERIFIER,
        }
        role = mapping.get(state)
        return self.agents.get(role) if role else None

    def _build_context(self, mission: Mission) -> AgentContext:
        """Build stateless AgentContext from persisted mission state and events."""
        prior_evidence: list[Evidence] = []
        for event in mission.events:
            if event.evidence:
                try:
                    kind = EvidenceKind(event.evidence.get("kind", "observation"))
                    prior_evidence.append(
                        Evidence(
                            kind=kind,
                            payload=event.evidence.get("payload", {}),
                            id=event.evidence.get("id", ""),
                        )
                    )
                except ValueError:
                    pass

        workspace_manifest = build_workspace_manifest(self.repo_path)

        digest = {
            "current_state": mission.state.value,
            "recovery_attempts": mission.recovery_attempts,
            "event_count": len(mission.events),
            "last_event_reason": mission.events[-1].reason if mission.events else "",
            "workspace_manifest": workspace_manifest,
        }

        return AgentContext(
            mission_id=mission.id,
            state_name=mission.state.value,
            acceptance_criteria=list(mission.acceptance_criteria),
            prior_evidence=prior_evidence,
            mission_digest=digest,
            workspace_path=self.repo_path,
            config_overrides=getattr(mission, "config_overrides", {}),
        )

    def cancel_mission(self, mission_id: str, reason: str = "user cancellation") -> Mission:
        """Safely cancel an active mission from any non-terminal state."""
        evidence = Evidence(
            kind=EvidenceKind.OBSERVATION,
            payload={"reason": reason},
        )
        return self.evaluator.transition(
            mission_id,
            MissionState.CANCELLED,
            evidence,
            actor="controller",
        )

    async def run_step(self, mission_id: str) -> tuple[Mission, AgentOutput | None]:
        """
        Execute exactly one lifecycle step for the given mission.
        """
        mission = self.evaluator.store.get(mission_id)
        if mission.terminal:
            raise TransitionError(f"Mission {mission_id} is in terminal state {mission.state.value}")

        current_state = mission.state

        # -------------------------------------------------------------
        # 1. Controller-driven states (DEPLOY, OBSERVE)
        # -------------------------------------------------------------
        if current_state is MissionState.DEPLOY:
            if self.simulate_deploy_failure:
                fail_evidence = Evidence(
                    kind=EvidenceKind.FAILURE,
                    payload={"status": "failed", "error": "Build/startup simulation failed"},
                )
                self.record_failure(
                    mission_id, current_state, FailureCategory.DEPLOYMENT, fail_evidence.payload
                )
                target = (
                    MissionState.ROLLBACK
                    if mission.recovery_attempts >= self.evaluator.max_recovery_attempts
                    else MissionState.DIAGNOSE
                )
                return self._execute_transition(mission, target, fail_evidence, None)

            deploy_evidence = Evidence(
                kind=EvidenceKind.DEPLOYMENT,
                payload={"status": "started", "target": "local_simulated"},
            )
            mission = self.evaluator.transition(
                mission_id,
                MissionState.OBSERVE,
                deploy_evidence,
                actor="controller",
            )
            return mission, None

        if current_state is MissionState.OBSERVE:
            if self.simulate_observe_failure:
                fail_evidence = Evidence(
                    kind=EvidenceKind.FAILURE,
                    payload={"stable": False, "error": "Crash detected during observation window"},
                )
                self.record_failure(
                    mission_id, current_state, FailureCategory.OBSERVATION, fail_evidence.payload
                )
                target = (
                    MissionState.ROLLBACK
                    if mission.recovery_attempts >= self.evaluator.max_recovery_attempts
                    else MissionState.DIAGNOSE
                )
                return self._execute_transition(mission, target, fail_evidence, None)

            obs_evidence = Evidence(
                kind=EvidenceKind.OBSERVATION,
                payload={"stable": True, "duration_seconds": 5},
            )
            mission = self.evaluator.transition(
                mission_id,
                MissionState.VERIFY,
                obs_evidence,
                actor="controller",
            )
            return mission, None

        # -------------------------------------------------------------
        # 2. Agent-driven states (PLAN, IMPLEMENT, TEST, DIAGNOSE, REPAIR, VERIFY)
        # -------------------------------------------------------------
        agent = self._get_agent_for_state(current_state)
        if agent is None:
            raise TransitionError(f"No agent configured for state {current_state.value}")

        context = self._build_context(mission)
        output = await agent.run(context)

        # Handle agent execution failure
        if not output.succeeded:
            fail_evidence = Evidence(
                kind=EvidenceKind.FAILURE,
                payload={"errors": output.errors, "summary": output.summary},
            )

            # --- Provider failure classification ---
            # If the error originates from the LLM provider (rate-limit, network, API error),
            # do NOT route into the engineering recovery cycle.  Record as PROVIDER failure
            # and terminate the mission directly as FAILED so engineering metrics are clean.
            if _is_provider_error(output):
                self.record_failure(
                    mission_id, current_state, FailureCategory.PROVIDER, fail_evidence.payload
                )
                _log.warning(
                    f"Provider infrastructure failure in mission {mission_id} "
                    f"at state {current_state.value}: {output.summary}"
                )
                fail_evidence.payload["failure_kind"] = "provider_infrastructure"
                return self._execute_transition(mission, MissionState.FAILED, fail_evidence, output)

            # --- Engineering failure classification ---
            target_state = self._failure_target_for(current_state, mission)
            cat = (
                FailureCategory.IMPLEMENTATION
                if current_state in {MissionState.PLAN, MissionState.IMPLEMENT}
                else FailureCategory.RECOVERY
            )
            self.record_failure(mission_id, current_state, cat, fail_evidence.payload)
            return self._execute_transition(mission, target_state, fail_evidence, output)

        # Agent succeeded: determine next target and primary evidence
        target_state, primary_evidence = self._resolve_transition(current_state, output, mission)

        return self._execute_transition(mission, target_state, primary_evidence, output)

    def _failure_target_for(self, state: MissionState, mission: Mission) -> MissionState:
        """Route to appropriate failure/diagnostic/rollback state on unrecoverable step failure."""
        if state in {MissionState.PLAN, MissionState.DIAGNOSE}:
            return MissionState.FAILED
        if state is MissionState.IMPLEMENT:
            # A bad first attempt (patch didn't apply, code didn't import) is
            # usually fixable: hand it to the debugger while budget remains.
            if mission.recovery_attempts < self.evaluator.max_recovery_attempts:
                return MissionState.DIAGNOSE
            return MissionState.FAILED
        if mission.recovery_attempts >= self.evaluator.max_recovery_attempts:
            return MissionState.ROLLBACK
        return MissionState.DIAGNOSE

    def _resolve_transition(
        self, current_state: MissionState, output: AgentOutput, mission: Mission
    ) -> tuple[MissionState, Evidence]:
        """
        Determine target state and validate primary evidence based on agent output.
        """
        primary_evidence = output.evidence[0] if output.evidence else Evidence(
            kind=EvidenceKind.SUCCESS, payload=output.structured_result
        )

        if current_state is MissionState.PLAN:
            return MissionState.IMPLEMENT, primary_evidence

        if current_state is MissionState.IMPLEMENT:
            return MissionState.TEST, primary_evidence

        if current_state is MissionState.TEST:
            if primary_evidence.kind is EvidenceKind.TEST_PASS:
                return MissionState.DEPLOY, primary_evidence
            # Test failed! Record failure and check budget
            self.record_failure(
                mission.id, current_state, FailureCategory.TEST, primary_evidence.payload
            )
            if mission.recovery_attempts >= self.evaluator.max_recovery_attempts:
                return MissionState.ROLLBACK, primary_evidence
            return MissionState.DIAGNOSE, primary_evidence

        if current_state is MissionState.DIAGNOSE:
            hypothesis = primary_evidence.payload.get("root_cause_hypothesis", "").strip()
            confidence = primary_evidence.payload.get("confidence")
            self.record_failure(
                mission.id,
                current_state,
                FailureCategory.RECOVERY,
                primary_evidence.payload,
                hypothesis=hypothesis,
                confidence=confidence,
            )

            # Anti-loop check: exact match on normalized hypothesis
            norm_hypo = hypothesis.lower()
            history = self.hypotheses_history.setdefault(mission.id, [])
            if history and history[-1] == norm_hypo and norm_hypo != "":
                # Consecutive identical hypothesis -> escalate directly to ROLLBACK
                anti_loop_evidence = Evidence(
                    kind=EvidenceKind.FAILURE,
                    payload={
                        "reason": "repeated_hypothesis",
                        "hypothesis": hypothesis,
                        "message": "Consecutive identical root-cause hypothesis detected. Anti-loop policy escalated to ROLLBACK.",
                    },
                )
                return MissionState.ROLLBACK, anti_loop_evidence

            if norm_hypo:
                history.append(norm_hypo)

            return MissionState.REPAIR, primary_evidence

        if current_state is MissionState.REPAIR:
            if primary_evidence.payload.get("originating_test_passed"):
                return MissionState.VERIFY, primary_evidence
            # Repair failed to pass originating test
            self.record_failure(
                mission.id, current_state, FailureCategory.RECOVERY, primary_evidence.payload
            )
            if mission.recovery_attempts >= self.evaluator.max_recovery_attempts:
                return MissionState.ROLLBACK, primary_evidence
            return MissionState.DIAGNOSE, primary_evidence

        if current_state is MissionState.VERIFY:
            if self.simulate_regression_failure:
                primary_evidence = Evidence(
                    kind=EvidenceKind.TEST_FAIL,
                    payload={"passed": False, "reason": "regression_detected_across_suite"},
                )

            if primary_evidence.payload.get("passed"):
                return MissionState.RELEASE, primary_evidence

            # Verification failed
            self.record_failure(
                mission.id, current_state, FailureCategory.TEST, primary_evidence.payload
            )
            if mission.recovery_attempts >= self.evaluator.max_recovery_attempts:
                return MissionState.ROLLBACK, primary_evidence
            return MissionState.DIAGNOSE, primary_evidence

        raise TransitionError(f"Cannot resolve transition from state {current_state.value}")

    def _execute_transition(
        self,
        mission: Mission,
        target_state: MissionState,
        evidence: Evidence,
        output: AgentOutput | None,
    ) -> tuple[Mission, AgentOutput | None]:
        """
        Execute state transition with optional Git rollback execution on ROLLBACK.
        """
        if target_state is MissionState.ROLLBACK and self.repo_path:
            try:
                rollback_res = restore_checkpoint(self.repo_path, mission.id)
                evidence.payload["rollback_status"] = "success"
                evidence.payload["restored_sha"] = rollback_res.restored_sha
                mission = self.evaluator.transition(
                    mission.id,
                    MissionState.ROLLBACK,
                    evidence,
                    actor="controller",
                )
                return mission, output
            except RollbackError as exc:
                # If rollback itself fails, escalate to FAILED
                self.record_failure(
                    mission.id,
                    mission.state,
                    FailureCategory.ROLLBACK,
                    {"error": str(exc)},
                )
                fail_evidence = Evidence(
                    kind=EvidenceKind.FAILURE,
                    payload={"reason": "rollback_restoration_failed", "error": str(exc)},
                )
                mission = self.evaluator.transition(
                    mission.id,
                    MissionState.FAILED,
                    fail_evidence,
                    actor="controller",
                )
                return mission, output

        mission = self.evaluator.transition(
            mission.id,
            target_state,
            evidence,
            actor="controller",
        )
        return mission, output
