"""Publish a released mission to GitHub as a pull request.

Only missions the state machine has moved to RELEASE can be published, so this
never lets an unverified change out. The token comes from GITHUB_TOKEN and is
passed to git via an HTTP header, never written into the remote URL or logs.
"""

from __future__ import annotations

import base64
import os
import re
import subprocess
from pathlib import Path

import httpx

REPO_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]*/[A-Za-z0-9][A-Za-z0-9_.-]*$")


class PublishError(Exception):
    pass


def publish_pull_request(
    workspace: Path,
    repo: str,
    mission_id: str,
    title: str,
    body: str,
    base: str = "main",
    token: str | None = None,
    api_url: str = "https://api.github.com",
) -> str:
    """Push the workspace HEAD to a new branch and open a PR. Returns the PR URL."""
    token = token or os.getenv("GITHUB_TOKEN")
    if not token:
        raise PublishError("GITHUB_TOKEN is not set")
    if not REPO_RE.match(repo) or ".." in repo:
        raise PublishError("repo must look like 'owner/name'")
    if not (workspace / ".git").exists():
        raise PublishError("mission workspace is not a git repository")

    branch = f"nexus/{re.sub(r'[^A-Za-z0-9_-]', '-', mission_id)}"
    auth = base64.b64encode(f"x-access-token:{token}".encode()).decode()
    push = subprocess.run(
        [
            "git", "-c", f"http.extraheader=AUTHORIZATION: basic {auth}",
            "push", f"https://github.com/{repo}.git", f"HEAD:refs/heads/{branch}",
        ],
        cwd=workspace, capture_output=True, text=True, timeout=120,
    )
    if push.returncode != 0:
        raise PublishError("git push failed: " + push.stderr.replace(auth, "***")[-300:])

    resp = httpx.post(
        f"{api_url}/repos/{repo}/pulls",
        headers={"Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json"},
        json={"title": title, "head": branch, "base": base, "body": body},
        timeout=30,
    )
    if resp.status_code >= 300:
        raise PublishError(f"GitHub API returned {resp.status_code}")
    return resp.json()["html_url"]
