"""Pydantic schemas for the NEXUS product API (Phase 9).

Source: docs/07-api-specification.md, docs/11-data-model.md
"""

from __future__ import annotations

import time
from typing import Any, Literal

from pydantic import BaseModel, Field, model_validator


class RepositorySourceSchema(BaseModel):
    """Specification of an engineering repository source."""

    type: Literal["local_path", "git_url"]
    path: str | None = None
    url: str | None = None

    @model_validator(mode="after")
    def validate_source(self) -> RepositorySourceSchema:
        if self.type == "local_path":
            if not self.path or not self.path.strip():
                raise ValueError("path is required when repository_source.type is 'local_path'")
        elif self.type == "git_url":
            if not self.url or not self.url.strip():
                raise ValueError("url is required when repository_source.type is 'git_url'")
        return self


def resolve_mission_mode(record: dict[str, Any] | Any) -> str:
    """Resolve the canonical product mode: BUILD_NEW, DEMO, or EXISTING_REPOSITORY."""
    if hasattr(record, "model_dump"):
        data = record.model_dump()
    elif isinstance(record, dict):
        data = record
    else:
        data = getattr(record, "__dict__", {})

    cfg = data.get("config_overrides") or {}
    raw_mode = str(data.get("mode") or "").upper()
    title = str(data.get("title") or "")

    if (
        cfg.get("build_new")
        or raw_mode in ("BUILD_NEW", "BUILDNEW")
        or title.startswith("Build New:")
    ):
        return "BUILD_NEW"
    if (
        cfg.get("demo")
        or raw_mode in ("DEMO",)
        or title.startswith("Demo:")
    ):
        return "DEMO"
    if raw_mode in ("FROM_SCRATCH",):
        return "FROM_SCRATCH"
    return "EXISTING_REPOSITORY"


class MissionCreateRequest(BaseModel):
    """Request payload to create and queue an autonomous software mission."""

    title: str = Field(..., min_length=1, max_length=200, description="Short title describing the mission")
    mode: Literal[
        "existing_repo",
        "from_scratch",
        "BUILD_NEW",
        "EXISTING_REPOSITORY",
        "DEMO",
        "build_new",
        "demo",
    ] = "existing_repo"
    repository_source: RepositorySourceSchema | None = None
    spec_text: str | None = None
    acceptance_criteria: list[str] = Field(
        default_factory=list,
        min_length=1,
        description="Explicit, verifiable acceptance criteria for the mission",
    )
    config_overrides: dict[str, Any] = Field(default_factory=dict)
    provider: str | None = None
    model: str | None = None
    max_steps: int = Field(default=15, ge=1, le=50)
    max_recovery_attempts: int = Field(default=3, ge=0, le=10)

    @model_validator(mode="after")
    def validate_mode_and_source(self) -> MissionCreateRequest:
        norm = self.mode.upper()
        if norm in ("EXISTING_REPO", "EXISTING_REPOSITORY"):
            if not self.repository_source:
                raise ValueError("repository_source is required when mode is 'existing_repo'")
        elif norm in ("BUILD_NEW", "BUILDNEW"):
            if not self.repository_source and not self.spec_text:
                raise ValueError("repository_source or spec_text is required when mode is 'BUILD_NEW'")
        elif norm == "DEMO":
            if not self.repository_source:
                raise ValueError("repository_source is required when mode is 'DEMO'")
        elif norm == "FROM_SCRATCH":
            if self.repository_source is not None:
                raise ValueError("repository_source must be omitted when mode is 'from_scratch'")
            if not self.spec_text:
                raise ValueError("spec_text is required when mode is 'from_scratch'")
        return self


class MissionSummaryResponse(BaseModel):
    """Compact summary of a mission for list views."""

    mission_id: str
    title: str
    mode: str
    status: str
    current_state: str
    created_at: float
    completed_at: float | None = None
    duration_seconds: float = 0.0
    recovery_attempts: int = 0
    task_category: str | None = None
    repository_path: str | None = None
    evaluator_passed: bool | None = None


class MissionDetailResponse(BaseModel):
    """Detailed view of an individual mission."""

    mission_id: str
    title: str
    mode: str
    status: str
    current_state: str
    acceptance_criteria: list[str]
    spec_text: str | None = None
    repository_source: dict[str, Any] | None = None
    created_at: float
    completed_at: float | None = None
    duration_seconds: float = 0.0
    recovery_attempts: int = 0
    active_agent: str | None = None
    latest_action: str | None = None
    events: list[dict[str, Any]] = Field(default_factory=list)
    failures: list[dict[str, Any]] = Field(default_factory=list)
    git_state: dict[str, Any] = Field(default_factory=dict)
    test_results: dict[str, Any] = Field(default_factory=dict)
    verification: dict[str, Any] = Field(default_factory=dict)
    evaluator: dict[str, Any] = Field(default_factory=dict)
    telemetry: dict[str, Any] = Field(default_factory=dict)
    diff: str | None = None


class RepositoryValidationRequest(BaseModel):
    """Request to validate an existing repository before mission launch."""

    path: str


class RepositoryValidationResponse(BaseModel):
    """Response verifying whether the repository exists and is a valid Git workspace."""

    valid: bool
    path: str
    is_git: bool = False
    head_commit: str | None = None
    current_branch: str | None = None
    is_clean: bool = True
    error: str | None = None
    file_count: int = 0


class HealthResponse(BaseModel):
    """System health and readiness status."""

    status: str = "ok"
    version: str = "0.1.0"
    docker_available: bool = False
    llm_configured: bool = False
    provider: str | None = None
    model: str | None = None
    timestamp: float = Field(default_factory=time.time)


class DemoTaskStartRequest(BaseModel):
    """Request to initiate a curated demo mission."""

    task_id: str = Field(..., description="ID of the demo task from catalog")
    provider: str | None = None
    model: str | None = None


class BuildNewRequest(BaseModel):
    """Request to synthesize a new project from natural language."""

    description: str = Field(..., min_length=5, description="Natural language specification of the project to build")
    project_name: str | None = None
    acceptance_criteria: list[str] = Field(default_factory=list)
    provider: str | None = None
    model: str | None = None

