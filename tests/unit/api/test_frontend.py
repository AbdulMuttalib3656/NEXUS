"""Unit tests for NEXUS Frontend Serving and static assets (Phase 9).

Verifies:
- GET / serves the real frontend index.html
- Static assets (/static/styles.css, /static/app.js) are accessible
- HTML contains all required product UI components (creation, active execution, timeline, evaluator, history)
- Empty states and indicators are present
"""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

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


def test_serve_frontend_index(client):
    """GET / must return HTTP 200 with HTML content."""
    res = client.get("/")
    assert res.status_code == 200
    assert "text/html" in res.headers.get("content-type", "")
    html = res.text

    # Core product branding and structure
    assert "NEXUS" in html
    assert "Autonomous Software Engineering Platform" in html

    # Product areas from Phase 9 spec
    assert "Create Autonomous Engineering Mission" in html
    assert "Lifecycle State Machine" in html
    assert "Execution Event Timeline" in html
    assert "Repository Changes (Git Diff)" in html
    assert "1. Repository Test Execution" in html
    assert "2. NEXUS Acceptance Verification" in html
    assert "3. Independent Evaluation" in html
    assert "Failures &amp; Diagnostics" in html or "Failures & Diagnostics" in html
    assert "Historical Engineering Missions" in html
    assert "Final Engineering Mission Report" in html
    assert "modal-artifact" in html
    assert "Project Artifact" in html


def test_serve_static_assets(client):
    """Static assets must be served with appropriate content types."""
    res_css = client.get("/static/styles.css")
    assert res_css.status_code == 200
    assert "text/css" in res_css.headers.get("content-type", "")
    assert "--bg-primary" in res_css.text

    res_js = client.get("/static/app.js")
    assert res_js.status_code == 200
    assert "renderMissionView" in res_js.text
    assert "renderTestResults" in res_js.text
    assert "renderVerification" in res_js.text
    assert "openArtifactModal" in res_js.text
    assert "_loadFileContent" in res_js.text
