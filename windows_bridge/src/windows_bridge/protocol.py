"""Shared WebSocket protocol contracts for the Windows 11 Bridge."""

from datetime import UTC, datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

BridgeCommandType = Literal[
    "open_app",
    "manage_window",
    "open_browser_tab",
    "browser_action",
    "search_files",
    "open_file",
    "manage_file",
    "set_volume",
    "set_brightness",
    "media_control",
    "system_status",
    "run_powershell",
    "delegate_to_antigravity",
    "system_info",
    "clipboard_set",
]


class BridgeCommand(BaseModel):
    """Command envelope dispatched from Jarvis backend to the Windows Bridge."""

    model_config = ConfigDict(extra="forbid")

    type: Literal["bridge_command"] = "bridge_command"
    command_id: str = Field(..., min_length=1)
    approval_id: str = Field(default="auto_approved", min_length=1)
    command_type: BridgeCommandType
    target: str = Field(..., min_length=1)
    arguments: dict[str, Any] = Field(default_factory=dict)
    issued_at: datetime = Field(default_factory=lambda: datetime.now(UTC))


class BridgeResult(BaseModel):
    """Execution result returned by the Windows Bridge to Jarvis backend."""

    model_config = ConfigDict(extra="forbid")

    type: Literal["bridge_result"] = "bridge_result"
    command_id: str = Field(..., min_length=1)
    status: Literal["success", "error", "rejected"]
    output: dict[str, Any] = Field(default_factory=dict)
    error_message: str | None = None
    completed_at: datetime = Field(default_factory=lambda: datetime.now(UTC))


class BridgeHeartbeat(BaseModel):
    """Periodic presence & capability heartbeat sent by Windows Bridge."""

    model_config = ConfigDict(extra="forbid")

    type: Literal["heartbeat"] = "heartbeat"
    device_id: str = Field(..., min_length=1)
    hostname: str = Field(..., min_length=1)
    capabilities: list[str] = Field(default_factory=list)
    timestamp: datetime = Field(default_factory=lambda: datetime.now(UTC))


class BridgeVoiceCommand(BaseModel):
    """Wake-word captured audio payload sent from laptop to Jarvis backend."""

    model_config = ConfigDict(extra="forbid")

    type: Literal["voice_command"] = "voice_command"
    request_id: str = Field(..., min_length=1)
    audio_base64: str = Field(..., min_length=1)
    mime_type: str = "audio/wav"
    session_id: str | None = None
