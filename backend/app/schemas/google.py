"""Pydantic schemas for Google OAuth 2.0 integration."""

from datetime import datetime

from pydantic import BaseModel, Field


class GoogleStatusResponse(BaseModel):
    """Current Google Workspace OAuth verification state for the active user."""

    configured: bool
    connected: bool
    email: str | None = None
    name: str | None = None
    project_id: str | None = None
    scopes: list[str] = Field(default_factory=list)
    expires_at: datetime | None = None
    has_refresh_token: bool = False


class GoogleAuthUrlResponse(BaseModel):
    """Signed Google OAuth consent URL ready to launch in browser."""

    auth_url: str
    redirect_uri: str
