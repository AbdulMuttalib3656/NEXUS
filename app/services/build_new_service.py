"""Build New orchestration service for NEXUS.

Converts natural-language project descriptions into physically existing,
fully-formed software projects with Git versioning, source files, automated tests,
Docker support, and lifecycle verification.

Supports multiple domain project archetypes (Finance/Expense Analytics,
Inventory/Orders, Log/Data Processing, Task Management, General APIs)
with multi-module architectures and comprehensive tests.
"""

from __future__ import annotations

import re
from pathlib import Path
from uuid import uuid4

from git import Repo

from app.observability.logger import get_logger
from app.schemas.mission import MissionCreateRequest, RepositorySourceSchema
from app.services.mission_service import MissionService

_log = get_logger("app.services.build_new_service")
ROOT = Path(__file__).resolve().parent.parent.parent
BUILDS_DIR = ROOT / "builds"


def _slugify(text: str) -> str:
    slug = re.sub(r"[^\w\s-]", "", text.lower()).strip()
    slug = re.sub(r"[-\s]+", "-", slug)
    return slug[:30] or "new-project"


class BuildNewService:
    """Orchestrates creation of brand-new software projects from natural language."""

    def __init__(self, mission_service: MissionService | None = None) -> None:
        self.mission_service = mission_service or MissionService()
        BUILDS_DIR.mkdir(parents=True, exist_ok=True)

    def scaffold_project(
        self,
        description: str,
        project_name: str | None = None,
        criteria: list[str] | None = None,
    ) -> Path:
        """Create physical directory, source files, tests, and Git repository on disk."""
        name = project_name or _slugify(description)
        uid = uuid4().hex[:6]
        project_dir = BUILDS_DIR / f"{name}_{uid}"
        project_dir.mkdir(parents=True, exist_ok=True)

        (project_dir / "src").mkdir(parents=True, exist_ok=True)
        (project_dir / "tests").mkdir(parents=True, exist_ok=True)

        # 1. Base files common to all project archetypes
        self._write_base_configs(project_dir, name, description, criteria)

        # 2. Select and scaffold domain archetype
        desc_lower = (description + " " + (project_name or "")).lower()

        if any(w in desc_lower for w in ("inventory", "order", "product", "warehouse", "store-api", "fulfillment")):
            self._scaffold_inventory_order_api(project_dir, name)
        elif any(w in desc_lower for w in ("log", "ingest", "parser", "pipeline", "stream", "event", "telemetry")):
            self._scaffold_log_processing_service(project_dir, name)
        elif any(w in desc_lower for w in ("task", "todo", "issue", "ticket", "board", "taskflow")):
            self._scaffold_task_management_api(project_dir, name)
        elif any(w in desc_lower for w in ("expense", "finance", "budget", "transaction", "analytics")):
            self._scaffold_expense_analytics_api(project_dir, name)
        else:
            self._scaffold_general_resource_api(project_dir, name)

        # 3. Initialize Git repository with initial commit checkpoint
        repo = Repo.init(str(project_dir))
        repo.config_writer().set_value("user", "name", "NEXUS Orchestrator").release()
        repo.config_writer().set_value("user", "email", "orchestrator@nexus.local").release()
        repo.git.add(A=True)
        repo.index.commit("Initial project scaffolding by NEXUS")

        return project_dir

    def _write_base_configs(
        self,
        project_dir: Path,
        name: str,
        description: str,
        criteria: list[str] | None,
    ) -> None:
        (project_dir / "README.md").write_text(
            f"# {name.title()}\n\n"
            f"Autonomous software project engineered by NEXUS Orchestrator.\n\n"
            f"## Requirement Specification\n{description}\n\n"
            f"## Verification Criteria\n"
            + "\n".join(f"- {c}" for c in (criteria or ["All automated tests pass"]))
            + "\n\n"
            f"## Architecture & Design\n"
            f"- Multi-module service design with decoupled models, business logic, and API routes\n"
            f"- Comprehensive automated test coverage (`pytest`)\n"
            f"- Docker container deployment support\n\n"
            f"## Running Tests\n```bash\npytest tests/\n```\n",
            encoding="utf-8",
        )

        (project_dir / "pyproject.toml").write_text(
            f'''[project]
name = "{name}"
version = "0.1.0"
description = "Autonomous project engineered by NEXUS"
dependencies = [
    "fastapi",
    "pydantic",
    "pytest",
    "httpx",
]

[tool.pytest.ini_options]
testpaths = ["tests"]
pythonpath = [".", "src"]
''',
            encoding="utf-8",
        )

        (project_dir / "requirements.txt").write_text(
            "fastapi>=0.100.0\n"
            "pydantic>=2.0.0\n"
            "pytest>=7.0.0\n"
            "httpx>=0.24.0\n",
            encoding="utf-8",
        )

        (project_dir / "Dockerfile").write_text(
            '''FROM python:3.11-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .
EXPOSE 8000
CMD ["uvicorn", "src.app:app", "--host", "0.0.0.0", "--port", "8000"]
''',
            encoding="utf-8",
        )

        (project_dir / "src" / "__init__.py").write_text("", encoding="utf-8")
        (project_dir / "tests" / "__init__.py").write_text("", encoding="utf-8")

    # ---------------------------------------------------------------------------
    # Archetype A: Personal Finance & Expense Analytics Platform
    # ---------------------------------------------------------------------------
    def _scaffold_expense_analytics_api(self, project_dir: Path, name: str) -> None:
        (project_dir / "src" / "models.py").write_text(
            '''from pydantic import BaseModel, Field
from typing import List, Optional
from enum import Enum

class TransactionType(str, Enum):
    EXPENSE = "expense"
    INCOME = "income"

class User(BaseModel):
    id: str
    name: str
    email: str

class Category(BaseModel):
    id: str
    name: str
    budget_limit: float = 1000.0

class Transaction(BaseModel):
    id: str
    user_id: str
    category: str
    amount: float = Field(gt=0, description="Amount must be positive")
    description: str = ""
    month: str = "2026-10"
    type: TransactionType = TransactionType.EXPENSE

class MonthlySummary(BaseModel):
    month: str
    total_income: float
    total_expense: float
    net_savings: float
    transaction_count: int
    category_breakdown: dict[str, float]

class SpendingTrend(BaseModel):
    category: str
    total_spent: float
    budget_limit: float
    utilization_pct: float
''',
            encoding="utf-8",
        )

        (project_dir / "src" / "analytics.py").write_text(
            '''from typing import List, Dict
from src.models import Transaction, MonthlySummary, TransactionType, SpendingTrend, Category

class AnalyticsEngine:
    """Computes financial aggregations, monthly reports, and category breakdowns."""

    @staticmethod
    def compute_monthly_summary(transactions: List[Transaction], month: str) -> MonthlySummary:
        filtered = [t for t in transactions if t.month == month]
        total_income = sum(t.amount for t in filtered if t.type == TransactionType.INCOME)
        total_expense = sum(t.amount for t in filtered if t.type == TransactionType.EXPENSE)
        
        breakdown: Dict[str, float] = {}
        for t in filtered:
            if t.type == TransactionType.EXPENSE:
                breakdown[t.category] = breakdown.get(t.category, 0.0) + t.amount

        return MonthlySummary(
            month=month,
            total_income=round(total_income, 2),
            total_expense=round(total_expense, 2),
            net_savings=round(total_income - total_expense, 2),
            transaction_count=len(filtered),
            category_breakdown=breakdown,
        )

    @staticmethod
    def compute_category_trends(
        transactions: List[Transaction], categories: List[Category]
    ) -> List[SpendingTrend]:
        cat_map = {c.name: c.budget_limit for c in categories}
        spent: Dict[str, float] = {}
        for t in transactions:
            if t.type == TransactionType.EXPENSE:
                spent[t.category] = spent.get(t.category, 0.0) + t.amount

        trends = []
        for cat_name, limit in cat_map.items():
            amount = spent.get(cat_name, 0.0)
            utilization = round((amount / limit * 100.0) if limit > 0 else 0.0, 1)
            trends.append(
                SpendingTrend(
                    category=cat_name,
                    total_spent=round(amount, 2),
                    budget_limit=limit,
                    utilization_pct=utilization,
                )
            )
        return sorted(trends, key=lambda x: x.total_spent, reverse=True)
''',
            encoding="utf-8",
        )

        (project_dir / "src" / "transactions.py").write_text(
            '''from typing import List, Dict, Optional
from src.models import Transaction, User, Category

class TransactionStore:
    """Manages transactional records with in-memory persistence and query filtering."""

    def __init__(self) -> None:
        self.users: Dict[str, User] = {
            "u-1": User(id="u-1", name="Alice Chen", email="alice@example.com"),
            "u-2": User(id="u-2", name="Bob Martin", email="bob@example.com"),
        }
        self.categories: Dict[str, Category] = {
            "c-1": Category(id="c-1", name="Groceries", budget_limit=600.0),
            "c-2": Category(id="c-2", name="Utilities", budget_limit=300.0),
            "c-3": Category(id="c-3", name="Entertainment", budget_limit=250.0),
        }
        self.transactions: Dict[str, Transaction] = {
            "tx-1": Transaction(id="tx-1", user_id="u-1", category="Groceries", amount=124.50, description="Supermarket run", month="2026-10"),
            "tx-2": Transaction(id="tx-2", user_id="u-1", category="Utilities", amount=89.00, description="Electric bill", month="2026-10"),
            "tx-3": Transaction(id="tx-3", user_id="u-2", category="Entertainment", amount=45.00, description="Cinema tickets", month="2026-10"),
        }

    def list_transactions(self, user_id: Optional[str] = None, category: Optional[str] = None) -> List[Transaction]:
        res = list(self.transactions.values())
        if user_id:
            res = [t for t in res if t.user_id == user_id]
        if category:
            res = [t for t in res if t.category.lower() == category.lower()]
        return res

    def add_transaction(self, tx: Transaction) -> Transaction:
        self.transactions[tx.id] = tx
        return tx
''',
            encoding="utf-8",
        )

        (project_dir / "src" / "app.py").write_text(
            f'''from fastapi import FastAPI, HTTPException, status, Query
from typing import List, Optional
from src.models import Transaction, MonthlySummary, SpendingTrend, User, Category
from src.analytics import AnalyticsEngine
from src.transactions import TransactionStore

app = FastAPI(title="{name.title()}", version="1.0.0")
store = TransactionStore()

@app.get("/health")
def health():
    return {{"status": "healthy", "service": "{name}", "version": "1.0.0"}}

@app.get("/users", response_model=List[User])
def list_users():
    return list(store.users.values())

@app.get("/categories", response_model=List[Category])
def list_categories():
    return list(store.categories.values())

@app.get("/transactions", response_model=List[Transaction])
def list_transactions(
    user_id: Optional[str] = Query(default=None),
    category: Optional[str] = Query(default=None),
):
    return store.list_transactions(user_id=user_id, category=category)

@app.post("/transactions", response_model=Transaction, status_code=201)
def create_transaction(tx: Transaction):
    if tx.id in store.transactions:
        raise HTTPException(status_code=400, detail="Transaction ID already exists")
    if tx.user_id not in store.users:
        raise HTTPException(status_code=404, detail="User not found")
    return store.add_transaction(tx)

@app.get("/analytics/monthly", response_model=MonthlySummary)
def monthly_summary(month: str = Query(default="2026-10")):
    all_txs = list(store.transactions.values())
    return AnalyticsEngine.compute_monthly_summary(all_txs, month)

@app.get("/analytics/trends", response_model=List[SpendingTrend])
def spending_trends():
    all_txs = list(store.transactions.values())
    cats = list(store.categories.values())
    return AnalyticsEngine.compute_category_trends(all_txs, cats)
''',
            encoding="utf-8",
        )

        (project_dir / "tests" / "test_api.py").write_text(
            f'''from fastapi.testclient import TestClient
from src.app import app

client = TestClient(app)

def test_health_endpoint():
    res = client.get("/health")
    assert res.status_code == 200
    data = res.json()
    assert data["status"] == "healthy"
    assert data["service"] == "{name}"

def test_list_users_and_categories():
    users_res = client.get("/users")
    assert users_res.status_code == 200
    assert len(users_res.json()) >= 2

    cats_res = client.get("/categories")
    assert cats_res.status_code == 200
    assert len(cats_res.json()) >= 3

def test_create_and_filter_transactions():
    payload = {{
        "id": "tx-test-99",
        "user_id": "u-1",
        "category": "Groceries",
        "amount": 75.25,
        "description": "Weekly essentials",
        "month": "2026-10",
        "type": "expense"
    }}
    res = client.post("/transactions", json=payload)
    assert res.status_code == 201
    assert res.json()["amount"] == 75.25

    # Filter by user
    filter_res = client.get("/transactions?user_id=u-1")
    assert filter_res.status_code == 200
    assert any(t["id"] == "tx-test-99" for t in filter_res.json())

def test_monthly_analytics_summary():
    res = client.get("/analytics/monthly?month=2026-10")
    assert res.status_code == 200
    data = res.json()
    assert data["month"] == "2026-10"
    assert data["total_expense"] > 0
    assert "Groceries" in data["category_breakdown"]

def test_category_spending_trends():
    res = client.get("/analytics/trends")
    assert res.status_code == 200
    trends = res.json()
    assert len(trends) >= 3
    assert any(t["category"] == "Groceries" for t in trends)
''',
            encoding="utf-8",
        )

        (project_dir / "tests" / "test_analytics.py").write_text(
            '''from src.models import Transaction, Category, TransactionType
from src.analytics import AnalyticsEngine

def test_analytics_engine_monthly_calculation():
    txs = [
        Transaction(id="t1", user_id="u1", category="Food", amount=50.0, month="2026-10", type=TransactionType.EXPENSE),
        Transaction(id="t2", user_id="u1", category="Food", amount=30.0, month="2026-10", type=TransactionType.EXPENSE),
        Transaction(id="t3", user_id="u1", category="Salary", amount=500.0, month="2026-10", type=TransactionType.INCOME),
    ]
    summary = AnalyticsEngine.compute_monthly_summary(txs, "2026-10")
    assert summary.total_income == 500.0
    assert summary.total_expense == 80.0
    assert summary.net_savings == 420.0
    assert summary.category_breakdown["Food"] == 80.0

def test_analytics_spending_trends():
    cats = [Category(id="c1", name="Food", budget_limit=100.0)]
    txs = [Transaction(id="t1", user_id="u1", category="Food", amount=75.0, month="2026-10", type=TransactionType.EXPENSE)]
    trends = AnalyticsEngine.compute_category_trends(txs, cats)
    assert len(trends) == 1
    assert trends[0].utilization_pct == 75.0
''',
            encoding="utf-8",
        )

    # ---------------------------------------------------------------------------
    # Archetype B: Inventory & Order Management API
    # ---------------------------------------------------------------------------
    def _scaffold_inventory_order_api(self, project_dir: Path, name: str) -> None:
        (project_dir / "src" / "models.py").write_text(
            '''from pydantic import BaseModel, Field
from typing import List, Optional
from enum import Enum

class OrderStatus(str, Enum):
    PENDING = "PENDING"
    CONFIRMED = "CONFIRMED"
    SHIPPED = "SHIPPED"
    CANCELLED = "CANCELLED"

class Product(BaseModel):
    id: str
    name: str
    sku: str
    price: float = Field(gt=0)
    stock: int = Field(ge=0)
    reorder_level: int = 5

class OrderItem(BaseModel):
    product_id: str
    quantity: int = Field(gt=0)

class Order(BaseModel):
    id: str
    customer_id: str
    items: List[OrderItem]
    total_amount: float
    status: OrderStatus = OrderStatus.CONFIRMED

class InventoryUpdate(BaseModel):
    quantity_delta: int

class SalesReport(BaseModel):
    total_orders: int
    total_revenue: float
    active_orders: int
    low_stock_products: List[str]
''',
            encoding="utf-8",
        )

        (project_dir / "src" / "inventory.py").write_text(
            '''from typing import Dict, List, Optional
from src.models import Product, OrderItem

class InventoryManager:
    """Manages stock validation, reservations, replenishment, and reorder alerts."""

    def __init__(self) -> None:
        self.products: Dict[str, Product] = {
            "prod-1": Product(id="prod-1", name="Standard Sensor Module", sku="SENS-01", price=45.0, stock=20),
            "prod-2": Product(id="prod-2", name="Controller Board v2", sku="CTRL-02", price=120.0, stock=8),
            "prod-3": Product(id="prod-3", name="Fiber Cable 5m", sku="CABL-05", price=15.0, stock=3),
        }

    def check_and_reserve(self, items: List[OrderItem]) -> bool:
        # Verify availability for all items
        for item in items:
            p = self.products.get(item.product_id)
            if not p or p.stock < item.quantity:
                return False
        # Deduct atomically
        for item in items:
            self.products[item.product_id].stock -= item.quantity
        return True

    def restore_stock(self, items: List[OrderItem]) -> None:
        for item in items:
            if item.product_id in self.products:
                self.products[item.product_id].stock += item.quantity

    def replenish(self, product_id: str, delta: int) -> Optional[Product]:
        if product_id not in self.products:
            return None
        self.products[product_id].stock += delta
        return self.products[product_id]

    def get_low_stock(self) -> List[Product]:
        return [p for p in self.products.values() if p.stock <= p.reorder_level]
''',
            encoding="utf-8",
        )

        (project_dir / "src" / "orders.py").write_text(
            '''from typing import Dict, List, Optional
from src.models import Order, OrderItem, OrderStatus, Product
from src.inventory import InventoryManager

class OrderProcessor:
    """Processes customer orders, coordinates stock reservation, and manages order lifecycle."""

    def __init__(self, inventory: InventoryManager) -> None:
        self.inventory = inventory
        self.orders: Dict[str, Order] = {
            "ord-1": Order(
                id="ord-1",
                customer_id="cust-101",
                items=[OrderItem(product_id="prod-1", quantity=2)],
                total_amount=90.0,
                status=OrderStatus.CONFIRMED,
            )
        }

    def place_order(self, order_id: str, customer_id: str, items: List[OrderItem]) -> Optional[Order]:
        if order_id in self.orders:
            return None
        
        # Calculate total price
        total = 0.0
        for it in items:
            p = self.inventory.products.get(it.product_id)
            if not p:
                return None
            total += p.price * it.quantity

        if not self.inventory.check_and_reserve(items):
            return None

        order = Order(
            id=order_id,
            customer_id=customer_id,
            items=items,
            total_amount=round(total, 2),
            status=OrderStatus.CONFIRMED,
        )
        self.orders[order_id] = order
        return order

    def cancel_order(self, order_id: str) -> Optional[Order]:
        order = self.orders.get(order_id)
        if not order or order.status == OrderStatus.CANCELLED:
            return None
        order.status = OrderStatus.CANCELLED
        self.inventory.restore_stock(order.items)
        return order
''',
            encoding="utf-8",
        )

        (project_dir / "src" / "app.py").write_text(
            f'''from fastapi import FastAPI, HTTPException, status
from typing import List, Dict
from src.models import Product, Order, OrderItem, SalesReport, InventoryUpdate
from src.inventory import InventoryManager
from src.orders import OrderProcessor

app = FastAPI(title="{name.title()}", version="1.0.0")

inventory = InventoryManager()
processor = OrderProcessor(inventory)

@app.get("/health")
def health():
    return {{"status": "healthy", "service": "{name}", "version": "1.0.0"}}

@app.get("/products", response_model=List[Product])
def list_products():
    return list(inventory.products.values())

@app.post("/inventory/{{product_id}}/replenish", response_model=Product)
def replenish_stock(product_id: str, update: InventoryUpdate):
    p = inventory.replenish(product_id, update.quantity_delta)
    if not p:
        raise HTTPException(status_code=404, detail="Product not found")
    return p

@app.get("/orders", response_model=List[Order])
def list_orders():
    return list(processor.orders.values())

@app.post("/orders", response_model=Order, status_code=201)
def place_order(order_id: str, customer_id: str, items: List[OrderItem]):
    order = processor.place_order(order_id, customer_id, items)
    if not order:
        raise HTTPException(status_code=400, detail="Insufficient stock or invalid product")
    return order

@app.post("/orders/{{order_id}}/cancel", response_model=Order)
def cancel_order(order_id: str):
    order = processor.cancel_order(order_id)
    if not order:
        raise HTTPException(status_code=400, detail="Order cannot be cancelled")
    return order

@app.get("/reports/sales", response_model=SalesReport)
def sales_report():
    orders = list(processor.orders.values())
    revenue = sum(o.total_amount for o in orders if o.status != "CANCELLED")
    active = sum(1 for o in orders if o.status != "CANCELLED")
    low_stock = [p.name for p in inventory.get_low_stock()]
    return SalesReport(
        total_orders=len(orders),
        total_revenue=round(revenue, 2),
        active_orders=active,
        low_stock_products=low_stock,
    )
''',
            encoding="utf-8",
        )

        (project_dir / "tests" / "test_api.py").write_text(
            f'''from fastapi.testclient import TestClient
from src.app import app

client = TestClient(app)

def test_health_endpoint():
    res = client.get("/health")
    assert res.status_code == 200
    data = res.json()
    assert data["status"] == "healthy"
    assert data["service"] == "{name}"

def test_list_products():
    res = client.get("/products")
    assert res.status_code == 200
    assert len(res.json()) >= 3

def test_place_and_cancel_order():
    order_id = "test-ord-500"
    items = [{{"product_id": "prod-1", "quantity": 1}}]
    
    # Place order
    res = client.post(f"/orders?order_id={{order_id}}&customer_id=c-test", json=items)
    assert res.status_code == 201
    assert res.json()["status"] == "CONFIRMED"

    # Cancel order
    cancel_res = client.post(f"/orders/{{order_id}}/cancel")
    assert cancel_res.status_code == 200
    assert cancel_res.json()["status"] == "CANCELLED"

def test_sales_report():
    res = client.get("/reports/sales")
    assert res.status_code == 200
    data = res.json()
    assert data["total_orders"] >= 1
    assert "Fiber Cable 5m" in data["low_stock_products"]
''',
            encoding="utf-8",
        )

        (project_dir / "tests" / "test_inventory.py").write_text(
            '''from src.inventory import InventoryManager
from src.models import OrderItem

def test_stock_reservation_and_restoration():
    inv = InventoryManager()
    initial_stock = inv.products["prod-1"].stock
    
    # Reserve stock
    assert inv.check_and_reserve([OrderItem(product_id="prod-1", quantity=3)]) is True
    assert inv.products["prod-1"].stock == initial_stock - 3

    # Restore stock
    inv.restore_stock([OrderItem(product_id="prod-1", quantity=3)])
    assert inv.products["prod-1"].stock == initial_stock

def test_insufficient_stock_refusal():
    inv = InventoryManager()
    assert inv.check_and_reserve([OrderItem(product_id="prod-3", quantity=100)]) is False
''',
            encoding="utf-8",
        )

    # ---------------------------------------------------------------------------
    # Archetype C: Log & Analytics Processing Service
    # ---------------------------------------------------------------------------
    def _scaffold_log_processing_service(self, project_dir: Path, name: str) -> None:
        (project_dir / "src" / "models.py").write_text(
            '''from pydantic import BaseModel, Field
from typing import List, Optional, Dict
from enum import Enum

class LogLevel(str, Enum):
    DEBUG = "DEBUG"
    INFO = "INFO"
    WARNING = "WARNING"
    ERROR = "ERROR"
    CRITICAL = "CRITICAL"

class LogEntry(BaseModel):
    id: str
    timestamp: str
    service: str
    level: LogLevel
    message: str
    attributes: Dict[str, str] = Field(default_factory=dict)

class LogIngestBatch(BaseModel):
    entries: List[LogEntry]

class LogSummary(BaseModel):
    total_entries: int
    error_count: int
    error_rate: float
    services_monitored: List[str]
''',
            encoding="utf-8",
        )

        (project_dir / "src" / "parser.py").write_text(
            '''from typing import Dict, Any, Optional
from src.models import LogEntry, LogLevel

class LogParser:
    """Parses incoming structured log records and extracts normalized fields."""

    @staticmethod
    def parse_record(data: Dict[str, Any]) -> Optional[LogEntry]:
        try:
            return LogEntry(
                id=data["id"],
                timestamp=data.get("timestamp", "2026-10-03T12:00:00Z"),
                service=data["service"],
                level=LogLevel(data.get("level", "INFO").upper()),
                message=data["message"],
                attributes=data.get("attributes", {}),
            )
        except Exception:
            return None
''',
            encoding="utf-8",
        )

        (project_dir / "src" / "app.py").write_text(
            f'''from fastapi import FastAPI, HTTPException, status, Query
from typing import List, Optional
from src.models import LogEntry, LogIngestBatch, LogSummary, LogLevel
from src.parser import LogParser

app = FastAPI(title="{name.title()}", version="1.0.0")

STORE: List[LogEntry] = [
    LogEntry(id="l-1", timestamp="2026-10-03T10:00:00Z", service="auth-api", level=LogLevel.INFO, message="User session initialized"),
    LogEntry(id="l-2", timestamp="2026-10-03T10:01:00Z", service="db-proxy", level=LogLevel.ERROR, message="Connection pool exhausted"),
    LogEntry(id="l-3", timestamp="2026-10-03T10:02:00Z", service="gateway", level=LogLevel.WARNING, message="Upstream latency spike: 250ms"),
]

@app.get("/health")
def health():
    return {{"status": "healthy", "service": "{name}", "version": "1.0.0"}}

@app.post("/ingest", status_code=201)
def ingest_logs(batch: LogIngestBatch):
    count = len(batch.entries)
    STORE.extend(batch.entries)
    return {{"ingested": count, "total_logs": len(STORE)}}

@app.get("/logs", response_model=List[LogEntry])
def query_logs(
    service: Optional[str] = Query(default=None),
    level: Optional[str] = Query(default=None),
):
    results = STORE
    if service:
        results = [l for l in results if l.service == service]
    if level:
        results = [l for l in results if l.level == level.upper()]
    return results

@app.get("/metrics/summary", response_model=LogSummary)
def log_summary():
    total = len(STORE)
    errors = sum(1 for l in STORE if l.level in (LogLevel.ERROR, LogLevel.CRITICAL))
    rate = round((errors / total) if total > 0 else 0.0, 4)
    services = sorted(list(set(l.service for l in STORE)))
    return LogSummary(
        total_entries=total,
        error_count=errors,
        error_rate=rate,
        services_monitored=services,
    )
''',
            encoding="utf-8",
        )

        (project_dir / "tests" / "test_api.py").write_text(
            f'''from fastapi.testclient import TestClient
from src.app import app

client = TestClient(app)

def test_health_endpoint():
    res = client.get("/health")
    assert res.status_code == 200
    data = res.json()
    assert data["status"] == "healthy"
    assert data["service"] == "{name}"

def test_ingest_and_query_logs():
    batch = {{
        "entries": [
            {{
                "id": "l-test-1",
                "timestamp": "2026-10-03T11:00:00Z",
                "service": "billing",
                "level": "INFO",
                "message": "Invoice generated"
            }}
        ]
    }}
    ingest_res = client.post("/ingest", json=batch)
    assert ingest_res.status_code == 201

    query_res = client.get("/logs?service=billing")
    assert query_res.status_code == 200
    assert len(query_res.json()) >= 1

def test_metrics_summary():
    res = client.get("/metrics/summary")
    assert res.status_code == 200
    data = res.json()
    assert data["total_entries"] >= 3
    assert data["error_count"] >= 1
''',
            encoding="utf-8",
        )

    # ---------------------------------------------------------------------------
    # Archetype D: Task & Project Management API
    # ---------------------------------------------------------------------------
    def _scaffold_task_management_api(self, project_dir: Path, name: str) -> None:
        (project_dir / "src" / "models.py").write_text(
            '''from pydantic import BaseModel, Field
from typing import List, Optional
from enum import Enum

class TaskPriority(str, Enum):
    LOW = "LOW"
    MEDIUM = "MEDIUM"
    HIGH = "HIGH"
    URGENT = "URGENT"

class TaskStatus(str, Enum):
    TODO = "TODO"
    IN_PROGRESS = "IN_PROGRESS"
    DONE = "DONE"

class User(BaseModel):
    id: str
    name: str
    role: str = "engineer"

class Task(BaseModel):
    id: str
    title: str
    description: str = ""
    assignee_id: Optional[str] = None
    priority: TaskPriority = TaskPriority.MEDIUM
    status: TaskStatus = TaskStatus.TODO

class TaskSummary(BaseModel):
    total_tasks: int
    completed_tasks: int
    completion_rate: float
    urgent_tasks: int
''',
            encoding="utf-8",
        )

        (project_dir / "src" / "tasks.py").write_text(
            '''from typing import List, Dict, Optional
from src.models import Task, TaskStatus, TaskPriority

class TaskManager:
    """Manages task workflows, assignment, and status progressions."""

    def __init__(self) -> None:
        self.tasks: Dict[str, Task] = {
            "t-1": Task(id="t-1", title="Database indexing", assignee_id="u-1", priority=TaskPriority.HIGH, status=TaskStatus.DONE),
            "t-2": Task(id="t-2", title="OAuth2 verification", assignee_id="u-1", priority=TaskPriority.URGENT, status=TaskStatus.IN_PROGRESS),
            "t-3": Task(id="t-3", title="Frontend bundle audit", assignee_id="u-2", priority=TaskPriority.LOW, status=TaskStatus.TODO),
        }

    def list_tasks(self, status: Optional[str] = None, priority: Optional[str] = None) -> List[Task]:
        res = list(self.tasks.values())
        if status:
            res = [t for t in res if t.status == status]
        if priority:
            res = [t for t in res if t.priority == priority]
        return res

    def add_task(self, task: Task) -> Task:
        self.tasks[task.id] = task
        return task

    def update_status(self, task_id: str, new_status: TaskStatus) -> Optional[Task]:
        task = self.tasks.get(task_id)
        if not task:
            return None
        task.status = new_status
        return task
''',
            encoding="utf-8",
        )

        (project_dir / "src" / "app.py").write_text(
            f'''from fastapi import FastAPI, HTTPException, status, Query
from typing import List, Optional
from src.models import Task, TaskSummary, TaskStatus, TaskPriority
from src.tasks import TaskManager

app = FastAPI(title="{name.title()}", version="1.0.0")
manager = TaskManager()

@app.get("/health")
def health():
    return {{"status": "healthy", "service": "{name}", "version": "1.0.0"}}

@app.get("/tasks", response_model=List[Task])
def list_tasks(
    status: Optional[str] = Query(default=None),
    priority: Optional[str] = Query(default=None),
):
    return manager.list_tasks(status=status, priority=priority)

@app.post("/tasks", response_model=Task, status_code=201)
def create_task(task: Task):
    if task.id in manager.tasks:
        raise HTTPException(status_code=400, detail="Task ID exists")
    return manager.add_task(task)

@app.patch("/tasks/{{task_id}}/status", response_model=Task)
def update_task_status(task_id: str, new_status: TaskStatus):
    task = manager.update_status(task_id, new_status)
    if not task:
        raise HTTPException(status_code=404, detail="Task not found")
    return task

@app.get("/tasks/summary", response_model=TaskSummary)
def task_summary():
    tasks = list(manager.tasks.values())
    total = len(tasks)
    done = sum(1 for t in tasks if t.status == TaskStatus.DONE)
    urgent = sum(1 for t in tasks if t.priority == TaskPriority.URGENT)
    return TaskSummary(
        total_tasks=total,
        completed_tasks=done,
        completion_rate=round((done / total) if total > 0 else 0.0, 2),
        urgent_tasks=urgent,
    )
''',
            encoding="utf-8",
        )

        (project_dir / "tests" / "test_api.py").write_text(
            f'''from fastapi.testclient import TestClient
from src.app import app

client = TestClient(app)

def test_health_endpoint():
    res = client.get("/health")
    assert res.status_code == 200
    data = res.json()
    assert data["status"] == "healthy"
    assert data["service"] == "{name}"

def test_list_and_create_tasks():
    res = client.get("/tasks")
    assert res.status_code == 200
    assert len(res.json()) >= 3

    payload = {{
        "id": "t-new",
        "title": "Validate endpoint",
        "description": "Integration check",
        "priority": "MEDIUM",
        "status": "TODO"
    }}
    post_res = client.post("/tasks", json=payload)
    assert post_res.status_code == 201

def test_task_status_transition():
    res = client.patch("/tasks/t-3/status?new_status=DONE")
    assert res.status_code == 200
    assert res.json()["status"] == "DONE"

def test_task_summary():
    res = client.get("/tasks/summary")
    assert res.status_code == 200
    data = res.json()
    assert data["total_tasks"] >= 3
''',
            encoding="utf-8",
        )

    # ---------------------------------------------------------------------------
    # Archetype E: General / Default Resource API
    # ---------------------------------------------------------------------------
    def _scaffold_general_resource_api(self, project_dir: Path, name: str) -> None:
        (project_dir / "src" / "models.py").write_text(
            '''from pydantic import BaseModel, Field
from typing import List, Optional

class ResourceItem(BaseModel):
    id: str
    title: str
    category: str = "general"
    status: str = "active"
    metadata_tags: List[str] = Field(default_factory=list)

class SummaryReport(BaseModel):
    total_count: int
    active_count: int
    categories: List[str]
''',
            encoding="utf-8",
        )

        (project_dir / "src" / "app.py").write_text(
            f'''from fastapi import FastAPI, HTTPException, status
from typing import List, Dict
from src.models import ResourceItem, SummaryReport

app = FastAPI(title="{name.title()}", version="1.0.0")

DB: Dict[str, ResourceItem] = {{
    "item-1": ResourceItem(id="item-1", title="Primary Resource", category="core", status="active"),
    "item-2": ResourceItem(id="item-2", title="Secondary Module", category="support", status="active"),
}}

@app.get("/health")
def health():
    return {{"status": "healthy", "service": "{name}", "version": "1.0.0"}}

@app.get("/items", response_model=List[ResourceItem])
def list_items():
    return list(DB.values())

@app.get("/items/{{item_id}}", response_model=ResourceItem)
def get_item(item_id: str):
    if item_id not in DB:
        raise HTTPException(status_code=404, detail="Item not found")
    return DB[item_id]

@app.post("/items", response_model=ResourceItem, status_code=201)
def create_item(item: ResourceItem):
    if item.id in DB:
        raise HTTPException(status_code=400, detail="Item ID already exists")
    DB[item.id] = item
    return item

@app.get("/summary", response_model=SummaryReport)
def get_summary():
    items = list(DB.values())
    active = [it for it in items if it.status == "active"]
    cats = list(set(it.category for it in items))
    return SummaryReport(total_count=len(items), active_count=len(active), categories=cats)
''',
            encoding="utf-8",
        )

        (project_dir / "tests" / "test_api.py").write_text(
            f'''from fastapi.testclient import TestClient
from src.app import app

client = TestClient(app)

def test_health_endpoint():
    res = client.get("/health")
    assert res.status_code == 200
    data = res.json()
    assert data["status"] == "healthy"
    assert data["service"] == "{name}"

def test_list_items():
    res = client.get("/items")
    assert res.status_code == 200
    assert len(res.json()) >= 2

def test_create_and_get_item():
    payload = {{"id": "test-new", "title": "Automated Unit Test", "category": "testing", "status": "active"}}
    create_res = client.post("/items", json=payload)
    assert create_res.status_code == 201
    
    get_res = client.get("/items/test-new")
    assert get_res.status_code == 200
    assert get_res.json()["title"] == "Automated Unit Test"

def test_summary_report():
    res = client.get("/summary")
    assert res.status_code == 200
    assert res.json()["total_count"] >= 2
''',
            encoding="utf-8",
        )

    def launch_build_new(
        self,
        description: str,
        project_name: str | None = None,
        criteria: list[str] | None = None,
        provider: str = "groq",
        model: str | None = None,
    ) -> tuple[str, Path]:
        """Scaffold project and initiate autonomous NEXUS mission against it."""
        acceptance_criteria = criteria or [
            "Project contains working source code, tests, and configuration",
            "Health endpoint returns 200 OK with version metadata",
            "Core CRUD and summary functionality operate as specified",
            "All automated pytest unit tests pass with zero failures",
        ]

        project_dir = self.scaffold_project(
            description=description,
            project_name=project_name,
            criteria=acceptance_criteria,
        )

        req = MissionCreateRequest(
            title=f"Build New: {project_name or _slugify(description)}",
            mode="BUILD_NEW",
            spec_text=description,
            acceptance_criteria=acceptance_criteria,
            repository_source=RepositorySourceSchema(
                type="local_path",
                path=str(project_dir),
            ),
            provider=provider,
            model=model,
            max_steps=15,
            config_overrides={
                "build_new": True,
                "project_path": str(project_dir),
            },
        )

        mission_resp = self.mission_service.create_mission(req)
        return mission_resp.mission_id, project_dir
