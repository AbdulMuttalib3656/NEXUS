"""FastAPI REST API routes for NEXUS Phase 9 product application.

Source: docs/07-api-specification.md
"""

from __future__ import annotations

import asyncio
import json
import logging
from collections.abc import AsyncGenerator

from fastapi import APIRouter, HTTPException, Query, status
from fastapi.responses import StreamingResponse

from app.config.settings import get_settings
from app.demo.catalog import get_demo_repositories, get_demo_tasks
from app.schemas.mission import (
    BuildNewRequest,
    DemoTaskStartRequest,
    HealthResponse,
    MissionCreateRequest,
    MissionDetailResponse,
    MissionSummaryResponse,
    RepositoryValidationRequest,
    RepositoryValidationResponse,
)
from app.services.artifact_service import get_artifact_tree, get_file_content, resolve_workspace
from app.services.build_new_service import BuildNewService
from app.services.demo_service import DemoService
from app.services.mission_service import MissionService

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/v1")
_service: MissionService | None = None



def get_mission_service() -> MissionService:
    global _service
    if _service is None:
        _service = MissionService()
    return _service


def set_mission_service(service: MissionService) -> None:
    global _service
    _service = service


@router.get("/health", response_model=HealthResponse)
def health() -> HealthResponse:
    """Basic liveness check."""
    settings = get_settings()
    llm_configured = bool(
        settings.groq_api_key and settings.groq_api_key.get_secret_value()
    )
    return HealthResponse(
        status="ok",
        version="0.1.0",
        llm_configured=llm_configured,
        provider="groq" if llm_configured else None,
        model=settings.llm_model,
    )


@router.get("/health/ready", response_model=HealthResponse)
def health_ready() -> HealthResponse:
    """Readiness check including Docker daemon and LLM configuration."""
    settings = get_settings()
    llm_configured = bool(
        settings.groq_api_key and settings.groq_api_key.get_secret_value()
    )

    docker_available = False
    try:
        import docker

        client = docker.from_env()
        client.ping()
        docker_available = True
    except Exception as exc:  # noqa: BLE001
        logger.warning(f"Docker check failed: {type(exc).__name__}: {exc}")
        docker_available = False

    return HealthResponse(
        status="ready" if (docker_available or llm_configured) else "degraded",
        version="0.1.0",
        docker_available=docker_available,
        llm_configured=llm_configured,
        provider="groq" if llm_configured else None,
        model=settings.llm_model,
    )


@router.post("/validate-repository", response_model=RepositoryValidationResponse)
def validate_repository(req: RepositoryValidationRequest) -> RepositoryValidationResponse:
    """Validate a local Git repository before starting a mission."""
    service = get_mission_service()
    return service.validate_repository(req.path)


@router.post("/missions", response_model=MissionDetailResponse, status_code=status.HTTP_201_CREATED)
def create_mission(req: MissionCreateRequest) -> MissionDetailResponse:
    """Create a new mission with specified repository and acceptance criteria."""
    service = get_mission_service()
    try:
        return service.create_mission(req)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to create mission",
        ) from exc


@router.post("/missions/{mission_id}/start", response_model=MissionDetailResponse)
async def start_mission(mission_id: str) -> MissionDetailResponse:
    """Start execution of a registered mission."""
    service = get_mission_service()
    try:
        return await service.start_mission(mission_id)
    except KeyError:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Mission '{mission_id}' not found") from None
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to start mission",
        ) from exc


@router.post("/missions/{mission_id}/cancel", response_model=MissionDetailResponse)
def cancel_mission(mission_id: str) -> MissionDetailResponse:
    """Cancel an active mission."""
    service = get_mission_service()
    try:
        return service.cancel_mission(mission_id)
    except KeyError:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Mission '{mission_id}' not found") from None
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to cancel mission",
        ) from exc


@router.get("/missions", response_model=list[MissionSummaryResponse])
def list_missions() -> list[MissionSummaryResponse]:
    """List all missions."""
    service = get_mission_service()
    return service.list_missions()


@router.get("/missions/{mission_id}", response_model=MissionDetailResponse)
def get_mission(mission_id: str) -> MissionDetailResponse:
    """Get complete details, events, and results of a mission."""
    service = get_mission_service()
    mission = service.get_mission(mission_id)
    if not mission:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Mission '{mission_id}' not found")
    return mission


@router.get("/missions/{mission_id}/events")
def get_mission_events(mission_id: str) -> list[dict]:
    """Get the full chronological event log of a mission."""
    service = get_mission_service()
    mission = service.get_mission(mission_id)
    if not mission:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Mission '{mission_id}' not found")
    return mission.events


@router.get("/missions/{mission_id}/stream")
async def stream_mission_progress(mission_id: str) -> StreamingResponse:
    """Server-Sent Events (SSE) stream providing real-time updates for an active mission."""
    service = get_mission_service()
    mission = service.get_mission(mission_id)
    if not mission:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Mission '{mission_id}' not found")

    async def event_generator() -> AsyncGenerator[str, None]:
        last_event_count = 0
        last_state = None
        while True:
            current = service.get_mission(mission_id)
            if not current:
                break

            current_events = len(current.events)
            if current_events != last_event_count or current.current_state != last_state:
                last_event_count = current_events
                last_state = current.current_state
                data = json.dumps(current.model_dump(), default=str)
                yield f"data: {data}\n\n"

            if current.status in ("completed", "failed", "cancelled"):
                # Send terminal message and exit
                data = json.dumps(current.model_dump(), default=str)
                yield f"data: {data}\n\n"
                break

            await asyncio.sleep(1.0)

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


@router.delete("/missions/{mission_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_mission(mission_id: str) -> None:
    """Delete a mission record from storage."""
    service = get_mission_service()
    deleted = service.repository.delete(mission_id)
    if not deleted:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Mission '{mission_id}' not found")


# ==============================================================================
# Demo Endpoints
# ==============================================================================
@router.get("/demo/repositories")
def list_demo_repositories() -> list[dict]:
    """List all 6 canonical demo repositories with metadata."""
    return get_demo_repositories()


@router.get("/demo/tasks")
def list_demo_tasks(repository: str | None = None) -> list[dict]:
    """List all 20 curated demo tasks, optionally filtered by repository."""
    return get_demo_tasks(repository_name=repository)


@router.post("/demo/start", response_model=MissionDetailResponse)
async def start_demo_task(req: DemoTaskStartRequest) -> MissionDetailResponse:
    """Launch a curated demo task on an isolated ephemeral workspace."""
    service = get_mission_service()
    demo_svc = DemoService(mission_service=service)
    try:
        mission_id, _ = demo_svc.launch_demo_mission(
            task_id=req.task_id,
            provider=req.provider or "groq",
            model=req.model,
        )
        return await service.start_mission(mission_id)
    except KeyError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to start demo mission",
        ) from exc


# ==============================================================================
# Build New Endpoints
# ==============================================================================
@router.post("/build-new", response_model=MissionDetailResponse)
async def build_new_project(req: BuildNewRequest) -> MissionDetailResponse:
    """Synthesize a new software project from natural language and run NEXUS lifecycle."""
    service = get_mission_service()
    build_svc = BuildNewService(mission_service=service)
    try:
        mission_id, _ = build_svc.launch_build_new(
            description=req.description,
            project_name=req.project_name,
            criteria=req.acceptance_criteria or None,
            provider=req.provider or "groq",
            model=req.model,
        )
        return await service.start_mission(mission_id)
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to build new project",
        ) from exc


# ==============================================================================
# Artifact Inspection Endpoints
# ==============================================================================
@router.get("/missions/{mission_id}/artifact")
def get_mission_artifact_metadata(mission_id: str) -> dict:
    """Return artifact metadata for a mission: mode, project identity, workspace availability."""
    service = get_mission_service()
    record = service.repository.get(mission_id)
    if not record:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Mission '{mission_id}' not found")

    from app.schemas.mission import resolve_mission_mode
    mode = resolve_mission_mode(record)
    workspace = resolve_workspace(record)

    if not workspace:
        return {
            "mission_id": mission_id,
            "mode": mode,
            "available": False,
            "reason": "Workspace has been cleaned up or is no longer accessible.",
            "workspace_path": None,
            "project_name": None,
        }

    # Derive human-readable project name from path
    project_name = workspace.name
    repo_src = record.get("repository_source") or {}
    if repo_src.get("path"):
        project_name = str(repo_src["path"]).rstrip("/\\").split("/")[-1].split("\\")[-1]

    return {
        "mission_id": mission_id,
        "mode": mode,
        "available": True,
        "reason": None,
        "workspace_path": str(workspace),
        "project_name": project_name,
        "title": record.get("title", ""),
    }


@router.get("/missions/{mission_id}/artifact/files")
def get_mission_artifact_files(
    mission_id: str,
    path: str | None = Query(default=None, description="Relative file path within workspace (omit for tree listing)"),
) -> dict:
    """
    Return the file tree or content of a single file within the mission's workspace.

    Security: workspace is resolved server-side from the mission record.
    The client supplies only a relative path within that workspace.
    Path traversal is rejected by the underlying _resolve_and_check jail.
    """
    service = get_mission_service()
    record = service.repository.get(mission_id)
    if not record:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Mission '{mission_id}' not found")

    workspace = resolve_workspace(record)
    if not workspace:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Artifact workspace not available for this mission.",
        )

    if path:
        # Return single file content
        result = get_file_content(workspace, path)
        return result
    else:
        # Return file tree
        tree = get_artifact_tree(workspace)
        return {
            "mission_id": mission_id,
            "workspace": str(workspace),
            "tree": tree,
        }



# ==============================================================================
# Publish released mission as a GitHub pull request
# ==============================================================================
@router.post("/missions/{mission_id}/publish")
def publish_mission(mission_id: str, repo: str = Query(..., description="owner/name"), base: str = "main") -> dict:
    """Open a PR with the mission's changes. Only allowed once the mission is RELEASED."""
    from app.services.github_publisher import PublishError, publish_pull_request

    record = get_mission_service().repository.get(mission_id)
    if not record:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Mission '{mission_id}' not found")
    if record.get("current_state") != "RELEASE":
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Only released missions can be published")
    workspace = resolve_workspace(record)
    if workspace is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Mission workspace not available")
    body = f"Opened by NEXUS after mission `{mission_id}` passed verification and independent evaluation."
    try:
        url = publish_pull_request(workspace, repo, mission_id, record.get("title") or mission_id, body, base)
    except PublishError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    return {"pull_request_url": url}
