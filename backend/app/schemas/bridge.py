"""Phase 2 Windows Bridge registration and WebSocket command schemas."""

from datetime import UTC, datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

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


class BridgeRegisterRequest(BaseModel):
    """Register a Windows 11 laptop bridge node and issue a one-time auth token."""

    model_config = ConfigDict(extra="forbid")

    bridge_id: str | None = Field(default=None, min_length=3, max_length=64)
    name: str = Field(..., min_length=2, max_length=80)
    hostname: str | None = Field(default=None, min_length=1, max_length=120)
    capabilities: list[str] = Field(
        default_factory=lambda: [
            "open_app",
            "run_powershell",
            "delegate_to_antigravity",
            "wakeword_voice",
        ],
        max_length=32,
    )

    @field_validator("name")
    @classmethod
    def _clean_name(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Bridge name cannot be empty.")
        return cleaned


class BridgeOut(BaseModel):
    """Public bridge summary excluding token hash."""

    bridge_id: str
    name: str
    hostname: str | None = None
    capabilities: list[str]
    status: Literal["online", "offline"]
    last_seen_at: datetime | None = None
    created_at: datetime


class BridgeRegisterResponse(BaseModel):
    """Returned once on bridge registration with its one-time token."""

    bridge: BridgeOut
    bridge_token: str
    websocket_path: str


class BridgeCommandEnvelope(BaseModel):
    """Command pushed from backend to the connected Windows Bridge."""

    model_config = ConfigDict(extra="forbid")

    type: Literal["bridge_command"] = "bridge_command"
    command_id: str = Field(..., min_length=1)
    approval_id: str = Field(default="auto_approved", min_length=1)
    command_type: BridgeCommandType
    target: str = Field(..., min_length=1)
    arguments: dict[str, Any] = Field(default_factory=dict)
    issued_at: datetime = Field(default_factory=lambda: datetime.now(UTC))


class BridgeResultEnvelope(BaseModel):
    """Command execution result returned by Windows Bridge over WebSocket."""

    model_config = ConfigDict(extra="forbid")

    type: Literal["bridge_result"] = "bridge_result"
    command_id: str = Field(..., min_length=1)
    status: Literal["success", "error", "rejected"]
    output: dict[str, Any] = Field(default_factory=dict)
    error_message: str | None = None
    completed_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
