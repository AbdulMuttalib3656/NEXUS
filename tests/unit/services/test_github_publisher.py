import subprocess
from unittest.mock import MagicMock, patch

import pytest

from app.services.github_publisher import PublishError, publish_pull_request


def _repo(tmp_path):
    subprocess.run(["git", "init", "-q", str(tmp_path)], check=True)
    return tmp_path


def test_needs_token(tmp_path, monkeypatch):
    monkeypatch.delenv("GITHUB_TOKEN", raising=False)
    with pytest.raises(PublishError, match="GITHUB_TOKEN"):
        publish_pull_request(_repo(tmp_path), "a/b", "m1", "t", "b")


def test_rejects_bad_repo_name(tmp_path):
    with pytest.raises(PublishError, match="owner/name"):
        publish_pull_request(_repo(tmp_path), "../evil", "m1", "t", "b", token="x")


def test_push_then_open_pr(tmp_path):
    ok = MagicMock(returncode=0, stderr="")
    resp = MagicMock(status_code=201)
    resp.json.return_value = {"html_url": "https://github.com/a/b/pull/1"}
    repo = _repo(tmp_path)
    with patch("subprocess.run", return_value=ok) as run, patch("httpx.post", return_value=resp) as post:
        url = publish_pull_request(repo, "a/b", "m 1", "Title", "Body", token="secret")
    assert url.endswith("/pull/1")
    cmd = run.call_args.args[0]
    assert "HEAD:refs/heads/nexus/m-1" in cmd
    assert all("secret" not in part for part in cmd)  # token never in plain argv
    assert post.call_args.kwargs["json"]["head"] == "nexus/m-1"


def test_push_failure_hides_token(tmp_path):
    import base64

    auth = base64.b64encode(b"x-access-token:secret").decode()
    bad = MagicMock(returncode=1, stderr=f"denied {auth}")
    repo = _repo(tmp_path)
    with patch("subprocess.run", return_value=bad), pytest.raises(PublishError) as err:
        publish_pull_request(repo, "a/b", "m1", "t", "b", token="secret")
    assert auth not in str(err.value)
