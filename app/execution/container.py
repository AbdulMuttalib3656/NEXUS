"""
Docker container lifecycle for isolated code execution.

Source: docs/24-docker-execution-specification.md
Security: docs/08-security-specification.md §5, §8, §17

Design:
  - Fresh ephemeral container per invocation — never reused across phases
  - Only {mission_workspace_root} mounted at /workspace; no other host paths
  - NEXUS secrets (GROQ_API_KEY, DATABASE_URL, NEXUS_API_KEY) never injected
  - Network: "none" for runtime steps, "bridge" for setup steps
  - Resource limits: CPU and memory enforced via Docker SDK at creation
  - Timeout: asyncio.wait_for + container.stop() on expiry
  - try/finally cleanup: container always stopped + removed — no orphans
  - OOM-killed containers → ContainerResult(oom_killed=True)
  - Timed-out containers → ContainerResult(timed_out=True)

Docker availability detection:
  is_docker_available() checks whether the Docker daemon is reachable.
  Tests that require Docker are guarded by pytest.mark.requires_docker
  and skip automatically when is_docker_available() returns False.
"""

from __future__ import annotations

import asyncio
import time
from dataclasses import dataclass

from app.observability.logger import get_logger

_log = get_logger("app.execution.container")

# Secrets that must NEVER be passed into any execution container
# (docs/24-docker-execution-specification.md §Environment Variables)
_FORBIDDEN_ENV_KEYS: frozenset[str] = frozenset({
    "GROQ_API_KEY",
    "DATABASE_URL",
    "NEXUS_API_KEY",
    "groq_api_key",
    "database_url",
    "nexus_api_key",
})

# In-container workspace mount point — consistent across all tools
CONTAINER_WORKSPACE_PATH = "/workspace"

# Default base image for the bounded FastAPI target application
DEFAULT_IMAGE = "python:3.11-slim"


@dataclass
class ContainerResult:
    """Result of a single container execution."""
    stdout: str
    stderr: str
    exit_code: int
    timed_out: bool = False
    oom_killed: bool = False
    duration_ms: int = 0
    container_id: str | None = None


class ContainerSecurityError(Exception):
    """Raised when a forbidden secret or mount would be injected into a container."""


def is_docker_available() -> bool:
    """
    Check whether the Docker daemon is reachable.

    Returns True only if docker is importable AND the daemon responds.
    Used by tests to decide whether to skip Docker-dependent test cases.
    """
    try:
        import docker  # type: ignore[import]
        client = docker.from_env()
        client.ping()
        client.close()
        return True
    except Exception:  # noqa: BLE001
        return False


def _sanitize_env(env_vars: dict[str, str]) -> dict[str, str]:
    """
    Remove any forbidden secret keys from an env dict.

    Raises ContainerSecurityError if a forbidden key is found, to surface
    the misconfiguration loudly rather than silently dropping it.
    """
    violations = [k for k in env_vars if k in _FORBIDDEN_ENV_KEYS]
    if violations:
        raise ContainerSecurityError(
            f"Forbidden secret keys would be injected into container: {violations}. "
            "NEXUS secrets must never enter an execution container "
            "(docs/24-docker-execution-specification.md §Environment Variables)."
        )
    return dict(env_vars)


class ContainerRunner:
    """
    Runs commands inside ephemeral Docker containers.

    Each call to .run() creates a fresh container, executes the command,
    collects output, and removes the container — even on failure.
    """

    def __init__(
        self,
        image: str = DEFAULT_IMAGE,
        cpu_limit: float = 1.0,
        memory_limit_mb: int = 512,
        default_timeout_seconds: int = 120,
    ) -> None:
        self._image = image
        self._cpu_limit = cpu_limit
        self._memory_limit_mb = memory_limit_mb
        self._default_timeout = default_timeout_seconds

    async def run(
        self,
        command: list[str],
        workspace_path: str,
        network_mode: str = "none",
        env_vars: dict[str, str] | None = None,
        timeout_seconds: int | None = None,
        image: str | None = None,
    ) -> ContainerResult:
        """
        Run command inside an isolated container.

        Args:
            command: argv list (already validated by ShellTool)
            workspace_path: absolute host path mounted at /workspace
            network_mode: "none" (runtime) or "bridge" (setup)
            env_vars: additional env vars; secrets are forbidden
            timeout_seconds: per-invocation timeout (overrides default)
            image: override the default image

        Returns:
            ContainerResult with stdout, stderr, exit_code, timed_out, oom_killed
        """
        try:
            import docker  # type: ignore[import]
        except ImportError:
            return ContainerResult(
                stdout="",
                stderr="docker Python SDK not installed",
                exit_code=1,
            )

        env = _sanitize_env(env_vars or {})
        timeout = timeout_seconds or self._default_timeout
        use_image = image or self._image
        start_ms = int(time.monotonic() * 1000)

        container = None
        try:
            client = docker.from_env()

            _log.info(
                f"Starting container: image={use_image} cmd={command[:3]} network={network_mode}",
                extra={"image": use_image, "network": network_mode},
            )

            container = await asyncio.to_thread(
                lambda: client.containers.run(
                    image=use_image,
                    command=command,
                    volumes={
                        workspace_path: {
                            "bind": CONTAINER_WORKSPACE_PATH,
                            "mode": "rw",
                        }
                    },
                    working_dir=CONTAINER_WORKSPACE_PATH,
                    network_mode=network_mode,
                    mem_limit=f"{self._memory_limit_mb}m",
                    nano_cpus=int(self._cpu_limit * 1e9),
                    environment=env,
                    detach=True,
                    remove=False,  # we remove manually in finally
                    stdout=True,
                    stderr=True,
                )
            )

            container_id = container.id[:12]

            # Wait for container to finish with timeout
            try:
                wait_result = await asyncio.wait_for(
                    asyncio.to_thread(container.wait),
                    timeout=timeout,
                )
                exit_code = wait_result.get("StatusCode", 1)
                timed_out = False
            except TimeoutError:
                _log.warning(
                    f"Container {container_id} timed out after {timeout}s — stopping",
                    extra={"container_id": container_id, "timeout": timeout},
                )
                await asyncio.to_thread(container.stop, timeout=5)
                exit_code = -1
                timed_out = True

            # Collect output
            stdout = _decode_logs(await asyncio.to_thread(container.logs, stdout=True, stderr=False))
            stderr = _decode_logs(await asyncio.to_thread(container.logs, stdout=False, stderr=True))

            # Check for OOM kill
            container.reload()
            oom_killed = bool(
                container.attrs.get("State", {}).get("OOMKilled", False)
            )

            duration_ms = int(time.monotonic() * 1000) - start_ms
            _log.info(
                f"Container {container_id} finished: exit={exit_code} "
                f"timed_out={timed_out} oom={oom_killed} ({duration_ms}ms)",
                extra={
                    "container_id": container_id,
                    "exit_code": exit_code,
                    "timed_out": timed_out,
                    "oom_killed": oom_killed,
                    "duration_ms": duration_ms,
                },
            )

            return ContainerResult(
                stdout=stdout,
                stderr=stderr,
                exit_code=exit_code,
                timed_out=timed_out,
                oom_killed=oom_killed,
                duration_ms=duration_ms,
                container_id=container.id,
            )

        except ContainerSecurityError:
            raise
        except Exception as exc:  # noqa: BLE001
            duration_ms = int(time.monotonic() * 1000) - start_ms
            _log.error(
                f"Container execution error: {exc}",
                extra={"error": str(exc), "duration_ms": duration_ms},
            )
            return ContainerResult(
                stdout="",
                stderr=str(exc),
                exit_code=1,
                duration_ms=duration_ms,
            )
        finally:
            # try/finally cleanup — always remove the container
            if container is not None:
                try:
                    await asyncio.to_thread(container.remove, force=True)
                    _log.debug(f"Container removed: {container.id[:12]}")
                except Exception as exc:  # noqa: BLE001
                    _log.warning(f"Container removal failed (may already be gone): {exc}")
            try:
                client.close()
            except Exception:  # noqa: BLE001
                pass


def _decode_logs(raw: bytes | str) -> str:
    """Decode container log output to a UTF-8 string."""
    if isinstance(raw, bytes):
        return raw.decode("utf-8", errors="replace")
    return str(raw)
