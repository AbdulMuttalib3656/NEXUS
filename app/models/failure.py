"""
Failure and recovery domain models (Phase 4).

Source: docs/18-failure-recovery-specification.md, docs/11-data-model.md
"""

from __future__ import annotations

import time
import uuid
from dataclasses import dataclass, field
from enum import Enum
from typing import Any


class FailureCategory(str, Enum):
    """
    Classification of failures per docs/18-failure-recovery-specification.md §2.
    """

    IMPLEMENTATION = "implementation"  # Broken patch/code
    TEST = "test"                      # Test failure or bad test
    DEPLOYMENT = "deployment"          # Build/startup failure
    OBSERVATION = "observation"        # Instability or error in observation window
    RECOVERY = "recovery"              # Failed repair attempt
    ROLLBACK = "rollback"              # Checkpoint restoration failure
    PROVIDER = "provider"              # External LLM/API infrastructure failure (rate-limit, network, 4xx/5xx from provider)


@dataclass
class FailureRecord:
    """
    Structured record of a failure event.
    """

    mission_id: str
    state_origin: str
    category: FailureCategory
    raw_output: dict[str, Any] = field(default_factory=dict)
    root_cause_hypothesis: str | None = None
    confidence: str | None = None  # "low" | "medium" | "high"
    id: str = field(default_factory=lambda: str(uuid.uuid4()))
    timestamp: float = field(default_factory=time.time)

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "mission_id": self.mission_id,
            "state_origin": self.state_origin,
            "category": self.category.value,
            "raw_output": self.raw_output,
            "root_cause_hypothesis": self.root_cause_hypothesis,
            "confidence": self.confidence,
            "timestamp": self.timestamp,
        }
