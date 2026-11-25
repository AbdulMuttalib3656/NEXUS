"""Regression and integration tests for Build-New history integration and product modes.

Validates:
- Build-New mission persistence on disk
- Build-New mission appearing in GET /api/v1/missions history
- Build-New history detail retrieval with requirement spec, repo path, criteria
- Three product modes: BUILD_NEW, DEMO, EXISTING_REPOSITORY
- History records survival across server / repository restarts
- Coexistence of all three modes without overwriting
- Non-fabrication: real disk persistence and schema compliance
"""

from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient
from git import Repo

from app.api.routes import set_mission_service
from app.benchmark.stub_llm import StateAwareStubLLM
from app.main import app
from app.persistence.mission_repository import MissionRepository
from app.schemas.mission import (
    MissionCreateRequest,
    RepositorySourceSchema,
    resolve_mission_mode,
)
from app.services.build_new_service import BuildNewService
from app.services.mission_service import MissionService


def test_resolve_mission_mode_logic():
    """Verify resolve_mission_mode correctly resolves all product modes."""
    # Build New by explicit mode
    assert resolve_mission_mode({"mode": "BUILD_NEW"}) == "BUILD_NEW"
    assert resolve_mission_mode({"mode": "build_new"}) == "BUILD_NEW"
    # Build New by override or title
    assert resolve_mission_mode({"config_overrides": {"build_new": True}}) == "BUILD_NEW"
    assert resolve_mission_mode({"title": "Build New: microservice-x"}) == "BUILD_NEW"

    # Demo by explicit mode
    assert resolve_mission_mode({"mode": "DEMO"}) == "DEMO"
    assert resolve_mission_mode({"mode": "demo"}) == "DEMO"
    # Demo by override or title
    assert resolve_mission_mode({"config_overrides": {"demo": True}}) == "DEMO"
    assert resolve_mission_mode({"title": "Demo: Health Metadata (EASY)"}) == "DEMO"

    # Existing Repository
    assert resolve_mission_mode({"mode": "EXISTING_REPOSITORY"}) == "EXISTING_REPOSITORY"
    assert resolve_mission_mode({"mode": "existing_repo"}) == "EXISTING_REPOSITORY"
    assert resolve_mission_mode({"repository_source": {"type": "local_path", "path": "/test"}}) == "EXISTING_REPOSITORY"

    # From scratch
    assert resolve_mission_mode({"mode": "FROM_SCRATCH"}) == "FROM_SCRATCH"
    assert resolve_mission_mode({"mode": "from_scratch"}) == "FROM_SCRATCH"


def test_build_new_persistence_and_history_retrieval(tmp_path: Path):
    """Verify Build-New creates physical files, persists to disk, and appears in history."""
    repo = MissionRepository(storage_dir=tmp_path / "missions")
    stub_llm = StateAwareStubLLM()
    service = MissionService(repository=repo, llm=stub_llm)
    build_svc = BuildNewService(mission_service=service)

    spec = "Build a sample key-value store service with GET, PUT, DELETE endpoints and tests."
    criteria = ["Endpoints operate properly", "Pytest passes"]
    mission_id, project_dir = build_svc.launch_build_new(
        description=spec,
        project_name="kv-store",
        criteria=criteria,
        provider="stub",
    )

    # 1. Project directory physically created
    assert project_dir.exists()
    assert (project_dir / "src" / "app.py").exists()
    assert (project_dir / ".git").exists()

    # 2. Persisted JSON file physically exists on disk
    persisted_file = tmp_path / "missions" / f"{mission_id}.json"
    assert persisted_file.exists()

    # 3. History listing includes Build-New mission with canonical BUILD_NEW mode
    summaries = service.list_missions()
    assert len(summaries) >= 1
    bn_summary = next((s for s in summaries if s.mission_id == mission_id), None)
    assert bn_summary is not None
    assert bn_summary.mode == "BUILD_NEW"
    assert bn_summary.title.startswith("Build New: kv-store")
    assert bn_summary.repository_path == str(project_dir)
    assert bn_summary.status in ("created", "running", "completed")

    # 4. Detail retrieval returns full mission with mode, spec, and criteria
    detail = service.get_mission(mission_id)
    assert detail is not None
    assert detail.mission_id == mission_id
    assert detail.mode == "BUILD_NEW"
    assert detail.spec_text == spec
    assert detail.acceptance_criteria == criteria
    assert detail.repository_source is not None
    assert detail.repository_source["path"] == str(project_dir)


def test_coexistence_of_three_modes(tmp_path: Path):
    """Verify BUILD_NEW, DEMO, and EXISTING_REPOSITORY coexist without overwriting."""
    repo = MissionRepository(storage_dir=tmp_path / "missions")
    stub_llm = StateAwareStubLLM()
    service = MissionService(repository=repo, llm=stub_llm)

    # 1. Create a dummy existing repository
    existing_dir = tmp_path / "existing_repo"
    existing_dir.mkdir()
    (existing_dir / "main.py").write_text("print('hello')", encoding="utf-8")
    git_repo = Repo.init(str(existing_dir))
    git_repo.index.add(["main.py"])
    git_repo.index.commit("initial")

    # Existing Repository mission
    req_existing = MissionCreateRequest(
        title="Existing Repo: Refactor Auth",
        mode="EXISTING_REPOSITORY",
        repository_source=RepositorySourceSchema(type="local_path", path=str(existing_dir)),
        acceptance_criteria=["Refactor auth code"],
    )
    m_existing = service.create_mission(req_existing)

    # Demo mission
    demo_dir = tmp_path / "demo_repo"
    demo_dir.mkdir()
    (demo_dir / "app.py").write_text("print('demo')", encoding="utf-8")
    git_demo = Repo.init(str(demo_dir))
    git_demo.index.add(["app.py"])
    git_demo.index.commit("demo initial")

    req_demo = MissionCreateRequest(
        title="Demo: Health Metadata (EASY)",
        mode="DEMO",
        spec_text="Extend health endpoint",
        acceptance_criteria=["Return metadata"],
        repository_source=RepositorySourceSchema(type="local_path", path=str(demo_dir)),
        config_overrides={"demo": True, "task_id": "demo-01"},
    )
    m_demo = service.create_mission(req_demo)

    # Build New mission
    build_svc = BuildNewService(mission_service=service)
    bn_id, _bn_path = build_svc.launch_build_new(
        description="Build a microservice for metrics aggregation",
        project_name="metrics-agg",
        criteria=["Aggregates metrics"],
        provider="stub",
    )

    # Verify all 3 exist in storage
    assert (tmp_path / "missions" / f"{m_existing.mission_id}.json").exists()
    assert (tmp_path / "missions" / f"{m_demo.mission_id}.json").exists()
    assert (tmp_path / "missions" / f"{bn_id}.json").exists()

    # Verify history returns all 3 distinct modes
    history = service.list_missions()
    assert len(history) == 3

    modes = {h.mission_id: h.mode for h in history}
    assert modes[m_existing.mission_id] == "EXISTING_REPOSITORY"
    assert modes[m_demo.mission_id] == "DEMO"
    assert modes[bn_id] == "BUILD_NEW"


def test_persistence_survival_across_restart(tmp_path: Path):
    """Verify that persisted mission records survive complete application restart."""
    missions_dir = tmp_path / "missions"

    # Step 1: Create missions in initial session
    repo1 = MissionRepository(storage_dir=missions_dir)
    service1 = MissionService(repository=repo1, llm=StateAwareStubLLM())
    build_svc1 = BuildNewService(mission_service=service1)

    bn_id, bn_path = build_svc1.launch_build_new(
        description="Build a payment webhook listener",
        project_name="webhook-listener",
        criteria=["Validates signatures", "Stores events"],
        provider="stub",
    )

    # Step 2: Simulate restart by instantiating new repository and service
    del service1
    del repo1

    repo2 = MissionRepository(storage_dir=missions_dir)
    service2 = MissionService(repository=repo2, llm=StateAwareStubLLM())

    # Verify history still contains the Build-New mission
    history = service2.list_missions()
    assert any(m.mission_id == bn_id for m in history)

    bn_recovered = service2.get_mission(bn_id)
    assert bn_recovered is not None
    assert bn_recovered.mode == "BUILD_NEW"
    assert bn_recovered.title.startswith("Build New: webhook-listener")
    assert bn_recovered.spec_text == "Build a payment webhook listener"
    assert bn_recovered.acceptance_criteria == ["Validates signatures", "Stores events"]
    assert bn_recovered.repository_source["path"] == str(bn_path)


def test_api_missions_endpoint_renders_build_new(tmp_path: Path):
    """Verify FastAPI GET /api/v1/missions and GET /api/v1/missions/{id} return BUILD_NEW."""
    client = TestClient(app)
    repo = MissionRepository(storage_dir=tmp_path / "missions")
    service = MissionService(repository=repo, llm=StateAwareStubLLM())
    set_mission_service(service)

    build_svc = BuildNewService(mission_service=service)
    bn_id, bn_path = build_svc.launch_build_new(
        description="Build a rate limiting gateway service",
        project_name="rate-limiter",
        criteria=["Limits requests to 100/min"],
        provider="stub",
    )

    # GET /api/v1/missions
    res = client.get("/api/v1/missions")
    assert res.status_code == 200
    items = res.json()
    assert len(items) >= 1
    item = next((it for it in items if it["mission_id"] == bn_id), None)
    assert item is not None
    assert item["mode"] == "BUILD_NEW"
    assert item["repository_path"] == str(bn_path)

    # GET /api/v1/missions/{id}
    res_detail = client.get(f"/api/v1/missions/{bn_id}")
    assert res_detail.status_code == 200
    detail = res_detail.json()
    assert detail["mission_id"] == bn_id
    assert detail["mode"] == "BUILD_NEW"
    assert detail["spec_text"] == "Build a rate limiting gateway service"
    assert detail["repository_source"]["path"] == str(bn_path)
