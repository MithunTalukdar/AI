"""Human-in-the-Loop approval schemas."""

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

ApprovalStatus = Literal["pending", "approved", "rejected"]
ApprovalRiskLevel = Literal["low", "medium", "high"]


class ApprovalRequestOut(BaseModel):
    """Public representation of a pending or resolved tool approval request."""

    approval_id: str
    session_id: str
    tool_name: str
    tool_args: dict[str, Any]
    description: str
    risk_level: ApprovalRiskLevel
    status: ApprovalStatus
    decision_note: str | None = None
    created_at: datetime
    resolved_at: datetime | None = None


class ApprovalDecisionRequest(BaseModel):
    """User approval or rejection payload sent from the PWA."""

    model_config = ConfigDict(extra="forbid")

    decision: Literal["approve", "reject"]
    reason: str | None = Field(default=None, max_length=500)
