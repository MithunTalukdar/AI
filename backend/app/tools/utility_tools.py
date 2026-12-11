"""Lightweight built-in utility tools."""

from datetime import UTC, datetime
from typing import Any
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import BaseModel, ConfigDict, Field

from app.tools.registry import RegisteredTool, ToolContext, ToolRegistry


class GetDateTimeInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    tz_name: str = Field(
        default="UTC",
        description="IANA timezone name such as 'UTC', 'Asia/Kolkata', or 'Asia/Dhaka'.",
    )


async def _exec_get_datetime(args: BaseModel, _: ToolContext) -> dict[str, Any]:
    parsed = GetDateTimeInput.model_validate(args.model_dump())
    try:
        tz = ZoneInfo(parsed.tz_name)
        resolved_tz = parsed.tz_name
    except ZoneInfoNotFoundError:
        tz = UTC
        resolved_tz = "UTC"
    now = datetime.now(tz)
    return {
        "iso": now.isoformat(),
        "timezone": resolved_tz,
        "date": now.strftime("%Y-%m-%d"),
        "time": now.strftime("%H:%M:%S"),
        "weekday": now.strftime("%A"),
    }


def register_utility_tools(registry: ToolRegistry) -> None:
    """Register safe built-in utility tools."""
    registry.register(
        RegisteredTool(
            name="get_current_datetime",
            description="Return the current date, time, and weekday in a requested timezone.",
            parameters_model=GetDateTimeInput,
            executor=_exec_get_datetime,
            requires_approval=False,
            risk_level="low",
            category="utility",
        )
    )
