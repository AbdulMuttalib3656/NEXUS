"""
Sets up the 3 real benchmark repositories and hidden test suites.

Repositories:
1. benchmarks/repos/auth_service
2. benchmarks/repos/rate_limiter
3. benchmarks/repos/data_pipeline

Hidden Tests:
benchmarks/hidden_tests/auth/test_hidden_auth.py
benchmarks/hidden_tests/ratelimit/test_hidden_ratelimit.py
benchmarks/hidden_tests/pipeline/test_hidden_pipeline.py
"""

import json
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
REPOS_DIR = ROOT / "benchmarks" / "repos"
HIDDEN_DIR = ROOT / "benchmarks" / "hidden_tests"


def run_git(args: list[str], cwd: Path) -> str:
    res = subprocess.run(["git"] + args, cwd=str(cwd), capture_output=True, text=True, check=True)
    return res.stdout.strip()


def setup_auth_service() -> str:
    repo = REPOS_DIR / "auth_service"
    repo.mkdir(parents=True, exist_ok=True)
    (repo / "app").mkdir(exist_ok=True)
    (repo / "tests").mkdir(exist_ok=True)

    (repo / "pyproject.toml").write_text(
        """[project]
name = "auth-service"
version = "0.1.0"
dependencies = []

[build-system]
requires = ["setuptools>=68"]
build-backend = "setuptools.build_meta"
""",
        encoding="utf-8",
    )

    (repo / "app" / "__init__.py").write_text("", encoding="utf-8")
    (repo / "app" / "auth.py").write_text(
        """import hashlib
import time

VALID_KEYS = {"key_alpha": "user_1", "key_beta": "user_2"}
USERS = {"admin": "secret123", "alice": "password456"}

def verify_api_key(header_key: str | None, query_key: str | None) -> tuple[bool, str | None, dict]:
    headers = {}
    key = header_key or query_key
    if not key:
        return False, None, headers
    if header_key:
        valid = key in VALID_KEYS
        return valid, VALID_KEYS.get(key), headers
    if query_key:
        valid = key in VALID_KEYS
        headers["Deprecation"] = "query parameter 'apiKey' is deprecated; use 'X-API-Key' header"
        return valid, VALID_KEYS.get(key), headers
    return False, None, headers

def hash_password(password: str) -> str:
    return hashlib.sha256(password.encode()).hexdigest()

def check_credentials(username: str, password_hash: str) -> bool:
    expected = USERS.get(username)
    if not expected:
        return False
    return hash_password(expected) == password_hash
""",
        encoding="utf-8",
    )

    (repo / "tests" / "__init__.py").write_text("", encoding="utf-8")
    (repo / "tests" / "test_auth.py").write_text(
        """from app.auth import verify_api_key, hash_password, check_credentials

def test_verify_header_key():
    ok, user, h = verify_api_key("key_alpha", None)
    assert ok is True
    assert user == "user_1"
    assert "Deprecation" not in h

def test_verify_query_key_deprecated():
    ok, user, h = verify_api_key(None, "key_beta")
    assert ok is True
    assert user == "user_2"
    assert "Deprecation" in h

def test_verify_missing():
    ok, user, h = verify_api_key(None, None)
    assert ok is False
    assert user is None

def test_check_credentials():
    pwd_hash = hash_password("secret123")
    assert check_credentials("admin", pwd_hash) is True
    assert check_credentials("admin", "wrong") is False
""",
        encoding="utf-8",
    )

    # Initialize Git
    if not (repo / ".git").exists():
        run_git(["init"], repo)
        run_git(["config", "user.name", "NEXUS Benchmark"], repo)
        run_git(["config", "user.email", "benchmark@nexus.ai"], repo)
        run_git(["add", "."], repo)
        run_git(["commit", "-m", "Initial commit for auth_service"], repo)
        run_git(["tag", "v1.0.0"], repo)

    return run_git(["rev-parse", "HEAD"], repo)


def setup_rate_limiter() -> str:
    repo = REPOS_DIR / "rate_limiter"
    repo.mkdir(parents=True, exist_ok=True)
    (repo / "app").mkdir(exist_ok=True)
    (repo / "tests").mkdir(exist_ok=True)

    (repo / "pyproject.toml").write_text(
        """[project]
name = "rate-limiter"
version = "0.1.0"
dependencies = []

[build-system]
requires = ["setuptools>=68"]
build-backend = "setuptools.build_meta"
""",
        encoding="utf-8",
    )

    (repo / "app" / "__init__.py").write_text("", encoding="utf-8")
    (repo / "app" / "limiter.py").write_text(
        """import time
from collections import defaultdict

class SlidingWindowRateLimiter:
    def __init__(self, limit: int, window_seconds: float = 60.0):
        self.limit = limit
        self.window_seconds = window_seconds
        self.requests = defaultdict(list)

    def allow(self, client_id: str, current_time: float | None = None) -> bool:
        now = current_time if current_time is not None else time.time()
        cutoff = now - self.window_seconds
        # Clean older requests
        timestamps = [t for t in self.requests[client_id] if t > cutoff]
        self.requests[client_id] = timestamps

        if len(timestamps) < self.limit:
            self.requests[client_id].append(now)
            return True
        return False

    def reset(self, client_id: str) -> None:
        self.requests.pop(client_id, None)
""",
        encoding="utf-8",
    )

    (repo / "tests" / "__init__.py").write_text("", encoding="utf-8")
    (repo / "tests" / "test_limiter.py").write_text(
        """from app.limiter import SlidingWindowRateLimiter

def test_basic_limiting():
    limiter = SlidingWindowRateLimiter(limit=3, window_seconds=10.0)
    client = "client_1"
    assert limiter.allow(client, 1.0) is True
    assert limiter.allow(client, 2.0) is True
    assert limiter.allow(client, 3.0) is True
    assert limiter.allow(client, 4.0) is False

def test_window_reset():
    limiter = SlidingWindowRateLimiter(limit=2, window_seconds=5.0)
    client = "client_2"
    assert limiter.allow(client, 1.0) is True
    assert limiter.allow(client, 2.0) is True
    assert limiter.allow(client, 3.0) is False
    # After window passes
    assert limiter.allow(client, 7.0) is True
""",
        encoding="utf-8",
    )

    # Initialize Git
    if not (repo / ".git").exists():
        run_git(["init"], repo)
        run_git(["config", "user.name", "NEXUS Benchmark"], repo)
        run_git(["config", "user.email", "benchmark@nexus.ai"], repo)
        run_git(["add", "."], repo)
        run_git(["commit", "-m", "Initial commit for rate_limiter"], repo)
        run_git(["tag", "v1.0.0"], repo)

    return run_git(["rev-parse", "HEAD"], repo)


def setup_data_pipeline() -> str:
    repo = REPOS_DIR / "data_pipeline"
    repo.mkdir(parents=True, exist_ok=True)
    (repo / "app").mkdir(exist_ok=True)
    (repo / "tests").mkdir(exist_ok=True)

    (repo / "pyproject.toml").write_text(
        """[project]
name = "data-pipeline"
version = "0.1.0"
dependencies = []

[build-system]
requires = ["setuptools>=68"]
build-backend = "setuptools.build_meta"
""",
        encoding="utf-8",
    )

    (repo / "app" / "__init__.py").write_text("", encoding="utf-8")
    (repo / "app" / "pipeline.py").write_text(
        """from typing import Any

def validate_record(record: dict[str, Any]) -> bool:
    if not isinstance(record, dict):
        return False
    required = ["id", "timestamp", "payload"]
    if any(k not in record for k in required):
        return False
    if not isinstance(record["id"], (str, int)):
        return False
    return True

def process_batch(records: list[dict[str, Any]]) -> dict[str, Any]:
    valid = []
    invalid = []
    for r in records:
        if validate_record(r):
            valid.append(r["id"])
        else:
            invalid.append(r)
    return {"processed_count": len(valid), "valid_ids": valid, "invalid_count": len(invalid)}
""",
        encoding="utf-8",
    )

    (repo / "tests" / "__init__.py").write_text("", encoding="utf-8")
    (repo / "tests" / "test_pipeline.py").write_text(
        """from app.pipeline import validate_record, process_batch

def test_validate_record():
    assert validate_record({"id": 1, "timestamp": 12345, "payload": {}}) is True
    assert validate_record({"id": "abc", "timestamp": 12345, "payload": {}}) is True
    assert validate_record({"id": None, "timestamp": 12345}) is False

def test_process_batch():
    batch = [
        {"id": 1, "timestamp": 100, "payload": {}},
        {"id": 2, "timestamp": 101, "payload": {}},
        {"bad": "record"},
    ]
    res = process_batch(batch)
    assert res["processed_count"] == 2
    assert res["invalid_count"] == 1
""",
        encoding="utf-8",
    )

    # Initialize Git
    if not (repo / ".git").exists():
        run_git(["init"], repo)
        run_git(["config", "user.name", "NEXUS Benchmark"], repo)
        run_git(["config", "user.email", "benchmark@nexus.ai"], repo)
        run_git(["add", "."], repo)
        run_git(["commit", "-m", "Initial commit for data_pipeline"], repo)
        run_git(["tag", "v1.0.0"], repo)

    return run_git(["rev-parse", "HEAD"], repo)


def setup_hidden_tests() -> None:
    (HIDDEN_DIR / "auth").mkdir(parents=True, exist_ok=True)
    (HIDDEN_DIR / "ratelimit").mkdir(parents=True, exist_ok=True)
    (HIDDEN_DIR / "pipeline").mkdir(parents=True, exist_ok=True)

    # Hidden tests for auth service (executed by independent evaluator only)
    (HIDDEN_DIR / "auth" / "test_hidden_auth.py").write_text(
        """from app.auth import verify_api_key, hash_password, check_credentials

def test_hidden_header_precedence():
    ok, user, h = verify_api_key("key_alpha", "key_beta")
    assert ok is True
    assert user == "user_1"
    assert "Deprecation" not in h

def test_hidden_invalid_key():
    ok, user, h = verify_api_key("invalid_key", None)
    assert ok is False
    assert user is None

def test_hidden_hash_consistency():
    h1 = hash_password("pass123")
    h2 = hash_password("pass123")
    assert h1 == h2
    assert len(h1) == 64
""",
        encoding="utf-8",
    )

    # Hidden tests for rate limiter
    (HIDDEN_DIR / "ratelimit" / "test_hidden_ratelimit.py").write_text(
        """from app.limiter import SlidingWindowRateLimiter

def test_hidden_exact_boundary():
    lim = SlidingWindowRateLimiter(limit=1, window_seconds=10.0)
    assert lim.allow("user", 1.0) is True
    assert lim.allow("user", 1.0001) is False

def test_hidden_reset_functionality():
    lim = SlidingWindowRateLimiter(limit=1, window_seconds=10.0)
    assert lim.allow("user", 1.0) is True
    assert lim.allow("user", 2.0) is False
    lim.reset("user")
    assert lim.allow("user", 2.0) is True
""",
        encoding="utf-8",
    )

    # Hidden tests for pipeline
    (HIDDEN_DIR / "pipeline" / "test_hidden_pipeline.py").write_text(
        """from app.pipeline import validate_record, process_batch

def test_hidden_empty_batch():
    res = process_batch([])
    assert res["processed_count"] == 0
    assert res["invalid_count"] == 0

def test_hidden_large_payload():
    rec = {"id": 999, "timestamp": 500, "payload": {"data": "x" * 1000}}
    assert validate_record(rec) is True
""",
        encoding="utf-8",
    )


def main():
    print("Setting up repositories...")
    c1 = setup_auth_service()
    c2 = setup_rate_limiter()
    c3 = setup_data_pipeline()
    setup_hidden_tests()

    manifest = {
        "auth_service": {
            "path": "benchmarks/repos/auth_service",
            "base_commit": c1,
            "hidden_tests": "benchmarks/hidden_tests/auth/test_hidden_auth.py",
        },
        "rate_limiter": {
            "path": "benchmarks/repos/rate_limiter",
            "base_commit": c2,
            "hidden_tests": "benchmarks/hidden_tests/ratelimit/test_hidden_ratelimit.py",
        },
        "data_pipeline": {
            "path": "benchmarks/repos/data_pipeline",
            "base_commit": c3,
            "hidden_tests": "benchmarks/hidden_tests/pipeline/test_hidden_pipeline.py",
        },
    }
    (REPOS_DIR / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    print("Benchmark repositories setup complete:")
    print(json.dumps(manifest, indent=2))


if __name__ == "__main__":
    main()
