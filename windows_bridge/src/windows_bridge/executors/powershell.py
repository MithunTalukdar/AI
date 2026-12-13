"""Backwards-compatible re-exports from system_control."""

from windows_bridge.executors.system_control import (
    MAX_OUTPUT_CHARS,
    execute_powershell,
    get_system_status,
    media_control,
    set_brightness,
    set_volume,
)

__all__ = [
    "MAX_OUTPUT_CHARS",
    "execute_powershell",
    "get_system_status",
    "media_control",
    "set_brightness",
    "set_volume",
]
