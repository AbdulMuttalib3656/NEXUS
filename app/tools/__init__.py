"""app.tools — tool layer."""
from app.tools.base import PermissionDeniedError, Tool, ToolRegistry
from app.tools.filesystem import FilesystemTool
from app.tools.git import GitTool
from app.tools.http import HTTPTool
from app.tools.repo_inspect import RepoInspectTool
from app.tools.shell import ShellTool


def build_default_tool_registry(container_runner=None) -> ToolRegistry:
    registry = ToolRegistry()
    registry.register(FilesystemTool())
    registry.register(GitTool())
    registry.register(ShellTool(container_runner=container_runner))
    registry.register(HTTPTool())
    registry.register(RepoInspectTool())
    return registry


__all__ = [
    "FilesystemTool",
    "GitTool",
    "HTTPTool",
    "PermissionDeniedError",
    "RepoInspectTool",
    "ShellTool",
    "Tool",
    "ToolRegistry",
    "build_default_tool_registry",
]
