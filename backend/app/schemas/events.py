"""Live Agent Activity WebSocket and history schemas."""

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field

AgentEventType = Literal[
    "thinking",
    "tool_started",
    "tool_completed",
    "approval_required",
    "approval_resolved",
    "assistant_message",
    "device_status",
    "error",
]


class AgentActivityOut(BaseModel):
    """Structured activity event persisted and pushed live to the PWA."""

    event_id: str
    session_id: str
    event_type: AgentEventType
    title: str
    detail: dict[str, Any] = Field(default_factory=dict)
    status: Literal["info", "running", "awaiting_approval", "success", "rejected", "error"] = (
        "info"
    )
    created_at: datetime
