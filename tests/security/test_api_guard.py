from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.api.security import ApiGuardMiddleware


def _client(limit=30, key=None):
    app = FastAPI()
    app.add_middleware(ApiGuardMiddleware, max_writes_per_minute=limit)

    @app.post("/api/thing")
    def thing():
        return {"ok": True}

    @app.get("/api/thing")
    def read():
        return {"ok": True}

    headers = {"X-API-Key": key} if key is not None else {}
    c = TestClient(app)
    c.headers.clear()
    c.headers.update(headers)
    return c


def test_write_without_key_is_rejected():
    assert _client().post("/api/thing").status_code == 401


def test_write_with_wrong_key_is_rejected():
    assert _client(key="nope").post("/api/thing").status_code == 401


def test_reads_do_not_need_a_key():
    assert _client().get("/api/thing").status_code == 200


def test_valid_key_passes_and_rate_limit_kicks_in():
    from app.config.settings import get_settings

    c = _client(limit=2, key=get_settings().nexus_api_key.get_secret_value())
    assert c.post("/api/thing").status_code == 200
    assert c.post("/api/thing").status_code == 200
    assert c.post("/api/thing").status_code == 429
