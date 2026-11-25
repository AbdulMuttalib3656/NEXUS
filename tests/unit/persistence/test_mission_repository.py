"""Unit tests for MissionRepository in app.persistence."""

from app.persistence.mission_repository import MissionRepository


def test_mission_repository_crud(tmp_path):
    storage_dir = tmp_path / "missions"
    repo = MissionRepository(storage_dir)

    # Initially empty
    assert repo.list_all() == []
    assert repo.get("m-nonexistent") is None

    # Save
    record1 = {
        "mission_id": "m-001",
        "title": "First Mission",
        "status": "created",
        "current_state": "PLAN",
        "created_at": 1000.0,
    }
    repo.save(record1)

    # Get
    retrieved = repo.get("m-001")
    assert retrieved is not None
    assert retrieved["mission_id"] == "m-001"
    assert retrieved["title"] == "First Mission"

    # Save second
    record2 = {
        "mission_id": "m-002",
        "title": "Second Mission",
        "status": "running",
        "current_state": "IMPLEMENT",
        "created_at": 2000.0,
    }
    repo.save(record2)

    # List all (sorted newest first)
    all_recs = repo.list_all()
    assert len(all_recs) == 2
    assert all_recs[0]["mission_id"] == "m-002"
    assert all_recs[1]["mission_id"] == "m-001"

    # Delete
    assert repo.delete("m-001") is True
    assert repo.get("m-001") is None
    assert len(repo.list_all()) == 1
    assert repo.delete("m-001") is False
