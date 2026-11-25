"""
NEXUS Settings — centralized configuration loaded from environment variables.

Source: docs/21-configuration-specification.md
Security: docs/08-security-specification.md §11–13

All secrets are loaded from environment variables only. No secret receives a
real default value. At startup, missing required variables raise a
ValidationError rather than silently using unsafe defaults.
"""

from __future__ import annotations

from functools import lru_cache
from typing import Literal

from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """
    Application settings loaded from environment / .env file.

    Required variables (no default): DATABASE_URL, GROQ_API_KEY, NEXUS_API_KEY.
    All optional variables have safe defaults appropriate for development.

    Secret fields use pydantic SecretStr so they are never exposed in repr()
    or str() output — satisfying docs/08-security-specification.md §12.
    """

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        # Extra fields in .env are silently ignored rather than raising —
        # prevents startup breakage when a .env has keys for future phases.
        extra="ignore",
    )

    # ------------------------------------------------------------------ #
    # Required secrets — no default, missing = ValidationError at startup  #
    # ------------------------------------------------------------------ #
    database_url: SecretStr = Field(description="PostgreSQL connection string")
    groq_api_key: SecretStr = Field(description="Groq LLM provider API key")
    nexus_api_key: SecretStr = Field(description="NEXUS API authentication key")

    # ------------------------------------------------------------------ #
    # Docker / execution limits                                            #
    # Source: docs/21-configuration-specification.md §Docker Configuration #
    # ------------------------------------------------------------------ #
    docker_host: str | None = Field(
        default=None,
        description="Override Docker socket path; None = use Docker SDK default",
    )
    exec_cpu_limit: float = Field(
        default=1.0,
        gt=0,
        description="CPU cores limit for execution containers (--cpus)",
    )
    exec_memory_limit_mb: int = Field(
        default=512,
        gt=0,
        description="Memory limit in MB for execution containers (--memory)",
    )
    exec_network_enabled_setup: bool = Field(
        default=True,
        description="Network enabled during dependency-install setup step",
    )
    exec_network_enabled_runtime: bool = Field(
        default=False,
        description="Network enabled during test/execution step (default: disabled)",
    )
    exec_http_allow_external: bool = Field(
        default=False,
        description="HTTP tool: allow non-localhost URLs (default: localhost-only)",
    )

    # ------------------------------------------------------------------ #
    # State timeouts (seconds)                                             #
    # Source: docs/21-configuration-specification.md §Execution Limits    #
    # ------------------------------------------------------------------ #
    state_timeout_plan_seconds: int = Field(default=300)
    state_timeout_implement_seconds: int = Field(default=600)
    state_timeout_test_seconds: int = Field(default=120)
    state_timeout_deploy_seconds: int = Field(default=300)
    state_timeout_observe_seconds: int = Field(default=60)
    state_timeout_diagnose_seconds: int = Field(default=300)
    state_timeout_repair_seconds: int = Field(default=600)

    # ------------------------------------------------------------------ #
    # Recovery limits                                                      #
    # ------------------------------------------------------------------ #
    recovery_max_attempts: int = Field(
        default=3,
        gt=0,
        description="Max DIAGNOSE→REPAIR→VERIFY cycles before ROLLBACK",
    )

    # ------------------------------------------------------------------ #
    # LLM (stubbed for Phase 1; wired in Phase 3)                         #
    # ------------------------------------------------------------------ #
    llm_model: str = Field(
        default="",
        description="Groq model identifier — verify current catalog before Phase 3",
    )
    llm_temperature: float = Field(default=0.2, ge=0.0, le=2.0)
    llm_retry_count: int = Field(default=3, gt=0)

    # ------------------------------------------------------------------ #
    # Logging                                                              #
    # ------------------------------------------------------------------ #
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"] = Field(
        default="INFO"
    )
    log_format: Literal["json", "text"] = Field(default="json")
    nexus_env: Literal["development", "test", "production"] = Field(
        default="development"
    )

    # ------------------------------------------------------------------ #
    # Benchmark                                                            #
    # ------------------------------------------------------------------ #
    benchmark_task_dir: str = Field(default="benchmarks/tasks/")

    # ------------------------------------------------------------------ #
    # Tool timeouts (seconds) — individual tool hard caps                  #
    # ------------------------------------------------------------------ #
    tool_timeout_filesystem_seconds: int = Field(default=5)
    tool_timeout_git_seconds: int = Field(default=30)
    tool_timeout_http_seconds: int = Field(default=10)

    @field_validator("exec_cpu_limit")
    @classmethod
    def cpu_limit_reasonable(cls, v: float) -> float:
        if v > 16:
            raise ValueError("exec_cpu_limit > 16 is likely a misconfiguration")
        return v

    @field_validator("exec_memory_limit_mb")
    @classmethod
    def memory_limit_reasonable(cls, v: int) -> int:
        if v > 32768:
            raise ValueError("exec_memory_limit_mb > 32768 MB is likely a misconfiguration")
        return v


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """
    Return the cached Settings singleton.

    Using lru_cache means environment is only read once per process.
    In tests, call get_settings.cache_clear() before patching env vars.
    """
    return Settings()
