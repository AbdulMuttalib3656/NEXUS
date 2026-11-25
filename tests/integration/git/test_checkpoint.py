"""Integration tests for Git checkpoint and rollback lifecycle."""

from pathlib import Path

import pytest
from git import Repo

from app.git.checkpoint import (
    CheckpointError,
    checkpoint_tag_name,
    create_checkpoint,
    mission_branch_name,
    verify_checkpoint_exists,
)
from app.git.rollback import RollbackError, restore_checkpoint


def test_checkpoint_and_rollback_full_cycle(tmp_path: Path):
    repo = Repo.init(tmp_path)
    repo_path = str(tmp_path)

    # 1. Initial state on original branch
    (tmp_path / "base.txt").write_text("v1.0\n")
    repo.git.add("-A")
    initial_commit = repo.index.commit("initial baseline")
    starting_sha = initial_commit.hexsha
    original_branch = repo.active_branch.name

    # 2. Create checkpoint for mission
    mission_id = "test-mission-42"
    cp_res = create_checkpoint(repo_path, mission_id)

    assert cp_res.mission_id == mission_id
    assert cp_res.starting_sha == starting_sha
    assert cp_res.original_branch == original_branch
    assert cp_res.mission_branch == mission_branch_name(mission_id)
    assert cp_res.checkpoint_tag == checkpoint_tag_name(mission_id)

    # Verify we are on the mission branch
    assert repo.active_branch.name == mission_branch_name(mission_id)
    assert verify_checkpoint_exists(repo_path, mission_id) is True

    # 3. Perform work on mission branch (modify files, commit)
    (tmp_path / "feature.txt").write_text("work in progress\n")
    (tmp_path / "base.txt").write_text("v1.0 modified\n")
    repo.git.add("-A")
    mission_commit = repo.index.commit("feat: mission progress")
    assert mission_commit.hexsha != starting_sha
    assert repo.head.commit.hexsha == mission_commit.hexsha

    # 4. Rollback to checkpoint
    rb_res = restore_checkpoint(repo_path, mission_id)
    assert rb_res.mission_id == mission_id
    assert rb_res.restored_sha == starting_sha
    assert rb_res.mission_branch == mission_branch_name(mission_id)

    # Verify mission branch HEAD is restored to starting_sha
    assert repo.head.commit.hexsha == starting_sha
    assert not (tmp_path / "feature.txt").exists()
    assert (tmp_path / "base.txt").read_text() == "v1.0\n"

    # Verify original branch still exists and is untouched
    orig_branch_ref = repo.heads[original_branch]
    assert orig_branch_ref.commit.hexsha == starting_sha


def test_checkpoint_refused_on_dirty_working_tree(tmp_path: Path):
    repo = Repo.init(tmp_path)
    repo_path = str(tmp_path)

    # Initial commit
    (tmp_path / "file.txt").write_text("clean\n")
    repo.git.add("-A")
    repo.index.commit("init")

    # Dirty change
    (tmp_path / "untracked.txt").write_text("uncommitted\n")

    with pytest.raises(CheckpointError) as excinfo:
        create_checkpoint(repo_path, "dirty-mission")
    assert "Working tree is not clean" in str(excinfo.value)


def test_rollback_fails_without_checkpoint(tmp_path: Path):
    repo = Repo.init(tmp_path)
    (tmp_path / "file.txt").write_text("clean\n")
    repo.git.add("-A")
    repo.index.commit("init")

    with pytest.raises(RollbackError) as excinfo:
        restore_checkpoint(str(tmp_path), "nonexistent-mission")
    assert "Checkpoint tag does not exist" in str(excinfo.value)
