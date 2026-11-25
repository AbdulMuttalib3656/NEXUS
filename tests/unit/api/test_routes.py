"""Unit tests for FastAPI endpoints in app.api.routes."""

import pytest
from fastapi.testclient import TestClient
from git import Repo

from app.api.routes import set_mission_service
from app.main import app
from app.persistence.mission_repository import MissionRepository
from app.services.mission_service import MissionService


@pytest.fixture
def client(tmp_path):
    storage_dir = tmp_path / "test_missions"
    repo = MissionRepository(storage_dir)
    service = MissionService(repository=repo)
    set_mission_service(service)
    return TestClient(app)


def test_health_endpoints(client):
    res = client.get("/api/v1/health")
    assert res.status_code == 200
    data = res.json()
    assert data["status"] == "ok"
    assert data["version"] == "0.1.0"

    res_ready = client.get("/api/v1/health/ready")
    assert res_ready.status_code == 200
    data_ready = res_ready.json()
    assert "docker_available" in data_ready


def test_validate_repository_endpoint(client, tmp_path):
    # Invalid directory
    res = client.post("/api/v1/validate-repository", json={"path": str(tmp_path / "nonexistent")})
    assert res.status_code == 200
    assert res.json()["valid"] is False

    # Directory exists but not a git repo
    normal_dir = tmp_path / "not_git"
    normal_dir.mkdir()
    res = client.post("/api/v1/validate-repository", json={"path": str(normal_dir)})
    assert res.status_code == 200
    assert res.json()["valid"] is False
    assert "Not a git repository" in res.json()["error"]

    # Valid git repo
    git_dir = tmp_path / "valid_git"
    git_dir.mkdir()
    repo = Repo.init(git_dir)
    readme = git_dir / "README.md"
    readme.write_text("test")
    repo.index.add(["README.md"])
    repo.index.commit("init")

    res = client.post("/api/v1/validate-repository", json={"path": str(git_dir)})
    assert res.status_code == 200
    data = res.json()
    assert data["valid"] is True
    assert data["is_git"] is True
    assert data["is_clean"] is True
    assert data["head_commit"] is not None


def test_mission_lifecycle_api(client, tmp_path):
    git_dir = tmp_path / "test_repo"
    git_dir.mkdir()
    repo = Repo.init(git_dir)
    (git_dir / "app.py").write_text("# initial")
    repo.index.add(["app.py"])
    repo.index.commit("initial commit")

    # 1. Validation error: missing acceptance criteria
    bad_req = {
        "title": "Test Mission",
        "mode": "existing_repo",
        "repository_source": {"type": "local_path", "path": str(git_dir)},
        "acceptance_criteria": [],
    }
    res = client.post("/api/v1/missions", json=bad_req)
    assert res.status_code == 422 or res.status_code == 400

    # 2. Valid creation
    create_req = {
        "title": "Add feature X",
        "mode": "existing_repo",
        "repository_source": {"type": "local_path", "path": str(git_dir)},
        "acceptance_criteria": ["Feature X must be added", "Tests must pass"],
    }
    res = client.post("/api/v1/missions", json=create_req)
    assert res.status_code == 201
    mission = res.json()
    mission_id = mission["mission_id"]
    assert mission["title"] == "Add feature X"
    assert mission["current_state"] == "PLAN"
    assert mission["status"] == "created"

    # 3. List missions
    res_list = client.get("/api/v1/missions")
    assert res_list.status_code == 200
    items = res_list.json()
    assert len(items) == 1
    assert items[0]["mission_id"] == mission_id

    # 4. Get mission detail
    res_get = client.get(f"/api/v1/missions/{mission_id}")
    assert res_get.status_code == 200
    assert res_get.json()["mission_id"] == mission_id

    # 5. Cancel mission
    res_cancel = client.post(f"/api/v1/missions/{mission_id}/cancel")
    assert res_cancel.status_code == 200
    assert res_cancel.json()["status"] == "cancelled"
    assert res_cancel.json()["current_state"] == "CANCELLED"

    # 6. Delete mission
    res_del = client.delete(f"/api/v1/missions/{mission_id}")
    assert res_del.status_code == 204

    # 7. Verify 404
    res_404 = client.get(f"/api/v1/missions/{mission_id}")
    assert res_404.status_code == 404


def test_stale_running_missions_marked_interrupted(tmp_path):
    from app.persistence.mission_repository import MissionRepository

    repo = MissionRepository(tmp_path)
    repo.save({"mission_id": "m-1", "status": "running", "current_state": "TEST"})
    repo.save({"mission_id": "m-2", "status": "completed", "current_state": "RELEASE"})
    assert repo.mark_interrupted() == 1
    assert repo.get("m-1")["status"] == "interrupted"
    assert repo.get("m-1")["current_state"] == "TEST"
    assert repo.get("m-2")["status"] == "completed"
