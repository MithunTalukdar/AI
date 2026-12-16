"""Google Workspace read tools (Gmail and Google Calendar) registered with Gemini."""

from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from app.core.exceptions import JarvisError
from app.tools.registry import RegisteredTool, ToolContext, ToolRegistry


class GmailListInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    max_results: int = Field(
        default=5,
        ge=1,
        le=15,
        description="Maximum number of recent emails to return (1-15).",
    )
    query: str = Field(
        default="is:unread",
        min_length=1,
        max_length=120,
        description="Gmail search query such as 'is:unread', 'from:boss', or 'newer_than:1d'.",
    )


class CalendarUpcomingInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    max_results: int = Field(
        default=5,
        ge=1,
        le=15,
        description="Maximum number of upcoming calendar events to return (1-15).",
    )


async def _exec_gmail_list_unread(args: BaseModel, context: ToolContext) -> dict[str, Any]:
    parsed = GmailListInput.model_validate(args.model_dump())
    if context.google_service is None:
        return {"error": "Google Workspace service is not configured on this server."}
    try:
        return await context.google_service.list_unread_emails(
            user_id=context.user_id,
            max_results=parsed.max_results,
            query=parsed.query,
        )
    except JarvisError as exc:
        return {"error": exc.message, "requires_google_verify": True}


async def _exec_calendar_upcoming(args: BaseModel, context: ToolContext) -> dict[str, Any]:
    parsed = CalendarUpcomingInput.model_validate(args.model_dump())
    if context.google_service is None:
        return {"error": "Google Workspace service is not configured on this server."}
    try:
        return await context.google_service.list_upcoming_events(
            user_id=context.user_id,
            max_results=parsed.max_results,
        )
    except JarvisError as exc:
        return {"error": exc.message, "requires_google_verify": True}


def register_google_tools(registry: ToolRegistry) -> None:
    """Register read-only Gmail and Calendar tools in the modular registry."""
    registry.register(
        RegisteredTool(
            name="read_recent_emails",
            description=(
                "Read recent or unread Gmail emails from the user's connected inbox via Gmail API. "
                "Use ONLY when asked to read/check emails ('read my emails', 'check inbox', "
                "'কী মেইল এসেছে বলো'). Use open_browser_tab instead when asked to open Gmail."
            ),
            parameters_model=GmailListInput,
            executor=_exec_gmail_list_unread,
            category="integration",
            requires_approval=False,
        )
    )
    registry.register(
        RegisteredTool(
            name="gmail_list_unread",
            description=(
                "Alias to list unread or recent Gmail messages via Gmail API."
            ),
            parameters_model=GmailListInput,
            executor=_exec_gmail_list_unread,
            category="integration",
            requires_approval=False,
        )
    )
    registry.register(
        RegisteredTool(
            name="calendar_upcoming_events",
            description=(
                "List upcoming events from the user's primary Google Calendar."
            ),
            parameters_model=CalendarUpcomingInput,
            executor=_exec_calendar_upcoming,
            category="integration",
            requires_approval=False,
        )
    )
