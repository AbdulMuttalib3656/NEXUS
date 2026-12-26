"""Tests for DemoService cross-platform relative_path and commit fallback."""

from __future__ import annotations

import shutil
from pathlib import Path

from git import Repo

from app.persistence.mission_repository import MissionRepository
from app.services import demo_service as demo_mod
from app.services.demo_service import DemoService
from app.services.mission_service import MissionService


def test_demo_service_falls_back_to_relative_path_and_canonical_commit(
    tmp_path: Path, monkeypatch
) -> None:
    """When repo_meta['path'] does not exist (e.g. Windows path in Linux container),
    DemoService should resolve ROOT / relative_path and fallback to canonical_base_commit.
    """
    fake_root = tmp_path / "app_root"
    repo_dir = fake_root / "demo" / "repositories" / "sample-repo"
    repo_dir.mkdir(parents=True)
    (repo_dir / "README.md").write_text("hello\n", encoding="utf-8")

    r = Repo.init(repo_dir)
    r.config_writer().set_value("user", "name", "Test").release()
    r.config_writer().set_value("user", "email", "test@example.com").release()
    r.index.add(["README.md"])
    sha = r.index.commit("init").hexsha

    monkeypatch.setattr(demo_mod, "ROOT", fake_root)
    monkeypatch.setattr(
        demo_mod,
        "get_demo_task",
        lambda task_id: {
            "task_id": task_id,
            "title": "Sample Task",
            "difficulty": "EASY",
            "repository": "sample-repo",
            "repository_base_commit": "0" * 40,  # stale SHA from another build
            "description": "Test description",
            "acceptance_criteria": ["Criterion 1"],
        },
    )
    monkeypatch.setattr(
        demo_mod,
        "get_demo_repository",
        lambda name: {
            "name": name,
            "path": r"C:\nonexistent\windows\path\sample-repo",
            "relative_path": "demo/repositories/sample-repo",
            "canonical_base_commit": sha,
        },
    )
    monkeypatch.setattr(demo_mod, "get_task_implementation", lambda task_id: {})

    svc = MissionService(repository=MissionRepository(storage_dir=tmp_path / "missions"))
    ds = DemoService(mission_service=svc)

    mission_id, ws_dir = ds.launch_demo_mission("demo-01")
    try:
        assert mission_id
        assert ws_dir.exists()
        assert (ws_dir / "README.md").read_text(encoding="utf-8") == "hello\n"
        assert Repo(ws_dir).head.commit.hexsha == sha
    finally:
        shutil.rmtree(ws_dir, ignore_errors=True)
