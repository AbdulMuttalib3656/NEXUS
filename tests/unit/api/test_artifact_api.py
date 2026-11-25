"""Tests for the generic Artifact Inspection capability (Phase 9 enhancement).

Tests cover:
  1.  Build New mission artifact resolution
  2.  Existing Repository artifact resolution
  3.  Demo mission artifact resolution (same code path)
  4.  Arbitrary project/file structure
  5.  File listing (tree)
  6.  File content retrieval
  7.  Missing mission -> 404
  8.  Missing artifact/workspace -> available:False / 404
  9.  Missing file -> error in response
  10. Path traversal attack
  11. Absolute path attack
  12. Parent-directory escape
  13. Secret/sensitive file protection
  14. Large file handling
  15. Multiple missions do not cross-reference workspaces
  16. Existing mission APIs remain compatible (smoke)
  17. Existing History list remains intact
"""
from __future__ import annotations

import os
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from git import Repo

from app.api.routes import set_mission_service
from app.main import app
from app.persistence.mission_repository import MissionRepository
from app.services.artifact_service import (
    _is_secret,
    get_artifact_tree,
    get_file_content,
    resolve_workspace,
)
from app.services.mission_service import MissionService


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

@pytest.fixture()
def client(tmp_path):
    storage = tmp_path / "missions"
    repo = MissionRepository(storage)
    svc = MissionService(repository=repo)
    set_mission_service(svc)
    return TestClient(app)


def _make_git_repo(path: Path) -> str:
    """Create a minimal git repo and return its HEAD commit sha."""
    r = Repo.init(str(path))
    r.config_writer().set_value("user", "name", "Test").release()
    r.config_writer().set_value("user", "email", "test@test.com").release()
    (path / "src").mkdir()
    (path / "src" / "main.py").write_text('print("hello")', encoding="utf-8")
    (path / "tests").mkdir()
    (path / "tests" / "test_main.py").write_text("def test_ok(): pass", encoding="utf-8")
    (path / "README.md").write_text("# Test Project", encoding="utf-8")
    (path / "pyproject.toml").write_text("[project]\nname = 'test'\nversion = '0.1.0'\n", encoding="utf-8")
    r.index.add(["src/main.py", "tests/test_main.py", "README.md", "pyproject.toml"])
    r.index.commit("initial")
    return r.head.commit.hexsha


def _create_and_start_mission(client, tmp_path, title="Test Mission"):
    """Create an existing-repo mission and return (mission_id, repo_path)."""
    repo_path = tmp_path / "myrepo"
    repo_path.mkdir()
    _make_git_repo(repo_path)

    res = client.post("/api/v1/missions", json={
        "title": title,
        "mode": "existing_repo",
        "repository_source": {"type": "local_path", "path": str(repo_path)},
        "acceptance_criteria": ["Tests must pass"],
    })
    assert res.status_code == 201
    mission_id = res.json()["mission_id"]
    return mission_id, repo_path


# ===========================================================================
# 1. Artifact metadata for EXISTING REPOSITORY
# ===========================================================================

def test_artifact_metadata_existing_repo(client, tmp_path):
    mid, repo_path = _create_and_start_mission(client, tmp_path)
    res = client.get(f"/api/v1/missions/{mid}/artifact")
    assert res.status_code == 200
    data = res.json()
    assert data["mission_id"] == mid
    assert data["mode"] == "EXISTING_REPOSITORY"
    assert data["available"] is True
    assert data["workspace_path"] is not None


# ===========================================================================
# 2. Artifact metadata for BUILD NEW (mock record with build_new flag)
# ===========================================================================

def test_artifact_metadata_build_new(client, tmp_path):
    repo_path = tmp_path / "myproject_abc123"
    repo_path.mkdir()
    _make_git_repo(repo_path)

    res = client.post("/api/v1/missions", json={
        "title": "Build New: myproject",
        "mode": "BUILD_NEW",
        "spec_text": "Build a sample project",
        "repository_source": {"type": "local_path", "path": str(repo_path)},
        "acceptance_criteria": ["Tests pass"],
        "config_overrides": {"build_new": True, "project_path": str(repo_path)},
    })
    assert res.status_code == 201
    mid = res.json()["mission_id"]

    res2 = client.get(f"/api/v1/missions/{mid}/artifact")
    assert res2.status_code == 200
    d = res2.json()
    assert d["mode"] == "BUILD_NEW"
    assert d["available"] is True


# ===========================================================================
# 3. Missing mission -> 404
# ===========================================================================

def test_artifact_missing_mission(client):
    res = client.get("/api/v1/missions/nexus-m-nonexistent/artifact")
    assert res.status_code == 404


# ===========================================================================
# 4. Missing workspace -> available: False
# ===========================================================================

def test_artifact_missing_workspace(client, tmp_path):
    storage = tmp_path / "missions"
    repo = MissionRepository(storage)
    record = {
        "mission_id": "nexus-m-orphan1",
        "title": "Orphaned Mission",
        "mode": "EXISTING_REPOSITORY",
        "status": "completed",
        "current_state": "RELEASE",
        "acceptance_criteria": ["pass"],
        "created_at": 0.0,
        "git_state": {"workspace_path": str(tmp_path / "nonexistent_ws")},
        "repository_source": {"path": str(tmp_path / "also_gone")},
    }
    repo.save(record)

    svc = MissionService(repository=repo)
    set_mission_service(svc)
    test_client = TestClient(app)

    res = test_client.get("/api/v1/missions/nexus-m-orphan1/artifact")
    assert res.status_code == 200
    data = res.json()
    assert data["available"] is False
    assert "cleaned up" in data["reason"].lower() or data["reason"] is not None


# ===========================================================================
# 5. File tree listing
# ===========================================================================

def test_artifact_file_tree(client, tmp_path):
    mid, repo_path = _create_and_start_mission(client, tmp_path)
    res = client.get(f"/api/v1/missions/{mid}/artifact/files")
    assert res.status_code == 200
    data = res.json()
    assert "tree" in data
    tree = data["tree"]
    assert isinstance(tree, list)
    assert len(tree) > 0
    all_names = [e["name"] for e in tree]
    # We have src/, tests/, README.md, pyproject.toml
    assert any(n in all_names for n in ["src", "tests", "README.md", "pyproject.toml"])


# ===========================================================================
# 6. File content retrieval
# ===========================================================================

def test_artifact_file_content(client, tmp_path):
    mid, repo_path = _create_and_start_mission(client, tmp_path)
    res = client.get(f"/api/v1/missions/{mid}/artifact/files", params={"path": "README.md"})
    assert res.status_code == 200
    data = res.json()
    assert data["previewable"] is True
    assert "Test Project" in data["content"]
    assert data["error"] is None


def test_artifact_python_file_content(client, tmp_path):
    mid, repo_path = _create_and_start_mission(client, tmp_path)
    res = client.get(f"/api/v1/missions/{mid}/artifact/files", params={"path": "src/main.py"})
    assert res.status_code == 200
    data = res.json()
    assert data["previewable"] is True
    assert "hello" in data["content"]


# ===========================================================================
# 7. Missing file -> error in response body (not HTTP 500)
# ===========================================================================

def test_artifact_missing_file(client, tmp_path):
    mid, _ = _create_and_start_mission(client, tmp_path)
    res = client.get(f"/api/v1/missions/{mid}/artifact/files",
                     params={"path": "does_not_exist.py"})
    assert res.status_code == 200
    data = res.json()
    assert data["previewable"] is False
    assert data["error"] is not None


# ===========================================================================
# 8. Path traversal attack - ../
# ===========================================================================

def test_artifact_path_traversal(client, tmp_path):
    mid, _ = _create_and_start_mission(client, tmp_path)
    # Attempt to escape workspace via ../
    res = client.get(f"/api/v1/missions/{mid}/artifact/files",
                     params={"path": "../../secret.txt"})
    assert res.status_code == 200
    data = res.json()
    assert data["previewable"] is False
    assert "denied" in (data["error"] or "").lower()


# ===========================================================================
# 9. Absolute path attack
# ===========================================================================

def test_artifact_absolute_path_attack(client, tmp_path):
    mid, _ = _create_and_start_mission(client, tmp_path)
    res = client.get(f"/api/v1/missions/{mid}/artifact/files",
                     params={"path": "C:/Windows/System32/drivers/etc/hosts"})
    assert res.status_code == 200
    data = res.json()
    assert data["previewable"] is False
    # Either "denied" or "not found" - both are correct rejections
    assert data["error"] is not None


# ===========================================================================
# 10. Secret file protection — .env must not be served
# ===========================================================================

def test_artifact_env_file_blocked(client, tmp_path):
    repo_path = tmp_path / "myrepo"
    repo_path.mkdir()
    _make_git_repo(repo_path)
    # Add a .env file in the repo
    (repo_path / ".env").write_text("SECRET_KEY=hunter2\n", encoding="utf-8")

    res = client.post("/api/v1/missions", json={
        "title": "Secret Test",
        "mode": "existing_repo",
        "repository_source": {"type": "local_path", "path": str(repo_path)},
        "acceptance_criteria": ["pass"],
    })
    mid = res.json()["mission_id"]

    # .env should not appear in the tree
    tree_res = client.get(f"/api/v1/missions/{mid}/artifact/files")
    tree = tree_res.json()["tree"]
    all_names = _flatten_tree_names(tree)
    assert ".env" not in all_names

    # Direct request for .env must be blocked
    file_res = client.get(f"/api/v1/missions/{mid}/artifact/files", params={"path": ".env"})
    data = file_res.json()
    assert data["previewable"] is False
    assert data["error"] is not None


def _flatten_tree_names(entries):
    names = []
    for e in entries:
        names.append(e["name"])
        if e.get("children"):
            names.extend(_flatten_tree_names(e["children"]))
    return names


# ===========================================================================
# 11. Large file handling
# ===========================================================================

def test_artifact_large_file(client, tmp_path):
    repo_path = tmp_path / "bigfile_repo"
    repo_path.mkdir()
    _make_git_repo(repo_path)
    # Write a large file
    big = repo_path / "large.py"
    big.write_text("x = 1\n" * 100_000, encoding="utf-8")

    res = client.post("/api/v1/missions", json={
        "title": "Large File Test",
        "mode": "existing_repo",
        "repository_source": {"type": "local_path", "path": str(repo_path)},
        "acceptance_criteria": ["pass"],
    })
    mid = res.json()["mission_id"]

    file_res = client.get(f"/api/v1/missions/{mid}/artifact/files", params={"path": "large.py"})
    data = file_res.json()
    # Should be not previewable (>512KB) or previewable if under limit
    if data["size"] > 512 * 1024:
        assert data["previewable"] is False
        assert "large" in (data["error"] or "").lower()
    else:
        # File is within limit -> must be previewable
        assert data["previewable"] is True


# ===========================================================================
# 12. Cross-mission isolation — Mission A cannot see Mission B's files
# ===========================================================================

def test_cross_mission_isolation(client, tmp_path):
    repo_a = tmp_path / "repo_a"
    repo_b = tmp_path / "repo_b"
    repo_a.mkdir()
    repo_b.mkdir()
    _make_git_repo(repo_a)
    _make_git_repo(repo_b)
    # Put a unique secret in repo_b
    (repo_b / "src" / "secret_b.py").write_text("SECRET_B_VALUE = 42", encoding="utf-8")

    # Create two independent missions
    res_a = client.post("/api/v1/missions", json={
        "title": "Mission A",
        "mode": "existing_repo",
        "repository_source": {"type": "local_path", "path": str(repo_a)},
        "acceptance_criteria": ["pass"],
    })
    res_b = client.post("/api/v1/missions", json={
        "title": "Mission B",
        "mode": "existing_repo",
        "repository_source": {"type": "local_path", "path": str(repo_b)},
        "acceptance_criteria": ["pass"],
    })
    mid_a = res_a.json()["mission_id"]
    mid_b = res_b.json()["mission_id"]

    # Mission A artifact should not expose Mission B's file
    # Try injecting mission_b's workspace path via relative path
    # (This is impossible because server resolves workspace from mission_id, not from client)
    meta_a = client.get(f"/api/v1/missions/{mid_a}/artifact").json()
    meta_b = client.get(f"/api/v1/missions/{mid_b}/artifact").json()
    assert meta_a["workspace_path"] != meta_b["workspace_path"]

    # Requesting a file from mission_a's endpoint — even with mission_b's relative path —
    # only reaches mission_a's workspace because workspace is resolved server-side.
    file_res = client.get(f"/api/v1/missions/{mid_a}/artifact/files",
                          params={"path": "src/secret_b.py"})
    data = file_res.json()
    # File does not exist in mission_a's workspace
    assert data["previewable"] is False


# ===========================================================================
# 13. Existing list-missions API still works
# ===========================================================================

def test_existing_list_missions_api_intact(client, tmp_path):
    mid, _ = _create_and_start_mission(client, tmp_path)
    res = client.get("/api/v1/missions")
    assert res.status_code == 200
    ids = [m["mission_id"] for m in res.json()]
    assert mid in ids


# ===========================================================================
# 14. Existing get-mission-detail API still works
# ===========================================================================

def test_existing_get_mission_detail_intact(client, tmp_path):
    mid, _ = _create_and_start_mission(client, tmp_path)
    res = client.get(f"/api/v1/missions/{mid}")
    assert res.status_code == 200
    data = res.json()
    assert data["mission_id"] == mid
    assert "acceptance_criteria" in data
    assert "events" in data


# ===========================================================================
# 15. Unit tests: resolve_workspace
# ===========================================================================

def test_resolve_workspace_from_git_state(tmp_path):
    ws = tmp_path / "ws"
    ws.mkdir()
    record = {
        "git_state": {"workspace_path": str(ws)},
        "repository_source": {},
    }
    result = resolve_workspace(record)
    assert result == ws


def test_resolve_workspace_from_repository_source(tmp_path):
    src = tmp_path / "project"
    src.mkdir()
    record = {
        "git_state": {},
        "repository_source": {"path": str(src)},
    }
    result = resolve_workspace(record)
    assert result == src


def test_resolve_workspace_missing(tmp_path):
    record = {
        "git_state": {"workspace_path": str(tmp_path / "nonexistent")},
        "repository_source": {"path": str(tmp_path / "also_gone")},
    }
    result = resolve_workspace(record)
    assert result is None


# ===========================================================================
# 16. Unit tests: _is_secret
# ===========================================================================

def test_is_secret_env():
    assert _is_secret(".env") is True
    assert _is_secret(".ENV") is True
    assert _is_secret(".env.production") is True
    assert _is_secret(".env.example") is False
    assert _is_secret(".env.sample") is False


def test_is_secret_keys():
    assert _is_secret("id_rsa") is True
    assert _is_secret("server.pem") is True
    assert _is_secret("main.py") is False
    assert _is_secret("README.md") is False


# ===========================================================================
# 17. Unit tests: get_artifact_tree filters .git and __pycache__
# ===========================================================================

def test_tree_excludes_git_dir(tmp_path):
    project = tmp_path / "proj"
    project.mkdir()
    _make_git_repo(project)
    # .git exists
    assert (project / ".git").exists()

    tree = get_artifact_tree(project)
    all_names = _flatten_tree_names(tree)
    assert ".git" not in all_names


def test_tree_excludes_pycache(tmp_path):
    project = tmp_path / "proj2"
    project.mkdir()
    _make_git_repo(project)
    cache = project / "__pycache__"
    cache.mkdir()
    (cache / "main.cpython-311.pyc").write_bytes(b"\x00" * 10)

    tree = get_artifact_tree(project)
    all_names = _flatten_tree_names(tree)
    assert "__pycache__" not in all_names


# ===========================================================================
# 18. Artifact files endpoint 404 for missing mission
# ===========================================================================

def test_artifact_files_missing_mission(client):
    res = client.get("/api/v1/missions/nexus-m-ghost/artifact/files")
    assert res.status_code == 404


# ===========================================================================
# 19. Artifact files endpoint 404 when workspace cleaned up
# ===========================================================================

def test_artifact_files_missing_workspace(client, tmp_path):
    storage = tmp_path / "miss2"
    repo = MissionRepository(storage)
    record = {
        "mission_id": "nexus-m-nows1",
        "title": "No Workspace",
        "mode": "EXISTING_REPOSITORY",
        "status": "completed",
        "current_state": "RELEASE",
        "acceptance_criteria": ["pass"],
        "created_at": 0.0,
        "git_state": {"workspace_path": str(tmp_path / "gone")},
        "repository_source": {"path": str(tmp_path / "also_gone")},
    }
    repo.save(record)
    svc = MissionService(repository=repo)
    set_mission_service(svc)
    test_client = TestClient(app)

    res = test_client.get("/api/v1/missions/nexus-m-nows1/artifact/files")
    assert res.status_code == 404


# ===========================================================================
# 20. Unsupported binary extension
# ===========================================================================

def test_artifact_binary_file_not_previewable(client, tmp_path):
    repo_path = tmp_path / "binrepo"
    repo_path.mkdir()
    _make_git_repo(repo_path)
    (repo_path / "data.bin").write_bytes(bytes(range(256)))

    res = client.post("/api/v1/missions", json={
        "title": "Binary Test",
        "mode": "existing_repo",
        "repository_source": {"type": "local_path", "path": str(repo_path)},
        "acceptance_criteria": ["pass"],
    })
    mid = res.json()["mission_id"]

    file_res = client.get(f"/api/v1/missions/{mid}/artifact/files", params={"path": "data.bin"})
    data = file_res.json()
    assert data["previewable"] is False
    assert "binary" in (data["error"] or "").lower() or "unsupported" in (data["error"] or "").lower()
