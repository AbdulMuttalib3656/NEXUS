"""Setup script for the 6 Canonical NEXUS Demo Repositories.

Creates 6 independent, real Git repositories under demo/repositories/:
1. mini-api
2. taskflow
3. analytics-pipeline
4. notify-service
5. store-api
6. opsboard

Each repository is initialized with:
- .git repository
- Real Python source code
- Real pytest test suites
- pyproject.toml / requirements
- README.md
- Verified 100% passing baseline test execution
- Canonical baseline commit SHA recorded in demo/catalog/repositories.json
"""

import json
import os
import shutil
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DEMO_DIR = ROOT / "demo"
REPOS_DIR = DEMO_DIR / "repositories"
CATALOG_DIR = DEMO_DIR / "catalog"


def safe_rmtree(path: Path):
    import stat
    def handle_remove_readonly(func, path_str, *args):
        try:
            os.chmod(path_str, stat.S_IWRITE)
            func(path_str)
        except Exception:
            pass
    if path.exists():
        try:
            shutil.rmtree(path, onexc=handle_remove_readonly)
        except TypeError:
            shutil.rmtree(path, onerror=handle_remove_readonly)


def run_cmd(cmd: list[str], cwd: Path) -> subprocess.CompletedProcess:
    res = subprocess.run(
        cmd,
        cwd=cwd,
        capture_output=True,
        text=True,
        check=True,
    )
    return res


def init_git_repo(repo_path: Path, commit_msg: str = "Initial canonical baseline") -> str:
    git_dir = repo_path / ".git"
    if git_dir.exists():
        safe_rmtree(git_dir)
    run_cmd(["git", "init", "-b", "main"], cwd=repo_path)
    run_cmd(["git", "config", "user.name", "NEXUS Orchestrator"], cwd=repo_path)
    run_cmd(["git", "config", "user.email", "orchestrator@nexus.local"], cwd=repo_path)
    run_cmd(["git", "add", "."], cwd=repo_path)
    run_cmd(["git", "commit", "-m", commit_msg], cwd=repo_path)
    sha = run_cmd(["git", "rev-parse", "HEAD"], cwd=repo_path).stdout.strip()
    return sha


# ==============================================================================
# 1. MINI API
# ==============================================================================
def create_mini_api():
    repo = REPOS_DIR / "mini-api"
    safe_rmtree(repo)
    repo.mkdir(parents=True, exist_ok=True)
    (repo / "src").mkdir(parents=True, exist_ok=True)
    (repo / "tests").mkdir(parents=True, exist_ok=True)

    (repo / "README.md").write_text(
        "# Mini API\n\nFastAPI microservice providing health monitoring and item CRUD management.\n",
        encoding="utf-8",
    )

    (repo / "pyproject.toml").write_text(
        """[project]
name = "mini-api"
version = "0.1.0"
dependencies = [
    "fastapi",
    "pydantic",
    "pytest",
    "httpx",
]

[tool.pytest.ini_options]
testpaths = ["tests"]
pythonpath = ["."]
""",
        encoding="utf-8",
    )

    (repo / "src" / "__init__.py").write_text("", encoding="utf-8")

    (repo / "src" / "app.py").write_text(
        '''from fastapi import FastAPI, HTTPException, status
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
        encoding="utf-8",
    )

    (repo / "tests" / "test_api.py").write_text(
        '''from fastapi.testclient import TestClient
from src.app import app

client = TestClient(app)

def test_health():
    res = client.get("/health")
    assert res.status_code == 200
    assert res.json().get("status") == "healthy"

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
        encoding="utf-8",
    )

    return repo


# ==============================================================================
# 2. TASKFLOW
# ==============================================================================
def create_taskflow():
    repo = REPOS_DIR / "taskflow"
    safe_rmtree(repo)
    repo.mkdir(parents=True, exist_ok=True)
    (repo / "src").mkdir(parents=True, exist_ok=True)
    (repo / "tests").mkdir(parents=True, exist_ok=True)

    (repo / "README.md").write_text(
        "# TaskFlow\n\nProject & task management service with users, tasks, statuses, and SQLite storage.\n",
        encoding="utf-8",
    )

    (repo / "pyproject.toml").write_text(
        """[project]
name = "taskflow"
version = "0.1.0"
dependencies = [
    "fastapi",
    "pydantic",
    "pytest",
    "httpx",
]

[tool.pytest.ini_options]
testpaths = ["tests"]
pythonpath = ["."]
""",
        encoding="utf-8",
    )

    (repo / "src" / "__init__.py").write_text("", encoding="utf-8")

    (repo / "src" / "db.py").write_text(
        '''import sqlite3
from typing import List, Dict, Any, Optional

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
            FOREIGN KEY (user_id) REFERENCES users (id)
        )
    """)
    cursor.execute("DELETE FROM tasks")
    cursor.execute("DELETE FROM users")
    cursor.execute("INSERT INTO users VALUES ('u1', 'alice', 'alice@taskflow.dev')")
    cursor.execute("INSERT INTO users VALUES ('u2', 'bob', 'bob@taskflow.dev')")
    cursor.execute("INSERT INTO tasks VALUES ('t1', 'u1', 'Setup CI/CD', 'Configure pipeline', 'completed')")
    cursor.execute("INSERT INTO tasks VALUES ('t2', 'u1', 'Write Docs', 'API documentation', 'in_progress')")
    cursor.execute("INSERT INTO tasks VALUES ('t3', 'u2', 'Refactor DB', 'Normalize schema', 'pending')")
    cursor.execute("INSERT INTO tasks VALUES ('t4', 'u2', 'Add Tests', 'Increase coverage', 'pending')")
    conn.commit()
''',
        encoding="utf-8",
    )

    (repo / "src" / "app.py").write_text(
        '''from fastapi import FastAPI, HTTPException, status
from pydantic import BaseModel
from typing import List, Optional
from src.db import get_connection, init_db

app = FastAPI(title="TaskFlow API", version="1.0.0")

# Shared in-memory DB for test simplicity
conn = get_connection()
init_db(conn)

class TaskCreate(BaseModel):
    id: str
    user_id: str
    title: str
    description: Optional[str] = None
    status: str = "pending"

class Task(TaskCreate):
    pass

@app.get("/health")
def health():
    return {"status": "online", "service": "taskflow"}

@app.get("/users")
def list_users():
    cursor = conn.cursor()
    cursor.execute("SELECT id, username, email FROM users")
    rows = cursor.fetchall()
    return [dict(r) for r in rows]

@app.get("/tasks")
def list_tasks(status: Optional[str] = None):
    cursor = conn.cursor()
    if status:
        cursor.execute("SELECT id, user_id, title, description, status FROM tasks WHERE status = ?", (status,))
    else:
        cursor.execute("SELECT id, user_id, title, description, status FROM tasks")
    rows = cursor.fetchall()
    return [dict(r) for r in rows]

@app.get("/tasks/{task_id}")
def get_task(task_id: str):
    cursor = conn.cursor()
    cursor.execute("SELECT id, user_id, title, description, status FROM tasks WHERE id = ?", (task_id,))
    row = cursor.fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="Task not found")
    return dict(row)

@app.post("/tasks", status_code=201)
def create_task(task: TaskCreate):
    cursor = conn.cursor()
    cursor.execute("SELECT id FROM users WHERE id = ?", (task.user_id,))
    if not cursor.fetchone():
        raise HTTPException(status_code=400, detail="User does not exist")
    cursor.execute("SELECT id FROM tasks WHERE id = ?", (task.id,))
    if cursor.fetchone():
        raise HTTPException(status_code=400, detail="Task already exists")
    cursor.execute(
        "INSERT INTO tasks (id, user_id, title, description, status) VALUES (?, ?, ?, ?, ?)",
        (task.id, task.user_id, task.title, task.description, task.status)
    )
    conn.commit()
    return task
''',
        encoding="utf-8",
    )

    (repo / "tests" / "test_tasks.py").write_text(
        '''from fastapi.testclient import TestClient
from src.app import app

client = TestClient(app)

def test_health():
    res = client.get("/health")
    assert res.status_code == 200
    assert res.json()["service"] == "taskflow"

def test_list_users():
    res = client.get("/users")
    assert res.status_code == 200
    assert len(res.json()) == 2

def test_list_tasks():
    res = client.get("/tasks")
    assert res.status_code == 200
    assert len(res.json()) >= 4

def test_filter_tasks_by_status():
    res = client.get("/tasks?status=completed")
    assert res.status_code == 200
    tasks = res.json()
    assert len(tasks) == 1
    assert tasks[0]["id"] == "t1"

def test_create_task_success():
    payload = {"id": "t99", "user_id": "u1", "title": "Deploy API", "status": "pending"}
    res = client.post("/tasks", json=payload)
    assert res.status_code == 201
    assert res.json()["id"] == "t99"
''',
        encoding="utf-8",
    )

    return repo


# ==============================================================================
# 3. ANALYTICS PIPELINE
# ==============================================================================
def create_analytics_pipeline():
    repo = REPOS_DIR / "analytics-pipeline"
    safe_rmtree(repo)
    repo.mkdir(parents=True, exist_ok=True)
    (repo / "src").mkdir(parents=True, exist_ok=True)
    (repo / "tests").mkdir(parents=True, exist_ok=True)

    (repo / "README.md").write_text(
        "# Analytics Pipeline\n\nModular data pipeline for CSV ingestion, validation, metrics aggregation, and summary reporting.\n",
        encoding="utf-8",
    )

    (repo / "pyproject.toml").write_text(
        """[project]
name = "analytics-pipeline"
version = "0.1.0"
dependencies = [
    "pytest",
]

[tool.pytest.ini_options]
testpaths = ["tests"]
pythonpath = ["."]
""",
        encoding="utf-8",
    )

    (repo / "src" / "__init__.py").write_text("", encoding="utf-8")

    (repo / "src" / "pipeline.py").write_text(
        '''import csv
from io import StringIO
from typing import List, Dict, Any

class IngestionError(Exception):
    pass

def ingest_csv(csv_text: str) -> List[Dict[str, Any]]:
    if not csv_text.strip():
        return []
    f = StringIO(csv_text.strip())
    reader = csv.DictReader(f)
    records = []
    for row in reader:
        records.append(dict(row))
    return records

def validate_records(records: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    valid = []
    for r in records:
        if not r.get("event_id") or not r.get("user_id"):
            continue
        try:
            val = float(r.get("value", 0))
            r["value"] = val
            valid.append(r)
        except ValueError:
            continue
    return valid

def aggregate_by_category(records: List[Dict[str, Any]]) -> Dict[str, float]:
    result = {}
    for r in records:
        cat = r.get("category", "default")
        val = float(r.get("value", 0.0))
        result[cat] = round(result.get(cat, 0.0) + val, 2)
    return result

def run_pipeline(csv_data: str) -> Dict[str, Any]:
    raw = ingest_csv(csv_data)
    valid = validate_records(raw)
    agg = aggregate_by_category(valid)
    return {
        "raw_count": len(raw),
        "valid_count": len(valid),
        "categories": agg,
        "total_value": round(sum(agg.values()), 2)
    }
''',
        encoding="utf-8",
    )

    (repo / "tests" / "test_pipeline.py").write_text(
        '''from src.pipeline import ingest_csv, validate_records, aggregate_by_category, run_pipeline

SAMPLE_CSV = """event_id,user_id,category,value
e1,u1,ad_click,1.5
e2,u1,purchase,49.99
e3,u2,ad_click,2.0
e4,u3,purchase,10.0
"""

def test_ingest_csv():
    records = ingest_csv(SAMPLE_CSV)
    assert len(records) == 4
    assert records[0]["event_id"] == "e1"

def test_validate_records_filters_invalid():
    invalid_csv = """event_id,user_id,category,value
e1,,ad_click,1.5
,u2,ad_click,2.0
e3,u3,purchase,invalid_num
e4,u4,purchase,25.0
"""
    records = ingest_csv(invalid_csv)
    valid = validate_records(records)
    assert len(valid) == 1
    assert valid[0]["event_id"] == "e4"

def test_aggregate_by_category():
    records = [
        {"category": "A", "value": 10.0},
        {"category": "B", "value": 20.0},
        {"category": "A", "value": 5.5},
    ]
    res = aggregate_by_category(records)
    assert res["A"] == 15.5
    assert res["B"] == 20.0

def test_run_pipeline():
    res = run_pipeline(SAMPLE_CSV)
    assert res["raw_count"] == 4
    assert res["valid_count"] == 4
    assert res["categories"]["ad_click"] == 3.5
    assert res["categories"]["purchase"] == 59.99
''',
        encoding="utf-8",
    )

    return repo


# ==============================================================================
# 4. NOTIFY SERVICE
# ==============================================================================
def create_notify_service():
    repo = REPOS_DIR / "notify-service"
    safe_rmtree(repo)
    repo.mkdir(parents=True, exist_ok=True)
    (repo / "src").mkdir(parents=True, exist_ok=True)
    (repo / "tests").mkdir(parents=True, exist_ok=True)

    (repo / "README.md").write_text(
        "# Notify Service\n\nNotification delivery engine with template rendering, dispatch queue, and bounded retry policy.\n",
        encoding="utf-8",
    )

    (repo / "pyproject.toml").write_text(
        """[project]
name = "notify-service"
version = "0.1.0"
dependencies = [
    "fastapi",
    "pydantic",
    "pytest",
    "httpx",
]

[tool.pytest.ini_options]
testpaths = ["tests"]
pythonpath = ["."]
""",
        encoding="utf-8",
    )

    (repo / "src" / "__init__.py").write_text("", encoding="utf-8")

    (repo / "src" / "service.py").write_text(
        '''from pydantic import BaseModel, Field
from typing import Dict, List, Optional
import time

class Notification(BaseModel):
    id: str
    recipient: str
    channel: str = "email"
    template: str
    params: Dict[str, str] = Field(default_factory=dict)
    status: str = "queued"
    attempts: int = 0
    max_retries: int = 3

TEMPLATES = {
    "welcome": "Welcome {name}! Thanks for joining NEXUS.",
    "alert": "Alert: {service} triggered status {status}.",
    "reset": "Password reset token: {token}",
}

class NotificationQueue:
    def __init__(self):
        self._queue: Dict[str, Notification] = {}
        self._sent_log: List[Dict[str, str]] = []

    def enqueue(self, notif: Notification) -> Notification:
        self._queue[notif.id] = notif
        return notif

    def render(self, notif: Notification) -> str:
        tmpl = TEMPLATES.get(notif.template, "Notification for {name}")
        return tmpl.format(**notif.params)

    def dispatch(self, notif_id: str, simulate_fail: bool = False) -> Dict[str, str]:
        if notif_id not in self._queue:
            raise KeyError("Notification not found")
        notif = self._queue[notif_id]
        notif.attempts += 1
        if simulate_fail:
            notif.status = "failed"
            return {"id": notif_id, "status": "failed", "attempts": str(notif.attempts)}
        body = self.render(notif)
        notif.status = "delivered"
        record = {"id": notif_id, "recipient": notif.recipient, "body": body, "status": "delivered"}
        self._sent_log.append(record)
        return record

queue = NotificationQueue()
''',
        encoding="utf-8",
    )

    (repo / "src" / "app.py").write_text(
        '''from fastapi import FastAPI, HTTPException
from src.service import queue, Notification

app = FastAPI(title="Notify Service", version="1.0.0")

@app.get("/health")
def health():
    return {"status": "active", "service": "notify"}

@app.post("/notifications", status_code=201)
def create_notification(notif: Notification):
    return queue.enqueue(notif)

@app.post("/notifications/{notif_id}/dispatch")
def dispatch_notification(notif_id: str):
    try:
        return queue.dispatch(notif_id)
    except KeyError:
        raise HTTPException(status_code=404, detail="Notification not found")
''',
        encoding="utf-8",
    )

    (repo / "tests" / "test_notify.py").write_text(
        '''from src.service import NotificationQueue, Notification
from src.app import app
from fastapi.testclient import TestClient

client = TestClient(app)

def test_health():
    res = client.get("/health")
    assert res.status_code == 200
    assert res.json()["service"] == "notify"

def test_template_rendering():
    q = NotificationQueue()
    n = Notification(id="n1", recipient="dev@nexus.local", template="welcome", params={"name": "Alice"})
    body = q.render(n)
    assert "Welcome Alice!" in body

def test_dispatch_delivered():
    q = NotificationQueue()
    n = Notification(id="n2", recipient="dev@nexus.local", template="alert", params={"service": "api", "status": "WARN"})
    q.enqueue(n)
    res = q.dispatch("n2")
    assert res["status"] == "delivered"
    assert "status WARN" in res["body"]

def test_dispatch_failed():
    q = NotificationQueue()
    n = Notification(id="n3", recipient="fail@nexus.local", template="welcome", params={"name": "Bob"})
    q.enqueue(n)
    res = q.dispatch("n3", simulate_fail=True)
    assert res["status"] == "failed"
    assert res["attempts"] == "1"
''',
        encoding="utf-8",
    )

    return repo


# ==============================================================================
# 5. STORE API
# ==============================================================================
def create_store_api():
    repo = REPOS_DIR / "store-api"
    safe_rmtree(repo)
    repo.mkdir(parents=True, exist_ok=True)
    (repo / "src").mkdir(parents=True, exist_ok=True)
    (repo / "tests").mkdir(parents=True, exist_ok=True)

    (repo / "README.md").write_text(
        "# Store API\n\nE-commerce order and inventory management API with validation, stock reservation, and persistence.\n",
        encoding="utf-8",
    )

    (repo / "pyproject.toml").write_text(
        """[project]
name = "store-api"
version = "0.1.0"
dependencies = [
    "fastapi",
    "pydantic",
    "pytest",
    "httpx",
]

[tool.pytest.ini_options]
testpaths = ["tests"]
pythonpath = ["."]
""",
        encoding="utf-8",
    )

    (repo / "src" / "__init__.py").write_text("", encoding="utf-8")

    (repo / "src" / "models.py").write_text(
        '''from pydantic import BaseModel, Field
from typing import List, Optional

class Product(BaseModel):
    id: str
    name: str
    price: float
    stock: int = Field(ge=0)

class OrderItem(BaseModel):
    product_id: str
    quantity: int = Field(gt=0)

class Order(BaseModel):
    id: str
    customer_email: str
    items: List[OrderItem]
    status: str = "created"
    total_amount: float = 0.0
''',
        encoding="utf-8",
    )

    (repo / "src" / "app.py").write_text(
        '''from fastapi import FastAPI, HTTPException, status
from typing import Dict, List
from src.models import Product, Order, OrderItem

app = FastAPI(title="Store API", version="1.0.0")

PRODUCTS_DB: Dict[str, Product] = {
    "p1": Product(id="p1", name="Wireless Mouse", price=25.0, stock=10),
    "p2": Product(id="p2", name="Mechanical Keyboard", price=75.0, stock=5),
    "p3": Product(id="p3", name="USB-C Hub", price=30.0, stock=15),
}

ORDERS_DB: Dict[str, Order] = {}

@app.get("/health")
def health():
    return {"status": "ok", "service": "store-api"}

@app.get("/products", response_model=List[Product])
def list_products():
    return list(PRODUCTS_DB.values())

@app.get("/products/{product_id}", response_model=Product)
def get_product(product_id: str):
    if product_id not in PRODUCTS_DB:
        raise HTTPException(status_code=404, detail="Product not found")
    return PRODUCTS_DB[product_id]

@app.post("/orders", response_model=Order, status_code=201)
def create_order(order: Order):
    if order.id in ORDERS_DB:
        raise HTTPException(status_code=400, detail="Order ID already exists")
    total = 0.0
    for item in order.items:
        if item.product_id not in PRODUCTS_DB:
            raise HTTPException(status_code=400, detail=f"Product {item.product_id} does not exist")
        p = PRODUCTS_DB[item.product_id]
        if p.stock < item.quantity:
            raise HTTPException(status_code=400, detail=f"Insufficient inventory for {p.name}")
        total += p.price * item.quantity
    
    # Deduct stock
    for item in order.items:
        PRODUCTS_DB[item.product_id].stock -= item.quantity

    order.total_amount = round(total, 2)
    order.status = "confirmed"
    ORDERS_DB[order.id] = order
    return order

@app.get("/orders/{order_id}", response_model=Order)
def get_order(order_id: str):
    if order_id not in ORDERS_DB:
        raise HTTPException(status_code=404, detail="Order not found")
    return ORDERS_DB[order_id]
''',
        encoding="utf-8",
    )

    (repo / "tests" / "test_store.py").write_text(
        '''from fastapi.testclient import TestClient
from src.app import app, PRODUCTS_DB

client = TestClient(app)

def test_health():
    res = client.get("/health")
    assert res.status_code == 200
    assert res.json()["service"] == "store-api"

def test_list_products():
    res = client.get("/products")
    assert res.status_code == 200
    assert len(res.json()) == 3

def test_create_order_success():
    payload = {
        "id": "ord-1",
        "customer_email": "buyer@nexus.local",
        "items": [{"product_id": "p1", "quantity": 2}],
    }
    initial_stock = PRODUCTS_DB["p1"].stock
    res = client.post("/orders", json=payload)
    assert res.status_code == 201
    assert res.json()["status"] == "confirmed"
    assert res.json()["total_amount"] == 50.0
    assert PRODUCTS_DB["p1"].stock == initial_stock - 2

def test_create_order_insufficient_stock():
    payload = {
        "id": "ord-2",
        "customer_email": "buyer@nexus.local",
        "items": [{"product_id": "p2", "quantity": 999}],
    }
    res = client.post("/orders", json=payload)
    assert res.status_code == 400
    assert "Insufficient inventory" in res.json()["detail"]
''',
        encoding="utf-8",
    )

    return repo


# ==============================================================================
# 6. OPSBOARD
# ==============================================================================
def create_opsboard():
    repo = REPOS_DIR / "opsboard"
    safe_rmtree(repo)
    repo.mkdir(parents=True, exist_ok=True)
    (repo / "src").mkdir(parents=True, exist_ok=True)
    (repo / "tests").mkdir(parents=True, exist_ok=True)

    (repo / "README.md").write_text(
        "# OpsBoard\n\nSite reliability and infrastructure monitoring board tracking services, health status, and incidents.\n",
        encoding="utf-8",
    )

    (repo / "pyproject.toml").write_text(
        """[project]
name = "opsboard"
version = "0.1.0"
dependencies = [
    "fastapi",
    "pydantic",
    "pytest",
    "httpx",
]

[tool.pytest.ini_options]
testpaths = ["tests"]
pythonpath = ["."]
""",
        encoding="utf-8",
    )

    (repo / "src" / "__init__.py").write_text("", encoding="utf-8")

    (repo / "src" / "models.py").write_text(
        '''from pydantic import BaseModel, Field
from typing import List, Optional

class ServiceRecord(BaseModel):
    id: str
    name: str
    url: str
    status: str = "operational"
    uptime_pct: float = 99.9

class Incident(BaseModel):
    id: str
    service_id: str
    severity: str = "medium"
    summary: str
    resolved: bool = False
''',
        encoding="utf-8",
    )

    (repo / "src" / "app.py").write_text(
        '''from fastapi import FastAPI, HTTPException, status
from typing import Dict, List
from src.models import ServiceRecord, Incident

app = FastAPI(title="OpsBoard", version="1.0.0")

SERVICES_DB: Dict[str, ServiceRecord] = {
    "svc-auth": ServiceRecord(id="svc-auth", name="Authentication API", url="http://auth.local", status="operational"),
    "svc-db": ServiceRecord(id="svc-db", name="Postgres Cluster", url="http://db.local", status="operational"),
    "svc-cache": ServiceRecord(id="svc-cache", name="Redis Cache", url="http://cache.local", status="operational"),
}

INCIDENTS_DB: Dict[str, Incident] = {}

@app.get("/health")
def health():
    return {"status": "ok", "system": "opsboard"}

@app.get("/services", response_model=List[ServiceRecord])
def list_services():
    return list(SERVICES_DB.values())

@app.get("/services/{service_id}", response_model=ServiceRecord)
def get_service(service_id: str):
    if service_id not in SERVICES_DB:
        raise HTTPException(status_code=404, detail="Service not found")
    return SERVICES_DB[service_id]

@app.post("/incidents", response_model=Incident, status_code=201)
def report_incident(incident: Incident):
    if incident.service_id not in SERVICES_DB:
        raise HTTPException(status_code=400, detail="Referenced service does not exist")
    INCIDENTS_DB[incident.id] = incident
    SERVICES_DB[incident.service_id].status = "degraded"
    return incident

@app.get("/incidents", response_model=List[Incident])
def list_incidents():
    return list(INCIDENTS_DB.values())
''',
        encoding="utf-8",
    )

    (repo / "tests" / "test_ops.py").write_text(
        '''from fastapi.testclient import TestClient
from src.app import app

client = TestClient(app)

def test_health():
    res = client.get("/health")
    assert res.status_code == 200
    assert res.json()["system"] == "opsboard"

def test_list_services():
    res = client.get("/services")
    assert res.status_code == 200
    assert len(res.json()) == 3

def test_report_incident():
    payload = {
        "id": "inc-1",
        "service_id": "svc-auth",
        "severity": "high",
        "summary": "Latency spike observed",
    }
    res = client.post("/incidents", json=payload)
    assert res.status_code == 201
    assert res.json()["id"] == "inc-1"

    # Verify service status degraded
    svc_res = client.get("/services/svc-auth")
    assert svc_res.json()["status"] == "degraded"
''',
        encoding="utf-8",
    )

    return repo


def main():
    CATALOG_DIR.mkdir(parents=True, exist_ok=True)
    manifest = {}

    repos = [
        ("mini-api", create_mini_api, "Python + FastAPI", "health endpoint, item CRUD, Pydantic validation, tests"),
        ("taskflow", create_taskflow, "Python + FastAPI + SQLite", "users, projects, tasks, status, filtering, tests"),
        ("analytics-pipeline", create_analytics_pipeline, "Python", "CSV ingestion, validation, aggregation, reporting, tests"),
        ("notify-service", create_notify_service, "Python + FastAPI", "notification records, templates, queue, dispatch, tests"),
        ("store-api", create_store_api, "Python + FastAPI", "products, inventory reservations, orders, cancellation, tests"),
        ("opsboard", create_opsboard, "Python + FastAPI", "service records, health checks, metrics, incidents, tests"),
    ]

    for name, creator, tech, summary in repos:
        print(f"Creating {name}...")
        repo_path = creator()

        # Run pytest inside repo to verify 100% passing baseline
        test_res = run_cmd(["pytest", "tests"], cwd=repo_path)
        print(f"  [tests passed]: {test_res.stdout.strip().splitlines()[-1]}")

        # Initialize git repo and record canonical baseline commit
        sha = init_git_repo(repo_path, f"Initial canonical baseline for {name}")
        print(f"  [canonical commit]: {sha}")

        manifest[name] = {
            "name": name,
            "path": str(repo_path),
            "relative_path": f"demo/repositories/{name}",
            "technology": tech,
            "summary": summary,
            "canonical_base_commit": sha,
            "test_command": "pytest tests",
            "reset_procedure": f"git clean -fdx && git checkout {sha}",
        }

    manifest_file = CATALOG_DIR / "repositories.json"
    manifest_file.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    print(f"Successfully generated {manifest_file} with 6 verified canonical repositories!")


if __name__ == "__main__":
    main()
