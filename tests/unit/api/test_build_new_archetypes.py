"""Deep stress tests for Build New across diverse software project archetypes.

Tests:
1. TEST A — Small but complete: Task Management API
2. TEST B — Data-oriented application: Personal Finance & Expense Analytics Platform
3. TEST C — Multi-module application: Inventory & Order Management API
4. TEST D — Different pattern: Log & Analytics Processing Service
5. TEST E — Difficult multi-module requirement with validation & business rules
6. Artifact inspection verification for each archetype
7. Pytest execution directly on each generated project directory
"""

from __future__ import annotations

import subprocess
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.api.routes import set_mission_service
from app.benchmark.stub_llm import StateAwareStubLLM
from app.main import app
from app.services.artifact_service import get_artifact_tree, get_file_content, resolve_workspace
from app.services.build_new_service import BuildNewService
from app.services.mission_service import MissionService


@pytest.fixture(scope="module")
def client():
    stub = StateAwareStubLLM()
    service = MissionService(llm=stub)
    set_mission_service(service)
    return TestClient(app)


def _flatten_paths(nodes):
    paths = []
    for n in nodes:
        paths.append(n["path"])
        if "children" in n:
            paths.extend(_flatten_paths(n["children"]))
    return paths


def test_archetype_a_task_management(client):
    """Test A: Small but complete Task Management API."""
    payload = {
        "description": "Build a FastAPI task management API with users, tasks, CRUD endpoints, validation, health endpoint, automated tests, README, Docker support.",
        "project_name": "task-mgmt-api",
        "acceptance_criteria": [
            "Project contains working source code, tests, and configuration",
            "Health endpoint returns 200 OK",
            "All automated pytest unit tests pass",
        ],
    }
    res = client.post("/api/v1/build-new", json=payload)
    assert res.status_code == 200
    mission = res.json()
    mid = mission["mission_id"]

    project_path = Path(mission["repository_source"]["path"])
    assert project_path.exists()
    assert (project_path / "src" / "models.py").exists()
    assert (project_path / "src" / "tasks.py").exists()
    assert (project_path / "src" / "app.py").exists()
    assert (project_path / "tests" / "test_api.py").exists()
    assert (project_path / "Dockerfile").exists()
    assert (project_path / "README.md").exists()

    # Verify real tests pass in the generated project
    proc = subprocess.run(["pytest", str(project_path / "tests")], capture_output=True, text=True)
    assert proc.returncode == 0
    assert "passed" in proc.stdout

    # Verify Artifact Inspector sees it
    art_meta = client.get(f"/api/v1/missions/{mid}/artifact").json()
    assert art_meta["available"] is True
    assert art_meta["mode"] == "BUILD_NEW"

    tree = client.get(f"/api/v1/missions/{mid}/artifact/files").json()["tree"]
    file_paths = _flatten_paths(tree)
    assert any("tasks.py" in p or "app.py" in p for p in file_paths)


def test_archetype_b_expense_analytics(client):
    """Test B: Data-oriented Personal Finance & Expense Analytics Platform."""
    payload = {
        "description": "Build a personal finance and expense analytics API with users, categories, transactions, monthly summaries, budget alerts, and spending trends.",
        "project_name": "expense-analytics-service",
        "acceptance_criteria": [
            "Project contains working source code, tests, and configuration",
            "Monthly summary and spending trends endpoints work",
            "All automated pytest unit tests pass",
        ],
    }
    res = client.post("/api/v1/build-new", json=payload)
    assert res.status_code == 200
    mission = res.json()
    mid = mission["mission_id"]

    project_path = Path(mission["repository_source"]["path"])
    assert (project_path / "src" / "models.py").exists()
    assert (project_path / "src" / "analytics.py").exists()
    assert (project_path / "src" / "transactions.py").exists()
    assert (project_path / "src" / "app.py").exists()
    assert (project_path / "tests" / "test_api.py").exists()
    assert (project_path / "tests" / "test_analytics.py").exists()

    # Verify real tests pass
    proc = subprocess.run(["pytest", str(project_path / "tests")], capture_output=True, text=True)
    assert proc.returncode == 0
    assert "passed" in proc.stdout

    # Verify Artifact Inspector file retrieval
    code = client.get(f"/api/v1/missions/{mid}/artifact/files?path=src/analytics.py").json()
    assert code["previewable"] is True
    assert "compute_monthly_summary" in code["content"]


def test_archetype_c_inventory_orders(client):
    """Test C: Multi-module Inventory & Order Management API."""
    payload = {
        "description": "Build an inventory and order management system with products, inventory reservation, order lifecycle, cancellations, and sales reporting.",
        "project_name": "inventory-orders-api",
        "acceptance_criteria": [
            "Stock reservation and replenishment operate correctly",
            "Order cancellation automatically restores inventory",
            "All automated pytest unit tests pass",
        ],
    }
    res = client.post("/api/v1/build-new", json=payload)
    assert res.status_code == 200
    mission = res.json()
    mid = mission["mission_id"]

    project_path = Path(mission["repository_source"]["path"])
    assert (project_path / "src" / "models.py").exists()
    assert (project_path / "src" / "inventory.py").exists()
    assert (project_path / "src" / "orders.py").exists()
    assert (project_path / "src" / "app.py").exists()
    assert (project_path / "tests" / "test_inventory.py").exists()
    assert (project_path / "tests" / "test_api.py").exists()

    # Verify real tests pass
    proc = subprocess.run(["pytest", str(project_path / "tests")], capture_output=True, text=True)
    assert proc.returncode == 0
    assert "passed" in proc.stdout

    # Verify Artifact Inspector file retrieval
    code = client.get(f"/api/v1/missions/{mid}/artifact/files?path=src/inventory.py").json()
    assert code["previewable"] is True
    assert "check_and_reserve" in code["content"]


def test_archetype_d_log_processing(client):
    """Test D: Event & Log Analytics Processing Service."""
    payload = {
        "description": "Build a log and event analytics ingestion pipeline with log parsing, severity filtering, error rate metrics, and summary aggregation.",
        "project_name": "log-analytics-pipeline",
        "acceptance_criteria": [
            "Batch ingestion processes log records",
            "Metrics summary calculates error rates",
            "All automated pytest unit tests pass",
        ],
    }
    res = client.post("/api/v1/build-new", json=payload)
    assert res.status_code == 200
    mission = res.json()
    mid = mission["mission_id"]

    project_path = Path(mission["repository_source"]["path"])
    assert (project_path / "src" / "models.py").exists()
    assert (project_path / "src" / "parser.py").exists()
    assert (project_path / "src" / "app.py").exists()
    assert (project_path / "tests" / "test_api.py").exists()

    # Verify real tests pass
    proc = subprocess.run(["pytest", str(project_path / "tests")], capture_output=True, text=True)
    assert proc.returncode == 0
    assert "passed" in proc.stdout

    # Verify Artifact Inspector file retrieval
    code = client.get(f"/api/v1/missions/{mid}/artifact/files?path=src/parser.py").json()
    assert code["previewable"] is True
    assert "parse_record" in code["content"]


def test_archetype_e_deliberately_difficult(client):
    """Test E: Multi-module complex requirement with business rules."""
    payload = {
        "description": "Build an e-commerce warehouse fulfillment platform with product inventory tracking, atomic customer order reservations, cancellation recovery, and sales summaries.",
        "project_name": "warehouse-fulfillment-hub",
        "acceptance_criteria": [
            "Multi-module architecture with distinct inventory, order, and reporting subsystems",
            "Business logic enforces non-negative stock and atomic reservation",
            "All automated tests pass",
        ],
    }
    res = client.post("/api/v1/build-new", json=payload)
    assert res.status_code == 200
    mission = res.json()
    mid = mission["mission_id"]

    project_path = Path(mission["repository_source"]["path"])
    assert (project_path / "src" / "models.py").exists()
    assert (project_path / "src" / "inventory.py").exists()
    assert (project_path / "src" / "orders.py").exists()
    assert (project_path / "tests" / "test_inventory.py").exists()

    # Verify real tests pass
    proc = subprocess.run(["pytest", str(project_path / "tests")], capture_output=True, text=True)
    assert proc.returncode == 0
    assert "passed" in proc.stdout
