"""Approval-gated Mobile Companion Device Action tool (Phase 4 integration hook)."""

from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.device import DeviceActionRequest
from app.tools.registry import RegisteredTool, ToolContext, ToolRegistry


class DispatchDeviceActionInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    device_id: str = Field(
        ..., min_length=3, max_length=64, description="Registered target device ID."
    )
    action: str = Field(
        ...,
        min_length=1,
        max_length=100,
        description="Action identifier (e.g., 'send_notification', 'trigger_macro', 'toggle_dnd').",
    )
    payload: dict[str, Any] = Field(
        default_factory=dict,
        description="Structured parameters for the Android Companion App or MacroDroid webhook.",
    )


async def _exec_dispatch_device_action(args: BaseModel, ctx: ToolContext) -> dict[str, Any]:
    parsed = DispatchDeviceActionInput.model_validate(args.model_dump())
    result = await ctx.device_service.dispatch_action(
        user_id=ctx.user_id,
        device_id=parsed.device_id,
        request=DeviceActionRequest(
            action=parsed.action,
            payload=parsed.payload,
            requires_ack=True,
        ),
    )
    return result.model_dump(mode="json")


def register_device_tools(registry: ToolRegistry) -> None:
    """Register Phase 4 mobile companion action dispatcher (HITL approval-gated)."""
    registry.register(
        RegisteredTool(
            name="dispatch_device_action",
            description=(
                "Send a remote action to a registered Android phone or MacroDroid device. "
                "Always requires user approval before dispatching."
            ),
            parameters_model=DispatchDeviceActionInput,
            executor=_exec_dispatch_device_action,
            requires_approval=True,
            risk_level="high",
            category="device",
        )
    )
