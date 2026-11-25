"""Generate the machine-readable task catalog for all 20 canonical NEXUS Demo Tasks.

Progression:
- Tasks 01–04: EASY
- Tasks 05–10: INTERMEDIATE
- Tasks 11–16: HARD
- Tasks 17–20: VERY HARD

Saves metadata to demo/catalog/tasks.json.
"""

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CATALOG_DIR = ROOT / "demo" / "catalog"
REPOS_FILE = CATALOG_DIR / "repositories.json"


def generate_tasks():
    with open(REPOS_FILE, "r", encoding="utf-8") as f:
        repos_manifest = json.load(f)

    def get_commit(repo_name: str) -> str:
        return repos_manifest[repo_name]["canonical_base_commit"]

    tasks = [
        # ----------------------------------------------------------------------
        # EASY (Tasks 01 - 04)
        # ----------------------------------------------------------------------
        {
            "task_id": "demo-01-health-metadata",
            "title": "Health Metadata Extension",
            "difficulty": "EASY",
            "repository": "mini-api",
            "repository_base_commit": get_commit("mini-api"),
            "description": "Extend the /health endpoint to return system status ('healthy'), API version ('1.0.0'), and uptime status.",
            "acceptance_criteria": [
                "GET /health returns HTTP 200 with JSON payload containing 'status' and 'version'",
                "Returned version equals '1.0.0'",
                "Existing health checks continue to pass",
                "Unit tests in tests/test_api.py verify the extended fields",
            ],
            "test_command": "pytest tests/test_api.py",
            "expected_capabilities": ["PLAN", "IMPLEMENT", "TEST", "VERIFY"],
            "expected_complexity": "Low: Single file change in src/app.py and tests/test_api.py",
            "recovery_expected": False,
            "reset_procedure": f"git clean -fdx && git checkout {get_commit('mini-api')}",
        },
        {
            "task_id": "demo-02-filtering",
            "title": "Item Category Filtering",
            "difficulty": "EASY",
            "repository": "mini-api",
            "repository_base_commit": get_commit("mini-api"),
            "description": "Add optional query parameter 'category' to the GET /items endpoint to allow clients to filter items.",
            "acceptance_criteria": [
                "GET /items without query parameters returns all items as before",
                "GET /items?category=tools returns only items in the 'tools' category",
                "GET /items?category=nonexistent returns an empty list",
                "All existing and new tests pass",
            ],
            "test_command": "pytest tests/test_api.py",
            "expected_capabilities": ["PLAN", "IMPLEMENT", "TEST", "VERIFY"],
            "expected_complexity": "Low: Query parameter validation and filtering in collection handler",
            "recovery_expected": False,
            "reset_procedure": f"git clean -fdx && git checkout {get_commit('mini-api')}",
        },
        {
            "task_id": "demo-03-task-priority",
            "title": "Task Priority Field & Validation",
            "difficulty": "EASY",
            "repository": "taskflow",
            "repository_base_commit": get_commit("taskflow"),
            "description": "Add priority field ('low', 'medium', 'high', 'critical') to Task model, SQLite schema, and task creation endpoint with default 'medium'.",
            "acceptance_criteria": [
                "Task schema includes priority column with default 'medium'",
                "Supported priorities ('low', 'medium', 'high', 'critical') are accepted",
                "Unsupported priority values are rejected with HTTP 422 or 400",
                "Database stores and returns priority accurately",
            ],
            "test_command": "pytest tests/test_tasks.py",
            "expected_capabilities": ["PLAN", "IMPLEMENT", "TEST", "VERIFY"],
            "expected_complexity": "Low-Medium: Database schema migration and Pydantic validation",
            "recovery_expected": False,
            "reset_procedure": f"git clean -fdx && git checkout {get_commit('taskflow')}",
        },
        {
            "task_id": "demo-04-pagination",
            "title": "Task Listing Pagination",
            "difficulty": "EASY",
            "repository": "taskflow",
            "repository_base_commit": get_commit("taskflow"),
            "description": "Implement page and limit pagination query parameters on GET /tasks (default limit=10, offset/page support).",
            "acceptance_criteria": [
                "GET /tasks supports 'page' (>= 1) and 'limit' (1 to 100) parameters",
                "Results are deterministically paginated",
                "Negative or zero page values return HTTP 400/422",
                "Existing unpaginated calls remain backward-compatible with sensible defaults",
            ],
            "test_command": "pytest tests/test_tasks.py",
            "expected_capabilities": ["PLAN", "IMPLEMENT", "TEST", "VERIFY"],
            "expected_complexity": "Low-Medium: Query slicing and SQL LIMIT/OFFSET integration",
            "recovery_expected": False,
            "reset_procedure": f"git clean -fdx && git checkout {get_commit('taskflow')}",
        },

        # ----------------------------------------------------------------------
        # INTERMEDIATE (Tasks 05 - 10)
        # ----------------------------------------------------------------------
        {
            "task_id": "demo-05-analytics-report",
            "title": "Grouped Summary Reporting",
            "difficulty": "INTERMEDIATE",
            "repository": "analytics-pipeline",
            "repository_base_commit": get_commit("analytics-pipeline"),
            "description": "Add generate_summary_report function computing count, total value, mean value, min, and max grouped by category.",
            "acceptance_criteria": [
                "Computes count, sum, average, min, and max per category correctly",
                "Empty CSV input returns an empty summary dictionary without raising exceptions",
                "Malformed records are skipped cleanly during aggregation",
                "Unit tests cover empty, single-row, and multi-category inputs",
            ],
            "test_command": "pytest tests/test_pipeline.py",
            "expected_capabilities": ["PLAN", "IMPLEMENT", "TEST", "VERIFY"],
            "expected_complexity": "Medium: Statistical aggregation logic and robust null handling",
            "recovery_expected": False,
            "reset_procedure": f"git clean -fdx && git checkout {get_commit('analytics-pipeline')}",
        },
        {
            "task_id": "demo-06-filter-sort",
            "title": "Combined Filtering & Deterministic Sorting",
            "difficulty": "INTERMEDIATE",
            "repository": "taskflow",
            "repository_base_commit": get_commit("taskflow"),
            "description": "Support combined filtering by status and sorting by title or id ascending/descending on GET /tasks.",
            "acceptance_criteria": [
                "GET /tasks?status=pending&sort_by=title&order=asc filters and sorts simultaneously",
                "Invalid sort field returns HTTP 400",
                "Invalid order value defaults to 'asc' or returns 400 with helpful error",
                "Regression test suite passes without breaking existing listing tests",
            ],
            "test_command": "pytest tests/test_tasks.py",
            "expected_capabilities": ["PLAN", "IMPLEMENT", "TEST", "VERIFY"],
            "expected_complexity": "Medium: SQL query builder logic and parameter composition",
            "recovery_expected": False,
            "reset_procedure": f"git clean -fdx && git checkout {get_commit('taskflow')}",
        },
        {
            "task_id": "demo-07-validation-pipeline",
            "title": "Structured Validation Reporting",
            "difficulty": "INTERMEDIATE",
            "repository": "analytics-pipeline",
            "repository_base_commit": get_commit("analytics-pipeline"),
            "description": "Enhance pipeline validation to output structured error reports detailing rejected rows, line numbers, and failure reasons.",
            "acceptance_criteria": [
                "Pipeline returns 'validation_errors' list with line number and reason",
                "Missing event_id or user_id records are explicitly classified",
                "Non-numeric value fields are classified as 'invalid_number'",
                "Valid records are processed without data loss",
            ],
            "test_command": "pytest tests/test_pipeline.py",
            "expected_capabilities": ["PLAN", "IMPLEMENT", "TEST", "VERIFY"],
            "expected_complexity": "Medium: Multi-stage validation and diagnostic reporting",
            "recovery_expected": False,
            "reset_procedure": f"git clean -fdx && git checkout {get_commit('analytics-pipeline')}",
        },
        {
            "task_id": "demo-08-retry-policy",
            "title": "Bounded Retry Policy with Backoff",
            "difficulty": "INTERMEDIATE",
            "repository": "notify-service",
            "repository_base_commit": get_commit("notify-service"),
            "description": "Implement bounded retry policy on notification dispatch with configurable max retries and deterministic exponential backoff.",
            "acceptance_criteria": [
                "Transient delivery failures retry up to max_retries (default 3)",
                "Attempts counter increments on each dispatch try",
                "Permanent or terminal failures after max retries set status to 'failed'",
                "Deterministic backoff calculation function verified by tests",
            ],
            "test_command": "pytest tests/test_notify.py",
            "expected_capabilities": ["PLAN", "IMPLEMENT", "TEST", "VERIFY"],
            "expected_complexity": "Medium: State transitions in queue and deterministic retry logic",
            "recovery_expected": False,
            "reset_procedure": f"git clean -fdx && git checkout {get_commit('notify-service')}",
        },
        {
            "task_id": "demo-09-inventory-reservation",
            "title": "Atomic Inventory Reservation",
            "difficulty": "INTERMEDIATE",
            "repository": "store-api",
            "repository_base_commit": get_commit("store-api"),
            "description": "Ensure atomic inventory deduction across multiple order items; if any item is out of stock, no stock is deducted.",
            "acceptance_criteria": [
                "Multi-item order succeeds only if all items have sufficient stock",
                "If any item fails stock check, earlier items in the order are NOT deducted (all-or-nothing)",
                "HTTP 400 returned with details of the deficient product",
                "Existing single-item order tests continue to pass",
            ],
            "test_command": "pytest tests/test_store.py",
            "expected_capabilities": ["PLAN", "IMPLEMENT", "TEST", "VERIFY"],
            "expected_complexity": "Medium: Multi-item transactional consistency check",
            "recovery_expected": False,
            "reset_procedure": f"git clean -fdx && git checkout {get_commit('store-api')}",
        },
        {
            "task_id": "demo-10-api-contract-change",
            "title": "Backward-Compatible API Contract Extension",
            "difficulty": "INTERMEDIATE",
            "repository": "taskflow",
            "repository_base_commit": get_commit("taskflow"),
            "description": "Extend Task response model to include 'created_at' and 'updated_at' timestamps while preserving legacy schema fields.",
            "acceptance_criteria": [
                "All task responses include ISO format 'created_at' timestamp",
                "Updating a task updates 'updated_at' timestamp",
                "Existing clients consuming 'id', 'user_id', 'title', 'status' remain unaffected",
                "All test assertions updated and verified",
            ],
            "test_command": "pytest tests/test_tasks.py",
            "expected_capabilities": ["PLAN", "IMPLEMENT", "TEST", "VERIFY"],
            "expected_complexity": "Medium: Pydantic response models and schema evolution",
            "recovery_expected": False,
            "reset_procedure": f"git clean -fdx && git checkout {get_commit('taskflow')}",
        },

        # ----------------------------------------------------------------------
        # HARD (Tasks 11 - 16)
        # ----------------------------------------------------------------------
        {
            "task_id": "demo-11-order-cancellation",
            "title": "Order Cancellation & Stock Restoration",
            "difficulty": "HARD",
            "repository": "store-api",
            "repository_base_commit": get_commit("store-api"),
            "description": "Implement POST /orders/{id}/cancel endpoint that restores reserved inventory and sets status to 'cancelled'.",
            "acceptance_criteria": [
                "Cancelled order status changes to 'cancelled'",
                "Product stock is restored by exactly the ordered quantities",
                "Cancelling an already cancelled order returns HTTP 400 with 'already cancelled'",
                "Nonexistent order cancellation returns HTTP 404",
            ],
            "test_command": "pytest tests/test_store.py",
            "expected_capabilities": ["PLAN", "IMPLEMENT", "TEST", "VERIFY"],
            "expected_complexity": "Hard: State machine enforcement and inventory reconciliation",
            "recovery_expected": False,
            "reset_procedure": f"git clean -fdx && git checkout {get_commit('store-api')}",
        },
        {
            "task_id": "demo-12-schema-compatibility",
            "title": "Dual-Schema Input Compatibility",
            "difficulty": "HARD",
            "repository": "analytics-pipeline",
            "repository_base_commit": get_commit("analytics-pipeline"),
            "description": "Update pipeline to seamlessly ingest both legacy CSVs (event_id, user_id, category, value) and modern JSON/CSV (id, uid, tag, amount).",
            "acceptance_criteria": [
                "Legacy CSV format processed correctly into standard internal representation",
                "Modern CSV/JSON schema parsed correctly into standard internal representation",
                "Malformed mixed headers rejected with explicit error message",
                "Comprehensive tests verify both input variants",
            ],
            "test_command": "pytest tests/test_pipeline.py",
            "expected_capabilities": ["PLAN", "IMPLEMENT", "TEST", "VERIFY"],
            "expected_complexity": "Hard: Schema normalization layer and polymorphic parser",
            "recovery_expected": False,
            "reset_procedure": f"git clean -fdx && git checkout {get_commit('analytics-pipeline')}",
        },
        {
            "task_id": "demo-13-runtime-health-handling",
            "title": "Dependency Health & Graceful Degradation",
            "difficulty": "HARD",
            "repository": "opsboard",
            "repository_base_commit": get_commit("opsboard"),
            "description": "Implement dynamic dependency pinging in OpsBoard /health endpoint; report 'degraded' if any service is down without crashing.",
            "acceptance_criteria": [
                "GET /health checks all registered services and reports individual statuses",
                "If all services operational, system status is 'ok'",
                "If one service fails, system status is 'degraded' (HTTP 200 with details)",
                "System remains responsive and operational even under dependency outages",
            ],
            "test_command": "pytest tests/test_ops.py",
            "expected_capabilities": ["PLAN", "IMPLEMENT", "TEST", "DEPLOY", "OBSERVE", "VERIFY"],
            "expected_complexity": "Hard: Asynchronous pinging, status aggregation, graceful degradation",
            "recovery_expected": False,
            "reset_procedure": f"git clean -fdx && git checkout {get_commit('opsboard')}",
        },
        {
            "task_id": "demo-14-configuration-refactor",
            "title": "Type-Safe Configuration Refactor",
            "difficulty": "HARD",
            "repository": "notify-service",
            "repository_base_commit": get_commit("notify-service"),
            "description": "Refactor hardcoded values into a centralized Settings class using pydantic-settings, with environment variable overrides and validation.",
            "acceptance_criteria": [
                "Settings class manages DEFAULT_CHANNEL, MAX_RETRIES, and SERVICE_NAME",
                "Environment variable overrides work properly",
                "Invalid values (e.g. negative retries) raise validation error on startup",
                "No secrets or hardcoded passwords exist in codebase",
            ],
            "test_command": "pytest tests/test_notify.py",
            "expected_capabilities": ["PLAN", "IMPLEMENT", "TEST", "VERIFY"],
            "expected_complexity": "Hard: Refactoring dependency injection and app startup lifecycle",
            "recovery_expected": False,
            "reset_procedure": f"git clean -fdx && git checkout {get_commit('notify-service')}",
        },
        {
            "task_id": "demo-15-multi-requirement-feature",
            "title": "Multi-Requirement Order Querying Engine",
            "difficulty": "HARD",
            "repository": "store-api",
            "repository_base_commit": get_commit("store-api"),
            "description": "Implement complex GET /orders with status filtering, date range filtering, customer email matching, and pagination.",
            "acceptance_criteria": [
                "Filtering by customer_email works accurately",
                "Filtering by status ('confirmed', 'cancelled') works accurately",
                "Pagination (limit & offset) handles boundary conditions deterministically",
                "Combined criteria filters compose cleanly with 100% test coverage",
            ],
            "test_command": "pytest tests/test_store.py",
            "expected_capabilities": ["PLAN", "IMPLEMENT", "TEST", "VERIFY"],
            "expected_complexity": "Hard: Multi-parameter composite query filtering and test matrix",
            "recovery_expected": False,
            "reset_procedure": f"git clean -fdx && git checkout {get_commit('store-api')}",
        },
        {
            "task_id": "demo-16-test-failure-recovery",
            "title": "Automated Test Failure Recovery",
            "difficulty": "HARD",
            "repository": "taskflow",
            "repository_base_commit": get_commit("taskflow"),
            "description": "Implement user deletion endpoint with foreign key cascade; triggers test failure if orphan tasks remain, requiring DIAGNOSE and REPAIR.",
            "acceptance_criteria": [
                "Deleting user deletes or reassigns all associated tasks",
                "Initial implementation defect diagnosed via automated test failure",
                "Debugger agent generates root-cause hypothesis and repair patch",
                "Final tests verify zero orphan tasks and complete test suite passes",
            ],
            "test_command": "pytest tests/test_tasks.py",
            "expected_capabilities": ["PLAN", "IMPLEMENT", "TEST", "DIAGNOSE", "REPAIR", "TEST", "VERIFY"],
            "expected_complexity": "Hard: Explicit test-failure recovery trajectory demonstration",
            "recovery_expected": True,
            "reset_procedure": f"git clean -fdx && git checkout {get_commit('taskflow')}",
        },

        # ----------------------------------------------------------------------
        # VERY HARD (Tasks 17 - 20)
        # ----------------------------------------------------------------------
        {
            "task_id": "demo-17-regression-recovery",
            "title": "Regression Detection & Autonomous Recovery",
            "difficulty": "VERY HARD",
            "repository": "store-api",
            "repository_base_commit": get_commit("store-api"),
            "description": "Implement order discounts; must not break existing order total calculation or cause negative amounts. Verifier detects regression and triggers repair.",
            "acceptance_criteria": [
                "Discount percentage applied cleanly to total amount",
                "Discounts greater than 100% or negative discounts rejected with HTTP 400",
                "Original zero-discount orders calculate exact totals without regression",
                "Verifier validates absence of financial rounding regressions",
            ],
            "test_command": "pytest tests/test_store.py",
            "expected_capabilities": ["PLAN", "IMPLEMENT", "TEST", "VERIFY", "DIAGNOSE", "REPAIR", "VERIFY"],
            "expected_complexity": "Very Hard: Multi-agent verification gate and regression rollback protection",
            "recovery_expected": True,
            "reset_procedure": f"git clean -fdx && git checkout {get_commit('store-api')}",
        },
        {
            "task_id": "demo-18-deployment-recovery",
            "title": "Runtime Deployment Fault Recovery",
            "difficulty": "VERY HARD",
            "repository": "opsboard",
            "repository_base_commit": get_commit("opsboard"),
            "description": "Simulate deployment configuration defect (e.g. invalid port/host binding in settings); orchestrator diagnoses fault, repairs config, and completes deployment.",
            "acceptance_criteria": [
                "Deployment fault captured as DEPLOYMENT_FAILURE evidence",
                "Controller routes state machine into DIAGNOSE and REPAIR",
                "Configuration corrected and re-deployed successfully",
                "Observation phase confirms service health and metrics endpoints",
            ],
            "test_command": "pytest tests/test_ops.py",
            "expected_capabilities": ["PLAN", "IMPLEMENT", "TEST", "DEPLOY", "DIAGNOSE", "REPAIR", "TEST", "DEPLOY", "OBSERVE", "VERIFY"],
            "expected_complexity": "Very Hard: Full phase-boundary fault injection and runtime observation recovery",
            "recovery_expected": True,
            "reset_procedure": f"git clean -fdx && git checkout {get_commit('opsboard')}",
        },
        {
            "task_id": "demo-19-cross-module-engineering",
            "title": "Cross-Module Order Lifecycle & Webhooks",
            "difficulty": "VERY HARD",
            "repository": "store-api",
            "repository_base_commit": get_commit("store-api"),
            "description": "Add webhook subscription and dispatch system across models, storage, order lifecycle events, and test verification.",
            "acceptance_criteria": [
                "Clients can register webhook URLs for 'order.created' and 'order.cancelled'",
                "Order state transitions trigger synchronous or queued webhook dispatch",
                "Failed webhook delivery does not abort primary database transaction",
                "Comprehensive unit and integration tests across models, service, and routes",
            ],
            "test_command": "pytest tests/test_store.py",
            "expected_capabilities": ["PLAN", "IMPLEMENT", "TEST", "VERIFY", "RELEASE"],
            "expected_complexity": "Very Hard: Coordinated architectural changes across 4 files and multi-layer tests",
            "recovery_expected": False,
            "reset_procedure": f"git clean -fdx && git checkout {get_commit('store-api')}",
        },
        {
            "task_id": "demo-20-full-long-horizon",
            "title": "Full Long-Horizon Incident Alerting & Schedulers",
            "difficulty": "VERY HARD",
            "repository": "opsboard",
            "repository_base_commit": get_commit("opsboard"),
            "description": "Design and implement comprehensive incident escalation engine: severity thresholds, auto-resolution timers, notification dispatch, and audit logs.",
            "acceptance_criteria": [
                "Incidents categorized by severity with configurable threshold levels",
                "High severity incidents trigger immediate notification dispatch",
                "Audit log tracks incident status transitions from 'created' to 'resolved'",
                "Full NEXUS lifecycle traversed: planning, implementation, testing, deployment, observation, verification, and independent evaluation",
            ],
            "test_command": "pytest tests/test_ops.py",
            "expected_capabilities": ["PLAN", "IMPLEMENT", "TEST", "DEPLOY", "OBSERVE", "VERIFY", "RELEASE"],
            "expected_complexity": "Very Hard: Complete long-horizon engineering mission with multi-agent orchestration",
            "recovery_expected": False,
            "reset_procedure": f"git clean -fdx && git checkout {get_commit('opsboard')}",
        },
    ]

    catalog_file = CATALOG_DIR / "tasks.json"
    catalog_file.write_text(json.dumps(tasks, indent=2), encoding="utf-8")
    print(f"Generated {len(tasks)} Demo Tasks in {catalog_file}!")


if __name__ == "__main__":
    generate_tasks()
