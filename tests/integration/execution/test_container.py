"""Integration and security tests for Docker ContainerRunner."""

from pathlib import Path

import pytest

import docker
from app.execution.container import (
    ContainerRunner,
    ContainerSecurityError,
    _sanitize_env,
    is_docker_available,
)


def _assert_container_removed(container_id: str | None) -> None:
    """Assert that ContainerRunner's finally block removed its container."""
    assert container_id is not None
    client = docker.from_env()
    try:
        with pytest.raises(docker.errors.NotFound):
            client.containers.get(container_id)
    finally:
        client.close()


def test_sanitize_env_forbids_secrets():
    # Secrets should raise ContainerSecurityError
    with pytest.raises(ContainerSecurityError):
        _sanitize_env({"GROQ_API_KEY": "secret_key"})

    with pytest.raises(ContainerSecurityError):
        _sanitize_env({"DATABASE_URL": "postgresql://user:pass@host/db"})

    with pytest.raises(ContainerSecurityError):
        _sanitize_env({"NEXUS_API_KEY": "super_secret"})

    # Safe environment passes through
    safe = {"PYTHONPATH": "/workspace", "TEST_ENV": "1"}
    assert _sanitize_env(safe) == safe


def test_docker_availability_detection():
    # Calling is_docker_available should return a boolean without crashing
    avail = is_docker_available()
    assert isinstance(avail, bool)


@pytest.mark.skipif(not is_docker_available(), reason="Docker daemon is not reachable")
@pytest.mark.asyncio
async def test_container_runner_basic_execution(tmp_path: Path):
    runner = ContainerRunner()
    result = await runner.run(
        command=["python", "-c", "print('hello container')"],
        workspace_path=str(tmp_path),
        network_mode="none",
    )
    assert result.exit_code == 0
    assert "hello container" in result.stdout
    assert not result.timed_out
    assert not result.oom_killed
    _assert_container_removed(result.container_id)


@pytest.mark.skipif(not is_docker_available(), reason="Docker daemon is not reachable")
@pytest.mark.asyncio
async def test_container_runner_timeout(tmp_path: Path):
    runner = ContainerRunner(default_timeout_seconds=2)
    result = await runner.run(
        command=["python", "-c", "import time; time.sleep(10)"],
        workspace_path=str(tmp_path),
        timeout_seconds=2,
    )
    assert result.timed_out is True
    assert result.exit_code != 0
    _assert_container_removed(result.container_id)


@pytest.mark.skipif(not is_docker_available(), reason="Docker daemon is not reachable")
@pytest.mark.asyncio
async def test_container_runner_enforces_cpu_and_memory_limits(tmp_path: Path):
    """Verify the real container's cgroup settings, not only SDK arguments."""
    runner = ContainerRunner(cpu_limit=0.5, memory_limit_mb=64)
    result = await runner.run(
        command=[
            "python",
            "-c",
            (
                "from pathlib import Path; "
                "print(Path('/sys/fs/cgroup/cpu.max').read_text().strip()); "
                "print(Path('/sys/fs/cgroup/memory.max').read_text().strip())"
            ),
        ],
        workspace_path=str(tmp_path),
        network_mode="none",
    )

    assert result.exit_code == 0, result.stderr
    cpu_max, memory_max = result.stdout.splitlines()
    quota, period = (int(value) for value in cpu_max.split())
    assert quota / period == pytest.approx(0.5)
    assert int(memory_max) == 64 * 1024 * 1024
    _assert_container_removed(result.container_id)


@pytest.mark.skipif(not is_docker_available(), reason="Docker daemon is not reachable")
@pytest.mark.asyncio
async def test_container_runner_isolates_network_and_host_secrets(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    """Runtime containers get no host secret and cannot reach external network."""
    monkeypatch.setenv("GROQ_API_KEY", "synthetic-host-secret-for-isolation-test")
    runner = ContainerRunner(default_timeout_seconds=5)
    result = await runner.run(
        command=[
            "python",
            "-c",
            (
                "import os, socket; "
                "assert os.getenv('GROQ_API_KEY') is None; "
                "sock = socket.socket(); sock.settimeout(1); "
                "\ntry:\n sock.connect(('198.51.100.1', 443))\n"
                "except OSError:\n print('network-isolated')\n"
                "else:\n raise AssertionError('external network was reachable')"
            ),
        ],
        workspace_path=str(tmp_path),
        network_mode="none",
    )

    assert result.exit_code == 0, result.stderr
    assert "network-isolated" in result.stdout
    assert "synthetic-host-secret-for-isolation-test" not in result.stdout
    assert "synthetic-host-secret-for-isolation-test" not in result.stderr
    _assert_container_removed(result.container_id)
