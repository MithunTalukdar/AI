"""Future-ready Mobile Companion & Webhook Device API schemas (Phase 4 contract)."""

from datetime import datetime
from typing import Any, Literal

from pydantic import AnyHttpUrl, BaseModel, ConfigDict, Field, field_validator

DevicePlatform = Literal["android", "windows", "web", "macrodroid"]


class DeviceRegisterRequest(BaseModel):
    """Register an Android Companion App, MacroDroid webhook, or future client."""

    model_config = ConfigDict(extra="forbid")

    device_id: str | None = Field(default=None, min_length=3, max_length=64)
    name: str = Field(..., min_length=2, max_length=80)
    platform: DevicePlatform
    capabilities: list[str] = Field(default_factory=list, max_length=50)
    webhook_url: AnyHttpUrl | None = None

    @field_validator("name")
    @classmethod
    def _clean_name(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Device name cannot be empty.")
        return cleaned


class DeviceOut(BaseModel):
    """Registered device summary (excludes token hash)."""

    device_id: str
    name: str
    platform: DevicePlatform
    capabilities: list[str]
    webhook_url: str | None = None
    status: Literal["online", "offline"]
    last_seen_at: datetime | None = None
    created_at: datetime


class DeviceRegisterResponse(BaseModel):
    """Returned once on registration with the one-time device token."""

    device: DeviceOut
    device_token: str
    websocket_path: str


class DeviceActionRequest(BaseModel):
    """Action payload dispatched to a registered Android device or MacroDroid webhook."""

    model_config = ConfigDict(extra="forbid")

    action: str = Field(..., min_length=1, max_length=100)
    payload: dict[str, Any] = Field(default_factory=dict)
    correlation_id: str | None = Field(default=None, max_length=64)
    requires_ack: bool = False


class DeviceActionResponse(BaseModel):
    """Dispatch result for a mobile device action."""

    device_id: str
    action: str
    correlation_id: str
    delivery_status: Literal["dispatched_ws", "dispatched_webhook", "queued_stub"]
    detail: dict[str, Any] = Field(default_factory=dict)
    dispatched_at: datetime
