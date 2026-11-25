"""Shared test setup: isolated data dir, and every TestClient sends the API key."""

import os
import tempfile

os.environ.setdefault("NEXUS_DATA_DIR", tempfile.mkdtemp(prefix="nexus-test-"))

from fastapi.testclient import TestClient

from app.config.settings import get_settings

_orig_init = TestClient.__init__


def _init_with_key(self, *args, **kwargs):
    headers = dict(kwargs.pop("headers", None) or {})
    headers.setdefault("X-API-Key", get_settings().nexus_api_key.get_secret_value())
    _orig_init(self, *args, headers=headers, **kwargs)


TestClient.__init__ = _init_with_key
