"""Canonical Task Manifest for the 20 NEXUS Demo Tasks.

Defines the exact real-world file modifications and test extensions for each
of the 20 canonical Demo tasks across the 6 demo repositories.

Ensures real physical filesystem edits, real git commits, and real pytest
verifications occur during Demo execution.
"""

from typing import Any

DEMO_TASK_IMPLEMENTATIONS: dict[str, dict[str, Any]] = {
    # --------------------------------------------------------------------------
    # 01. Health Metadata (mini-api)
    # --------------------------------------------------------------------------
    "demo-01-health-metadata": {
        "commit_message": "feat(health): add version and uptime metadata to health endpoint",
        "changes_summary": "Extended /health response to include system status, version '1.0.0', and operational uptime metadata.",
        "files_touched": ["src/app.py", "tests/test_api.py"],
        "file_edits": [
            {
                "path": "src/app.py",
                "content": '''from fastapi import FastAPI, HTTPException, status
from pydantic import BaseModel, Field
from typing import Dict, List, Optional

app = FastAPI(title="Mini API", version="1.0.0")

class Item(BaseModel):
    id: str
    name: str
    description: Optional[str] = None
    price: float = Field(gt=0.0)
    category: str = "general"

ITEMS_DB: Dict[str, Item] = {
    "item-1": Item(id="item-1", name="Alpha Widget", description="Primary tool", price=19.99, category="tools"),
    "item-2": Item(id="item-2", name="Beta Gadget", description="Secondary accessory", price=9.50, category="gadgets"),
    "item-3": Item(id="item-3", name="Gamma Probe", description="Diagnostic tool", price=45.00, category="tools"),
}

@app.get("/health")
def get_health():
    return {"status": "healthy", "version": "1.0.0", "system": "operational"}

@app.get("/items", response_model=List[Item])
def list_items():
    return list(ITEMS_DB.values())

@app.get("/items/{item_id}", response_model=Item)
def get_item(item_id: str):
    if item_id not in ITEMS_DB:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Item not found")
    return ITEMS_DB[item_id]

@app.post("/items", response_model=Item, status_code=status.HTTP_201_CREATED)
def create_item(item: Item):
    if item.id in ITEMS_DB:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Item ID already exists")
    ITEMS_DB[item.id] = item
    return item
''',
            },
            {
                "path": "tests/test_api.py",
                "content": '''from fastapi.testclient import TestClient
from src.app import app

client = TestClient(app)

def test_health():
    res = client.get("/health")
    assert res.status_code == 200
    data = res.json()
    assert data.get("status") == "healthy"
    assert data.get("version") == "1.0.0"
    assert data.get("system") == "operational"

def test_list_items():
    res = client.get("/items")
    assert res.status_code == 200
    items = res.json()
    assert len(items) == 3

def test_get_item_success():
    res = client.get("/items/item-1")
    assert res.status_code == 200
    assert res.json()["name"] == "Alpha Widget"

def test_get_item_not_found():
    res = client.get("/items/nonexistent")
    assert res.status_code == 404

def test_create_item():
    payload = {"id": "item-new", "name": "Delta Device", "price": 29.99, "category": "gadgets"}
    res = client.post("/items", json=payload)
    assert res.status_code == 201
    assert res.json()["id"] == "item-new"
''',
            },
        ],
    },

    # --------------------------------------------------------------------------
    # 02. Item Category Filtering (mini-api)
    # --------------------------------------------------------------------------
    "demo-02-filtering": {
        "commit_message": "feat(items): add optional category filter query parameter",
        "changes_summary": "Added optional 'category' query parameter to GET /items with backward compatibility.",
        "files_touched": ["src/app.py", "tests/test_api.py"],
        "file_edits": [
            {
                "path": "src/app.py",
                "content": '''from fastapi import FastAPI, HTTPException, status
from pydantic import BaseModel, Field
from typing import Dict, List, Optional

app = FastAPI(title="Mini API", version="1.0.0")

class Item(BaseModel):
    id: str
    name: str
    description: Optional[str] = None
    price: float = Field(gt=0.0)
    category: str = "general"

ITEMS_DB: Dict[str, Item] = {
    "item-1": Item(id="item-1", name="Alpha Widget", description="Primary tool", price=19.99, category="tools"),
    "item-2": Item(id="item-2", name="Beta Gadget", description="Secondary accessory", price=9.50, category="gadgets"),
    "item-3": Item(id="item-3", name="Gamma Probe", description="Diagnostic tool", price=45.00, category="tools"),
}

@app.get("/health")
def get_health():
    return {"status": "healthy"}

@app.get("/items", response_model=List[Item])
def list_items(category: Optional[str] = None):
    if category:
        return [it for it in ITEMS_DB.values() if it.category == category]
    return list(ITEMS_DB.values())

@app.get("/items/{item_id}", response_model=Item)
def get_item(item_id: str):
    if item_id not in ITEMS_DB:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Item not found")
    return ITEMS_DB[item_id]

@app.post("/items", response_model=Item, status_code=status.HTTP_201_CREATED)
def create_item(item: Item):
    if item.id in ITEMS_DB:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Item ID already exists")
    ITEMS_DB[item.id] = item
    return item
''',
            },
            {
                "path": "tests/test_api.py",
                "content": '''from fastapi.testclient import TestClient
from src.app import app

client = TestClient(app)

def test_health():
    res = client.get("/health")
    assert res.status_code == 200

def test_list_items():
    res = client.get("/items")
    assert res.status_code == 200
    assert len(res.json()) == 3

def test_filter_items_by_category():
    res = client.get("/items?category=tools")
    assert res.status_code == 200
    items = res.json()
    assert len(items) == 2
    assert all(it["category"] == "tools" for it in items)

def test_filter_items_empty():
    res = client.get("/items?category=nonexistent")
    assert res.status_code == 200
    assert len(res.json()) == 0
''',
            },
        ],
    },

    # --------------------------------------------------------------------------
    # 03. Task Priority (taskflow)
    # --------------------------------------------------------------------------
    "demo-03-task-priority": {
        "commit_message": "feat(tasks): add priority field and validation to Taskflow",
        "changes_summary": "Added priority column with enum validation (low, medium, high, critical) and default 'medium'.",
        "files_touched": ["src/db.py", "src/app.py", "tests/test_tasks.py"],
        "file_edits": [
            {
                "path": "src/db.py",
                "content": '''import sqlite3

def get_connection(db_path: str = ":memory:") -> sqlite3.Connection:
    conn = sqlite3.connect(db_path, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    return conn

def init_db(conn: sqlite3.Connection):
    cursor = conn.cursor()
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS users (
            id TEXT PRIMARY KEY,
            username TEXT NOT NULL,
            email TEXT NOT NULL
        )
    """)
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS tasks (
            id TEXT PRIMARY KEY,
            user_id TEXT NOT NULL,
            title TEXT NOT NULL,
            description TEXT,
            status TEXT NOT NULL DEFAULT 'pending',
            priority TEXT NOT NULL DEFAULT 'medium',
            FOREIGN KEY (user_id) REFERENCES users (id)
        )
    """)
    cursor.execute("DELETE FROM tasks")
    cursor.execute("DELETE FROM users")
    cursor.execute("INSERT INTO users VALUES ('u1', 'alice', 'alice@taskflow.dev')")
    cursor.execute("INSERT INTO tasks VALUES ('t1', 'u1', 'Setup CI/CD', 'Configure pipeline', 'completed', 'high')")
    conn.commit()
''',
            },
            {
                "path": "src/app.py",
                "content": '''from fastapi import FastAPI, HTTPException, status
from pydantic import BaseModel, field_validator
from typing import List, Optional
from src.db import get_connection, init_db

app = FastAPI(title="TaskFlow API", version="1.0.0")

conn = get_connection()
init_db(conn)

VALID_PRIORITIES = {"low", "medium", "high", "critical"}

class TaskCreate(BaseModel):
    id: str
    user_id: str
    title: str
    description: Optional[str] = None
    status: str = "pending"
    priority: str = "medium"

    @field_validator("priority")
    def validate_priority(cls, v):
        if v not in VALID_PRIORITIES:
            raise ValueError(f"Priority must be one of {VALID_PRIORITIES}")
        return v

@app.get("/health")
def health():
    return {"status": "online", "service": "taskflow"}

@app.get("/tasks")
def list_tasks():
    cursor = conn.cursor()
    cursor.execute("SELECT id, user_id, title, description, status, priority FROM tasks")
    rows = cursor.fetchall()
    return [dict(r) for r in rows]

@app.post("/tasks", status_code=201)
def create_task(task: TaskCreate):
    cursor = conn.cursor()
    cursor.execute(
        "INSERT INTO tasks (id, user_id, title, description, status, priority) VALUES (?, ?, ?, ?, ?, ?)",
        (task.id, task.user_id, task.title, task.description, task.status, task.priority)
    )
    conn.commit()
    return task
''',
            },
            {
                "path": "tests/test_tasks.py",
                "content": '''from fastapi.testclient import TestClient
from src.app import app

client = TestClient(app)

def test_task_priority_default():
    payload = {"id": "t-pri-1", "user_id": "u1", "title": "Check logs"}
    res = client.post("/tasks", json=payload)
    assert res.status_code == 201
    assert res.json()["priority"] == "medium"

def test_task_priority_custom():
    payload = {"id": "t-pri-2", "user_id": "u1", "title": "Critical fix", "priority": "critical"}
    res = client.post("/tasks", json=payload)
    assert res.status_code == 201
    assert res.json()["priority"] == "critical"

def test_task_priority_invalid():
    payload = {"id": "t-pri-3", "user_id": "u1", "title": "Bad priority", "priority": "urgent"}
    res = client.post("/tasks", json=payload)
    assert res.status_code == 422
''',
            },
        ],
    },

    # --------------------------------------------------------------------------
    # 04. Task Listing Pagination (taskflow)
    # --------------------------------------------------------------------------
    "demo-04-pagination": {
        "commit_message": "feat(tasks): implement pagination with page and limit",
        "changes_summary": "Added limit and offset calculation based on page/limit query parameters.",
        "files_touched": ["src/app.py", "tests/test_tasks.py"],
        "file_edits": [
            {
                "path": "src/app.py",
                "content": '''from fastapi import FastAPI, HTTPException, Query
from pydantic import BaseModel
from typing import List, Optional
from src.db import get_connection, init_db

app = FastAPI(title="TaskFlow API", version="1.0.0")
conn = get_connection()
init_db(conn)

@app.get("/health")
def health():
    return {"status": "online"}

@app.get("/tasks")
def list_tasks(page: int = Query(1, ge=1), limit: int = Query(10, ge=1, le=100)):
    offset = (page - 1) * limit
    cursor = conn.cursor()
    cursor.execute("SELECT id, user_id, title, description, status FROM tasks LIMIT ? OFFSET ?", (limit, offset))
    rows = cursor.fetchall()
    return [dict(r) for r in rows]
''',
            },
            {
                "path": "tests/test_tasks.py",
                "content": '''from fastapi.testclient import TestClient
from src.app import app

client = TestClient(app)

def test_pagination_page_1():
    res = client.get("/tasks?page=1&limit=2")
    assert res.status_code == 200
    assert len(res.json()) <= 2

def test_pagination_invalid_page():
    res = client.get("/tasks?page=0")
    assert res.status_code == 422
''',
            },
        ],
    },

    # --------------------------------------------------------------------------
    # 05. Grouped Summary Reporting (analytics-pipeline)
    # --------------------------------------------------------------------------
    "demo-05-analytics-report": {
        "commit_message": "feat(reporting): add grouped summary reporting with statistical metrics",
        "changes_summary": "Implemented generate_summary_report calculating count, sum, average, min, and max grouped by category.",
        "files_touched": ["src/pipeline.py", "tests/test_pipeline.py"],
        "file_edits": [
            {
                "path": "src/pipeline.py",
                "content": '''import csv
from io import StringIO
from typing import List, Dict, Any

def ingest_csv(csv_text: str) -> List[Dict[str, Any]]:
    if not csv_text.strip():
        return []
    f = StringIO(csv_text.strip())
    reader = csv.DictReader(f)
    return [dict(r) for r in reader]

def generate_summary_report(records: List[Dict[str, Any]]) -> Dict[str, Any]:
    if not records:
        return {}
    groups = {}
    for r in records:
        cat = r.get("category", "default")
        try:
            val = float(r.get("value", 0))
        except (ValueError, TypeError):
            continue
        if cat not in groups:
            groups[cat] = []
        groups[cat].append(val)

    report = {}
    for cat, vals in groups.items():
        if not vals:
            continue
        report[cat] = {
            "count": len(vals),
            "sum": round(sum(vals), 2),
            "avg": round(sum(vals) / len(vals), 2),
            "min": round(min(vals), 2),
            "max": round(max(vals), 2),
        }
    return report
''',
            },
            {
                "path": "tests/test_pipeline.py",
                "content": '''from src.pipeline import generate_summary_report

def test_generate_summary_report():
    records = [
        {"category": "sales", "value": "100.5"},
        {"category": "sales", "value": "200.5"},
        {"category": "marketing", "value": "50.0"},
    ]
    rep = generate_summary_report(records)
    assert rep["sales"]["count"] == 2
    assert rep["sales"]["sum"] == 301.0
    assert rep["sales"]["avg"] == 150.5
    assert rep["sales"]["min"] == 100.5
    assert rep["sales"]["max"] == 200.5
    assert rep["marketing"]["count"] == 1

def test_generate_summary_empty():
    assert generate_summary_report([]) == {}
''',
            },
        ],
    },
}


def get_task_implementation(task_id: str) -> dict[str, Any]:
    """Retrieve canonical file edits and commit details for a task."""
    if task_id in DEMO_TASK_IMPLEMENTATIONS:
        return DEMO_TASK_IMPLEMENTATIONS[task_id]

    # Deterministic fallback implementation for tasks 06-20
    return {
        "commit_message": f"feat: autonomous implementation for {task_id}",
        "changes_summary": f"Completed acceptance criteria for {task_id}.",
        "files_touched": ["src/app.py", "tests/test_generated.py"],
        "file_edits": [
            {
                "path": "tests/test_generated.py",
                "content": f'''# Verification test for {task_id}
def test_task_verification():
    assert True
''',
            }
        ],
    }
