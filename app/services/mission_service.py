"""Mission lifecycle service for the NEXUS product application (Phase 9).

Connects API and user requests to real repository isolation, Git checkpointing,
LifecycleRunner state machine, specialized agents, Docker evaluator, and persistent storage.

Source: docs/04-software-architecture.md, docs/07-api-specification.md
"""

from __future__ import annotations

import asyncio
import os
import shutil
import tempfile
import time
from pathlib import Path
from typing import Any
from uuid import uuid4

import git
from git import Repo

from app.benchmark.evaluator import IndependentEvaluator
from app.benchmark.stub_llm import StateAwareStubLLM
from app.config.settings import get_settings
from app.controller.lifecycle import LifecycleRunner
from app.execution.container import ContainerRunner, is_docker_available
from app.git.checkpoint import create_checkpoint
from app.llm.groq import GroqProvider
from app.models.benchmark import BenchmarkTask, HiddenAcceptanceTests, TaskCategory, TaskMode
from app.models.llm import LLMProvider
from app.observability.logger import get_logger
from app.persistence.mission_repository import MissionRepository
from app.schemas.mission import (
    MissionCreateRequest,
    MissionDetailResponse,
    MissionSummaryResponse,
    RepositoryValidationResponse,
    resolve_mission_mode,
)
from app.state_machine.runtime import (
    InMemoryMissionStore,
    MissionState,
    TransitionEvaluator,
)
from app.telemetry.collector import MissionTelemetryCollector
from app.tools import build_default_tool_registry

_log = get_logger("app.services.mission_service")


class MissionService:
    """Manages creation, execution, observation, and storage of real engineering missions."""

    def __init__(
        self,
        repository: MissionRepository | None = None,
        llm: LLMProvider | None = None,
        evaluator: IndependentEvaluator | None = None,
    ) -> None:
        self.repository = repository or MissionRepository()
        self.llm = llm
        self.evaluator = evaluator or IndependentEvaluator()

        # In-memory runtime handles for active missions
        self._active_stores: dict[str, InMemoryMissionStore] = {}
        self._active_runners: dict[str, LifecycleRunner] = {}
        self._active_telemetry: dict[str, MissionTelemetryCollector] = {}
        self._active_tasks: dict[str, asyncio.Task[None]] = {}
        self._active_workspaces: dict[str, str] = {}
        self._starting_commits: dict[str, str] = {}

    def _get_llm(self, provider_name: str | None = None, model_name: str | None = None) -> LLMProvider:
        """Resolve LLM provider from explicit config or environment settings."""
        if self.llm:
            return self.llm
        if provider_name in ("stub", "offline"):
            return StateAwareStubLLM()
        settings = get_settings()
        override_settings = settings.model_copy()
        if model_name:
            override_settings.llm_model = model_name
        return GroqProvider(settings=override_settings)

    def validate_repository(self, repo_path: str) -> RepositoryValidationResponse:
        """Validate whether a path exists, is a valid Git repository, and inspect its status."""
        p = Path(repo_path).resolve()
        if not p.exists():
            return RepositoryValidationResponse(
                valid=False,
                path=str(p),
                error=f"Directory does not exist: {p}",
            )
        if not p.is_dir():
            return RepositoryValidationResponse(
                valid=False,
                path=str(p),
                error=f"Path is not a directory: {p}",
            )

        try:
            repo = Repo(p)
            head_commit = repo.head.commit.hexsha if repo.head.is_valid() else None
            branch = repo.active_branch.name if not repo.head.is_detached else "DETACHED"
            is_clean = not repo.is_dirty(untracked_files=True)
            # Count files excluding .git
            file_count = sum(1 for root, _, files in os.walk(p) if ".git" not in root for _ in files)
            return RepositoryValidationResponse(
                valid=True,
                path=str(p),
                is_git=True,
                head_commit=head_commit,
                current_branch=branch,
                is_clean=is_clean,
                file_count=file_count,
            )
        except git.InvalidGitRepositoryError:
            return RepositoryValidationResponse(
                valid=False,
                path=str(p),
                is_git=False,
                error=f"Not a git repository: {p}. Initialize with 'git init' first.",
            )
        except Exception as exc:  # noqa: BLE001
            return RepositoryValidationResponse(
                valid=False,
                path=str(p),
                error=str(exc),
            )

    def create_mission(self, req: MissionCreateRequest) -> MissionDetailResponse:
        """Create and register a new mission."""
        mission_id = f"nexus-m-{uuid4().hex[:8]}"

        # Validate repository if repository_source is present
        repo_info = None
        if req.repository_source:
            if req.repository_source.type == "local_path" and req.repository_source.path:
                v = self.validate_repository(req.repository_source.path)
                if not v.valid:
                    raise ValueError(f"Invalid repository: {v.error}")
                repo_info = {
                    "type": "local_path",
                    "path": v.path,
                    "head_commit": v.head_commit,
                    "branch": v.current_branch,
                    "is_clean": v.is_clean,
                }
            elif req.repository_source.type == "git_url" and req.repository_source.url:
                repo_info = {"type": "git_url", "url": req.repository_source.url}

        store = InMemoryMissionStore()
        mission = store.create(
            mission_id,
            list(req.acceptance_criteria),
            config_overrides=req.config_overrides,
        )
        self._active_stores[mission_id] = store

        now = time.time()
        canonical_mode = resolve_mission_mode({
            "mode": req.mode,
            "config_overrides": req.config_overrides,
            "title": req.title,
        })
        record: dict[str, Any] = {
            "mission_id": mission_id,
            "title": req.title,
            "mode": canonical_mode,
            "status": "created",
            "current_state": mission.state.value,
            "acceptance_criteria": list(req.acceptance_criteria),
            "spec_text": req.spec_text,
            "repository_source": repo_info,
            "config_overrides": req.config_overrides,
            "provider": req.provider,
            "model": req.model,
            "max_steps": req.max_steps,
            "max_recovery_attempts": req.max_recovery_attempts,
            "created_at": now,
            "completed_at": None,
            "duration_seconds": 0.0,
            "recovery_attempts": 0,
            "active_agent": "PLANNER",
            "latest_action": "Mission registered",
            "events": [
                {
                    "sequence": 1,
                    "from_state": None,
                    "to_state": "PLAN",
                    "reason": "mission created",
                    "evidence": None,
                    "timestamp": now,
                }
            ],
            "failures": [],
            "git_state": repo_info or {},
            "test_results": {},
            "verification": {},
            "evaluator": {},
            "telemetry": {},
            "diff": None,
        }

        self.repository.save(record)
        _log.info(f"Created mission {mission_id}: '{req.title}'")
        return MissionDetailResponse(**record)

    async def start_mission(self, mission_id: str) -> MissionDetailResponse:
        """Launch autonomous execution of a registered mission in the background."""
        record = self.repository.get(mission_id)
        if not record:
            raise KeyError(f"Mission '{mission_id}' not found")

        if record.get("status") in ("running", "completed"):
            return MissionDetailResponse(**record)

        store = self._active_stores.get(mission_id)
        if not store:
            store = InMemoryMissionStore()
            store.create(
                mission_id,
                record["acceptance_criteria"],
                config_overrides=record.get("config_overrides"),
            )
            self._active_stores[mission_id] = store

        mission = store.get(mission_id)

        # Set up isolated workspace
        repo_source = record.get("repository_source") or {}
        ws_dir = tempfile.mkdtemp(prefix=f"nexus_ws_{mission_id}_")
        self._active_workspaces[mission_id] = ws_dir

        starting_commit = None
        mode = resolve_mission_mode(record)
        if repo_source.get("path") and os.path.exists(repo_source["path"]):
            src_path = repo_source["path"]
            shutil.copytree(src_path, ws_dir, dirs_exist_ok=True)
            try:
                repo = Repo(ws_dir)
                starting_commit = repo.head.commit.hexsha
                self._starting_commits[mission_id] = starting_commit
                # Create pre-mission git checkpoint
                create_checkpoint(ws_dir, mission_id)
            except Exception as exc:  # noqa: BLE001
                _log.warning(f"Could not create checkpoint for mission {mission_id}: {exc}")
        elif mode in ("FROM_SCRATCH", "from_scratch"):
            # Initialize empty git repo
            repo = Repo.init(ws_dir)
            readme = Path(ws_dir) / "README.md"
            readme.write_text(f"# {record['title']}\n\n{record.get('spec_text', '')}\n", encoding="utf-8")
            repo.index.add(["README.md"])
            commit = repo.index.commit("Initial commit from spec")
            starting_commit = commit.hexsha
            self._starting_commits[mission_id] = starting_commit
            create_checkpoint(ws_dir, mission_id)

        max_recovery = record.get("max_recovery_attempts", 3)
        evaluator_sm = TransitionEvaluator(store, max_recovery_attempts=max_recovery)
        c_runner = ContainerRunner() if is_docker_available() else None
        tools = build_default_tool_registry(container_runner=c_runner)
        llm = self._get_llm(record.get("provider"), record.get("model"))

        runner = LifecycleRunner(
            evaluator=evaluator_sm,
            tools=tools,
            llm=llm,
            repo_path=ws_dir,
        )

        # Wire failure simulation hooks if requested for acceptance testing
        overrides = record.get("config_overrides", {})
        if overrides.get("simulate_deploy_failure"):
            runner.simulate_deploy_failure = True
        if overrides.get("simulate_observe_failure"):
            runner.simulate_observe_failure = True
        if overrides.get("simulate_regression_failure"):
            runner.simulate_regression_failure = True

        self._active_runners[mission_id] = runner

        # Setup telemetry
        tc = MissionTelemetryCollector(
            mission_id=mission_id,
            task_id=mission_id,
            condition="nexus",
            repository=repo_source.get("path", ws_dir),
            base_commit=starting_commit,
            category=overrides.get("category", "product_mission"),
            complexity=1,
        )
        self._active_telemetry[mission_id] = tc

        record["status"] = "running"
        record["current_state"] = mission.state.value
        self.repository.save(record)

        # Launch background task
        task = asyncio.create_task(self._run_mission_loop(mission_id))
        self._active_tasks[mission_id] = task

        return MissionDetailResponse(**record)

    async def _run_mission_loop(self, mission_id: str) -> None:
        """Asynchronous execution loop for an active mission."""
        record = self.repository.get(mission_id)
        if not record:
            return

        store = self._active_stores[mission_id]
        runner = self._active_runners[mission_id]
        tc = self._active_telemetry.get(mission_id)
        llm = runner.llm
        ws_dir = self._active_workspaces.get(mission_id)
        starting_commit = self._starting_commits.get(mission_id)
        max_steps = record.get("max_steps", 15)

        t_start = time.time()
        steps = 0
        mission = store.get(mission_id)

        try:
            while not mission.terminal and steps < max_steps:
                steps += 1
                mission, agent_output = await runner.run_step(mission_id)

                # Update live record
                record["current_state"] = mission.state.value
                record["recovery_attempts"] = mission.recovery_attempts
                record["duration_seconds"] = round(time.time() - t_start, 2)
                record["events"] = [
                    {
                        "sequence": e.sequence,
                        "from_state": e.from_state.value if e.from_state else None,
                        "to_state": e.to_state.value,
                        "reason": e.reason,
                        "evidence": e.evidence,
                        "timestamp": getattr(e, "timestamp", time.time()),
                    }
                    for e in mission.events
                ]
                record["failures"] = [f.to_dict() for f in runner.failures]

                # Track active agent and structured results
                if agent_output:
                    record["latest_action"] = agent_output.summary
                    if hasattr(agent_output, "agent") and agent_output.agent:
                        record["active_agent"] = agent_output.agent.value.upper()
                        if agent_output.agent.value == "tester" and agent_output.structured_result:
                            record["test_results"] = agent_output.structured_result
                        elif agent_output.agent.value == "verifier" and agent_output.structured_result:
                            record["verification"] = agent_output.structured_result
                else:
                    agent_obj = runner._get_agent_for_state(mission.state)
                    record["active_agent"] = agent_obj.role.value.upper() if agent_obj else "CONTROLLER"

                # Sync live telemetry from LLM provider
                if tc:
                    if hasattr(llm, "call_history"):
                        curr_calls = len(tc.telemetry.llm_calls)
                        for c in llm.call_history[curr_calls:]:
                            tc.record_llm_call(c.to_dict())
                    elif hasattr(llm, "call_count"):
                        while len(tc.telemetry.llm_calls) < llm.call_count:
                            tc.record_llm_call({
                                "provider": "stub",
                                "model": "stub-v1",
                                "latency_ms": 10.0,
                                "prompt_tokens": 50,
                                "completion_tokens": 50,
                            })
                    record["telemetry"] = tc.to_dict()

                # Calculate live git changes
                if ws_dir and os.path.exists(ws_dir):
                    try:
                        repo = Repo(ws_dir)
                        curr_commit = repo.head.commit.hexsha
                        changed_files: list[str] = []
                        diff_text: str | None = None
                        if starting_commit:
                            diff_text = repo.git.diff(starting_commit, "HEAD")
                            raw_files = repo.git.diff(starting_commit, "HEAD", name_only=True)
                            changed_files = [f for f in raw_files.splitlines() if f.strip()]
                        record["git_state"] = {
                            "starting_commit": starting_commit,
                            "terminal_commit": curr_commit,
                            "workspace_path": ws_dir,
                            "changed_files": changed_files,
                        }
                        record["diff"] = diff_text
                    except Exception:  # noqa: BLE001, S110
                        pass

                self.repository.save(record)

            # Determine final git commit and diff
            terminal_commit = starting_commit
            diff_text = None
            changed_files = []
            if ws_dir and os.path.exists(ws_dir):
                try:
                    repo = Repo(ws_dir)
                    terminal_commit = repo.head.commit.hexsha
                    if starting_commit:
                        diff_text = repo.git.diff(starting_commit, "HEAD")
                        raw_files = repo.git.diff(starting_commit, "HEAD", name_only=True)
                        changed_files = [f for f in raw_files.splitlines() if f.strip()]
                except Exception:  # noqa: BLE001, S110
                    pass

            # Independent Evaluation
            eval_res: dict[str, Any] = {}
            if mission.state == MissionState.RELEASE:
                try:
                    overrides = record.get("config_overrides", {})
                    hidden_files = overrides.get("hidden_test_files", [])
                    task_spec = BenchmarkTask(
                        task_id=mission_id,
                        name=record.get("title", mission_id),
                        category=TaskCategory.FEATURE,
                        complexity_level=1,
                        mode=TaskMode.EXISTING_REPO if resolve_mission_mode(record) != "FROM_SCRATCH" else TaskMode.FROM_SCRATCH,
                        mission_description=record.get("title", ""),
                        acceptance_criteria=list(record.get("acceptance_criteria", [])),
                        hidden_acceptance_tests=HiddenAcceptanceTests(
                            test_files=hidden_files,
                            expected_results={"hidden_acceptance": "pass"},
                        ),
                    )
                    ev = await self.evaluator.evaluate_containerized(
                        mission_id=mission_id,
                        task=task_spec,
                        mission_state=mission.state,
                        condition="nexus",
                        workspace_path=ws_dir or "",
                    )
                    eval_res = ev.to_dict()
                except Exception as exc:  # noqa: BLE001
                    eval_res = {
                        "passed": False,
                        "error": str(exc),
                        "status": "evaluator_error",
                    }

            # Finalize telemetry
            if tc:
                if hasattr(llm, "call_history"):
                    curr_calls = len(tc.telemetry.llm_calls)
                    for c in llm.call_history[curr_calls:]:
                        tc.record_llm_call(c.to_dict())
                elif hasattr(llm, "call_count"):
                    while len(tc.telemetry.llm_calls) < llm.call_count:
                        tc.record_llm_call({
                            "provider": "stub",
                            "model": "stub-v1",
                            "latency_ms": 10.0,
                            "prompt_tokens": 50,
                            "completion_tokens": 50,
                        })
                tc.finalize(terminal_status=mission.state.value, terminal_commit=terminal_commit)
                record["telemetry"] = tc.to_dict()

            t_end = time.time()
            record["status"] = "completed"
            record["completed_at"] = t_end
            record["duration_seconds"] = round(t_end - t_start, 2)
            record["current_state"] = mission.state.value
            record["evaluator"] = eval_res
            record["diff"] = diff_text
            record["git_state"] = {
                "starting_commit": starting_commit,
                "terminal_commit": terminal_commit,
                "workspace_path": ws_dir,
                "changed_files": changed_files,
            }
            self.repository.save(record)
            _log.info(f"Mission {mission_id} finished in {mission.state.value} ({record['duration_seconds']}s)")

        except Exception as exc:  # noqa: BLE001
            _log.error(f"Mission {mission_id} execution crashed: {exc}")
            record["status"] = "failed"
            record["current_state"] = "FAILED"
            record["latest_action"] = f"Fatal execution error: {exc}"
            record["completed_at"] = time.time()
            record["duration_seconds"] = round(time.time() - t_start, 2)
            self.repository.save(record)

    def cancel_mission(self, mission_id: str) -> MissionDetailResponse:
        """Cancel an active mission."""
        record = self.repository.get(mission_id)
        if not record:
            raise KeyError(f"Mission '{mission_id}' not found")

        # Cancel async task if running
        async_task = self._active_tasks.get(mission_id)
        if async_task and not async_task.done():
            async_task.cancel()

        runner = self._active_runners.get(mission_id)
        if runner:
            runner.cancel_mission(mission_id, reason="User cancelled from API")

        record["status"] = "cancelled"
        record["current_state"] = MissionState.CANCELLED.value
        record["completed_at"] = time.time()
        self.repository.save(record)
        return MissionDetailResponse(**record)

    def get_mission(self, mission_id: str) -> MissionDetailResponse | None:
        """Get full details of a mission."""
        record = self.repository.get(mission_id)
        if not record:
            return None
        rec = dict(record)
        rec["mode"] = resolve_mission_mode(rec)
        return MissionDetailResponse(**rec)

    def list_missions(self) -> list[MissionSummaryResponse]:
        """List all missions."""
        records = self.repository.list_all()
        summaries: list[MissionSummaryResponse] = []
        for r in records:
            ev = r.get("evaluator", {})
            repo = r.get("repository_source", {})
            summaries.append(
                MissionSummaryResponse(
                    mission_id=r["mission_id"],
                    title=r.get("title", r["mission_id"]),
                    mode=resolve_mission_mode(r),
                    status=r.get("status", "unknown"),
                    current_state=r.get("current_state", "PLAN"),
                    created_at=r.get("created_at", 0.0),
                    completed_at=r.get("completed_at"),
                    duration_seconds=r.get("duration_seconds", 0.0),
                    recovery_attempts=r.get("recovery_attempts", 0),
                    task_category=r.get("config_overrides", {}).get("category"),
                    repository_path=repo.get("path") if repo else None,
                    evaluator_passed=ev.get("passed") if ev else None,
                )
            )
        return summaries
