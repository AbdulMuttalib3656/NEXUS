"""app.models — domain models."""
from app.models.agent import AgentContext, AgentOutput, AgentRole
from app.models.benchmark import (
    BenchmarkEvaluation,
    BenchmarkRunSummary,
    BenchmarkTask,
    GroundTruth,
    HiddenAcceptanceTests,
    InjectedFault,
    ReproducibilityConfig,
    ScoringConfig,
    TaskCategory,
    TaskMode,
)
from app.models.failure import FailureCategory, FailureRecord
from app.models.llm import LLMProvider, LLMRequest, LLMResponse, StubLLMProvider
from app.models.tool import Evidence, EvidenceKind, ExecutionContext, ToolInput, ToolOutput

__all__ = [
    "AgentContext",
    "AgentOutput",
    "AgentRole",
    "BenchmarkEvaluation",
    "BenchmarkRunSummary",
    "BenchmarkTask",
    "Evidence",
    "EvidenceKind",
    "ExecutionContext",
    "FailureCategory",
    "FailureRecord",
    "GroundTruth",
    "HiddenAcceptanceTests",
    "InjectedFault",
    "LLMProvider",
    "LLMRequest",
    "LLMResponse",
    "ReproducibilityConfig",
    "ScoringConfig",
    "StubLLMProvider",
    "TaskCategory",
    "TaskMode",
    "ToolInput",
    "ToolOutput",
]
