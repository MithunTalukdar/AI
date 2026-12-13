"""Backwards-compatible re-exports from coding_agent."""

from windows_bridge.executors.coding_agent import (
    _collect_workspace_snapshot,
    execute_antigravity_task,
    find_agy_cli,
    resolve_project_workspace,
    validate_workspace_path,
)

__all__ = [
    "_collect_workspace_snapshot",
    "execute_antigravity_task",
    "find_agy_cli",
    "resolve_project_workspace",
    "validate_workspace_path",
]
