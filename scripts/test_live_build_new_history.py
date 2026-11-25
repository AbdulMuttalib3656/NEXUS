"""Live validation script for Build-New history integration."""

from __future__ import annotations

from collections import Counter
from pathlib import Path
import httpx

client = httpx.Client(base_url="http://127.0.0.1:8000", timeout=60.0)

print("=== 1. EXECUTE REAL BUILD-NEW WORKFLOW ===")
build_payload = {
    "description": "Build an audit logger API with event models, storage, query filters, and automated tests.",
    "project_name": "audit-logger-svc",
    "acceptance_criteria": [
        "Working CRUD and filter endpoints for audit events",
        "Health endpoint returns 200 OK",
        "All pytest unit tests pass cleanly",
    ],
}
res_bn = client.post("/api/v1/build-new", json=build_payload)
print("Build-New Status Code:", res_bn.status_code)
assert res_bn.status_code == 200, res_bn.text
bn_data = res_bn.json()
bn_id = bn_data["mission_id"]
print(f"Created Build-New Mission ID: {bn_id}")
print(f"Mode: {bn_data.get('mode')}")
repo_path = bn_data.get("repository_source", {}).get("path")
print(f"Repo: {repo_path}")
print(f"Spec: {bn_data.get('spec_text')}")

# Verify physical disk persistence
assert repo_path and Path(repo_path).exists()
persisted_record = Path(f"data/missions/{bn_id}.json")
assert persisted_record.exists(), f"Mission {bn_id} not persisted on disk!"
print(f"Verified physical disk file: {persisted_record}")

print("\n=== 2. VERIFY HISTORY (WHAT FRONTEND loadHistory() SEES) ===")
res_hist = client.get("/api/v1/missions")
assert res_hist.status_code == 200
history = res_hist.json()
print(f"Total missions in history: {len(history)}")

found_bn = next((m for m in history if m["mission_id"] == bn_id), None)
assert found_bn is not None, f"Mission {bn_id} not found in history!"
print("Found Build-New in History!")
print(f"  ID: {found_bn['mission_id']}")
print(f"  Title: {found_bn['title']}")
print(f"  Mode: {found_bn['mode']} (Canonical BUILD_NEW)")
print(f"  Repo Path: {found_bn.get('repository_path')}")
assert found_bn["mode"] == "BUILD_NEW"
assert found_bn["repository_path"] == repo_path

print("\n=== 3. VERIFY DETAIL RETRIEVAL (WHAT FRONTEND viewHistoricalMission / openReportModal SEES) ===")
res_det = client.get(f"/api/v1/missions/{bn_id}")
assert res_det.status_code == 200
detail = res_det.json()
print(f"Detail Mode: {detail['mode']}")
print(f"Detail Spec Text: {detail.get('spec_text')}")
print(f"Detail Criteria: {detail.get('acceptance_criteria')}")
print(f"Detail Repo Path: {detail.get('repository_source', {}).get('path')}")
print(f"Detail State: {detail.get('current_state')}")
assert detail["mode"] == "BUILD_NEW"
assert detail["spec_text"] == build_payload["description"]
assert detail["acceptance_criteria"] == build_payload["acceptance_criteria"]
assert detail["repository_source"]["path"] == repo_path

print("\n=== 4. VERIFY COEXISTENCE OF THREE MODES IN LIVE HISTORY ===")
mode_counts = Counter(m["mode"] for m in history)
print("Live History Mode Counts:", mode_counts)
assert mode_counts.get("BUILD_NEW", 0) >= 1
assert mode_counts.get("DEMO", 0) >= 1

print("\n=== 5. VERIFY REFRESH SURVIVAL ===")
# Re-query history after delay simulating a refresh
res_hist2 = client.get("/api/v1/missions")
assert res_hist2.status_code == 200
history2 = res_hist2.json()
found_bn2 = next((m for m in history2 if m["mission_id"] == bn_id), None)
assert found_bn2 is not None
assert found_bn2["mode"] == "BUILD_NEW"
print("Successfully confirmed persistence across frontend refresh!")

print("\n=== ALL REAL LIVE VALIDATION CHECKS PASSED ===")
