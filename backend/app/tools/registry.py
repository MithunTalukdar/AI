"""Modular Tool Registry for Jarvis Gemini Function Calling & HITL Approvals."""

from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any, Literal

from google.genai import types
from pydantic import BaseModel, ValidationError

from app.schemas.approval import ApprovalRiskLevel
from app.services.device_service import DeviceService
from app.services.memory_service import MemoryService

if TYPE_CHECKING:
    from app.services.antigravity_reviewer import AntigravityReviewer
    from app.services.bridge_service import BridgeService
    from app.services.google_service import GoogleWorkspaceService


@dataclass(slots=True)
class ToolContext:
    """Runtime dependencies injected into tool executions."""

    user_id: str
    session_id: str
    memory_service: MemoryService
    device_service: DeviceService
    bridge_service: "BridgeService | None" = None
    antigravity_reviewer: "AntigravityReviewer | None" = None
    google_service: "GoogleWorkspaceService | None" = None
    approval_id: str | None = None


ToolCategory = Literal["memory", "utility", "device", "windows_bridge", "integration"]
ToolExecutor = Callable[[BaseModel, ToolContext], Awaitable[dict[str, Any]]]
ApprovalPredicate = Callable[[dict[str, Any]], bool]


@dataclass(frozen=True, slots=True)
class RegisteredTool:
    """Definition of a pluggable Jarvis tool."""

    name: str
    description: str
    parameters_model: type[BaseModel]
    executor: ToolExecutor
    requires_approval: bool = False
    requires_approval_fn: ApprovalPredicate | None = None
    risk_level: ApprovalRiskLevel = "low"
    category: ToolCategory = "utility"

    def should_require_approval(self, raw_args: dict[str, Any]) -> bool:
        """Evaluate whether this specific invocation needs Human-in-the-Loop approval."""
        if self.requires_approval_fn is not None:
            return bool(self.requires_approval_fn(raw_args))
        return self.requires_approval

    def to_gemini_declaration(self) -> types.FunctionDeclaration:
        """Convert Pydantic schema into a Gemini FunctionDeclaration."""
        schema = self.parameters_model.model_json_schema()
        return types.FunctionDeclaration(
            name=self.name,
            description=self.description,
            parameters_json_schema=schema,
        )


class ToolRegistry:
    """Central pluggable registry for all Phase 1 and Phase 2-4 tools."""

    def __init__(self) -> None:
        self._tools: dict[str, RegisteredTool] = {}

    def register(self, tool: RegisteredTool) -> None:
        """Register a tool definition; fail loudly on duplicate names."""
        if tool.name in self._tools:
            raise ValueError(f"Tool '{tool.name}' is already registered.")
        self._tools[tool.name] = tool

    def get(self, name: str) -> RegisteredTool | None:
        """Retrieve a tool definition by name."""
        return self._tools.get(name)

    def list_tools(self) -> list[RegisteredTool]:
        """Return all registered tools in deterministic order."""
        return list(self._tools.values())

    def gemini_tools(self) -> list[types.Tool]:
        """Build the google-genai Tool declaration bundle."""
        declarations = [tool.to_gemini_declaration() for tool in self._tools.values()]
        if not declarations:
            return []
        return [types.Tool(function_declarations=declarations)]

    async def execute(
        self,
        name: str,
        raw_args: dict[str, Any],
        ctx: ToolContext,
    ) -> dict[str, Any]:
        """Validate arguments with Pydantic v2 and invoke the tool executor."""
        tool = self.get(name)
        if tool is None:
            return {"status": "error", "error": f"Tool '{name}' is not registered."}

        try:
            validated_args = tool.parameters_model.model_validate(raw_args)
        except ValidationError as exc:
            return {
                "status": "validation_error",
                "error": f"Invalid arguments for tool '{name}'.",
                "details": exc.errors(),
            }

        try:
            return await tool.executor(validated_args, ctx)
        except Exception as exc:
            return {
                "status": "error",
                "error": f"Tool '{name}' failed: {exc}",
            }
