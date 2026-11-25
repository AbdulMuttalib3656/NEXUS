"""Shared test setup: every TestClient sends the configured API key."""

from fastapi.testclient import TestClient

from app.config.settings import get_settings

_orig_init = TestClient.__init__


def _init_with_key(self, *args, **kwargs):
    headers = dict(kwargs.pop("headers", None) or {})
    headers.setdefault("X-API-Key", get_settings().nexus_api_key.get_secret_value())
    _orig_init(self, *args, headers=headers, **kwargs)


TestClient.__init__ = _init_with_key
