"""Backwards-compatible re-exports from app_control."""

from windows_bridge.executors.app_control import (
    APP_ALIAS_CANDIDATES,
    launch_windows_app,
    manage_window,
    open_app,
    resolve_app_executable,
)

__all__ = [
    "APP_ALIAS_CANDIDATES",
    "launch_windows_app",
    "manage_window",
    "open_app",
    "resolve_app_executable",
]
