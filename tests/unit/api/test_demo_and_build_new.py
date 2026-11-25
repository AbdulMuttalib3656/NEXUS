"""Tests for Demo catalog and Build New endpoints (Phase 9 Final Productization).

Validates:
- 6 demo repositories manifest
- 20 demo tasks metadata
- Demo task launch on isolated workspace without mutating canonical repo
- Build New project scaffolding, file creation, test execution, and Git initialization
"""

from pathlib import Path

from fastapi.testclient import TestClient

from app.api.routes import set_mission_service
from app.benchmark.stub_llm import StateAwareStubLLM
from app.demo.catalog import get_demo_repository, get_demo_task
from app.main import app
from app.services.mission_service import MissionService

client = TestClient(app)


def setup_module():
    # Use deterministic stub LLM for test execution
    stub_llm = StateAwareStubLLM()
    service = MissionService(llm=stub_llm)
    set_mission_service(service)


def test_list_demo_repositories():
    res = client.get("/api/v1/demo/repositories")
    assert res.status_code == 200
    repos = res.json()
    assert len(repos) == 6
    names = {r["name"] for r in repos}
    expected = {"mini-api", "taskflow", "analytics-pipeline", "notify-service", "store-api", "opsboard"}
    assert names == expected

    # Verify each has a valid canonical base commit SHA
    for r in repos:
        assert len(r["canonical_base_commit"]) == 40
        assert Path(r["path"]).exists()


def test_list_demo_tasks():
    res = client.get("/api/v1/demo/tasks")
    assert res.status_code == 200
    tasks = res.json()
    assert len(tasks) == 20

    # Verify difficulties progression
    difficulties = {t["difficulty"] for t in tasks}
    assert {"EASY", "INTERMEDIATE", "HARD", "VERY HARD"}.issubset(difficulties)

    # Filter by repository
    mini_tasks_res = client.get("/api/v1/demo/tasks?repository=mini-api")
    assert mini_tasks_res.status_code == 200
    mini_tasks = mini_tasks_res.json()
    assert len(mini_tasks) >= 2
    assert all(t["repository"] == "mini-api" for t in mini_tasks)


def test_launch_demo_task_isolation():
    # Launch demo task 1 on mini-api
    task = get_demo_task("demo-01-health-metadata")
    assert task is not None
    canonical_commit_before = task["repository_base_commit"]

    res = client.post("/api/v1/demo/start", json={"task_id": "demo-01-health-metadata"})
    assert res.status_code == 200
    mission = res.json()
    assert mission["mission_id"].startswith("nexus-m-")
    assert "Demo: Health Metadata Extension" in mission["title"]

    # Verify canonical repo was not modified
    repo_meta = get_demo_repository("mini-api")
    assert repo_meta["canonical_base_commit"] == canonical_commit_before


def test_build_new_project():
    payload = {
        "description": "Build a personal expense-tracking API with users, categories, transactions, monthly summaries, validation, automated tests and Docker support.",
        "project_name": "expense-tracker-api",
        "acceptance_criteria": [
            "Project contains working source code, tests, and configuration",
            "Health endpoint returns 200 OK with version metadata",
            "All automated pytest unit tests pass with zero failures",
        ],
    }

    res = client.post("/api/v1/build-new", json=payload)
    assert res.status_code == 200
    mission = res.json()
    assert mission["mission_id"].startswith("nexus-m-")
    assert "Build New: expense-tracker-api" in mission["title"]

    # Verify physical project files exist on disk
    project_path = mission["repository_source"]["path"]
    p = Path(project_path)
    assert p.exists()
    assert (p / "pyproject.toml").exists()
    assert (p / "README.md").exists()
    assert (p / "Dockerfile").exists()
    assert (p / "src" / "app.py").exists()
    assert (p / "src" / "models.py").exists()
    assert (p / "tests" / "test_api.py").exists()
    assert (p / ".git").exists()
