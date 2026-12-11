"""Chat session and conversation turn schemas."""

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.schemas.approval import ApprovalRequestOut
from app.schemas.events import AgentActivityOut


class CreateSessionRequest(BaseModel):
    """Create a new conversation session."""

    model_config = ConfigDict(extra="forbid")

    title: str = Field(default="New Conversation", min_length=1, max_length=120)

    @field_validator("title")
    @classmethod
    def _clean_title(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Session title must not be blank.")
        return cleaned


class SessionSummary(BaseModel):
    """Session list item shown in the sidebar."""

    session_id: str
    title: str
    last_message_preview: str = ""
    created_at: datetime
    updated_at: datetime


class ChatMessageOut(BaseModel):
    """Short-term conversation message stored in MongoDB."""

    message_id: str
    session_id: str
    role: Literal["user", "assistant", "tool", "system"]
    content: str
    tool_name: str | None = None
    approval_id: str | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)
    created_at: datetime


class ChatTurnRequest(BaseModel):
    """User message sent to Gemini 4 Hydrogen."""

    model_config = ConfigDict(extra="forbid")

    session_id: str | None = Field(default=None, min_length=1, max_length=64)
    message: str = Field(..., min_length=1, max_length=16000)
    thinking_level: Literal["minimal", "low", "medium", "high"] | None = None

    @field_validator("message")
    @classmethod
    def _clean_message(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Message cannot be empty.")
        return cleaned


class ChatTurnResponse(BaseModel):
    """Result of processing a chat turn or resuming after approval."""

    session_id: str
    status: Literal["completed", "awaiting_approval"]
    assistant_message: ChatMessageOut | None = None
    pending_approvals: list[ApprovalRequestOut] = Field(default_factory=list)
    activities: list[AgentActivityOut] = Field(default_factory=list)


class ApprovalDecisionResponse(BaseModel):
    """Response after resolving a Human-in-the-Loop approval card."""

    approval: ApprovalRequestOut
    turn_result: ChatTurnResponse
