"""Phase 2 Windows 11 Bridge tools (Antigravity delegation, apps, PowerShell)."""

import re
from typing import Any, Literal
from uuid import uuid4

from pydantic import BaseModel, ConfigDict, Field

from app.tools.registry import RegisteredTool, ToolContext, ToolRegistry

SAFE_APP_ALIASES: frozenset[str] = frozenset(
    {
        "notepad",
        "calc",
        "calculator",
        "mspaint",
        "paint",
        "explorer",
        "chrome",
        "edge",
        "msedge",
        "code",
        "vscode",
        "antigravity",
        "antigravity-ide",
        "wt",
        "terminal",
        "taskmgr",
    }
)

_SAFE_PS_PREFIXES: tuple[str, ...] = (
    "get-date",
    "get-location",
    "get-childitem",
    "get-content",
    "get-process",
    "get-service",
    "get-netipaddress",
    "get-computerinfo",
    "get-ciminstance",
    "get-uptime",
    "test-connection",
    "resolve-dnsname",
    "whoami",
    "hostname",
    "pwd",
    "ls",
    "dir",
    "systeminfo",
    "git status",
    "git log",
    "git diff",
    "git branch",
    "python --version",
    "node --version",
    "uv --version",
)

_UNSAFE_PS_TOKENS_RE = re.compile(
    r"[;|&><`$\n\r]|"
    r"\s-(?:enc|encodedcommand)\b|"
    r"\b(remove-item|del|erase|rd|rmdir|rm|stop-process|kill|stop-service|"
    r"restart-computer|stop-computer|shutdown|set-[a-z]+|new-[a-z]+|clear-[a-z]+|"
    r"rename-[a-z]+|move-[a-z]+|copy-[a-z]+|invoke-expression|iex|invoke-webrequest|"
    r"iwr|invoke-restmethod|irm|curl|wget|start-process|reg|sc|net|chmod|icacls|"
    r"takeown|format-[a-z]+|out-file|add-content|set-content)\b",
    re.IGNORECASE,
)


def is_safe_app_name(app_name: str) -> bool:
    """Return True if app_name matches a known safe Windows desktop alias."""
    normalized = app_name.strip().lower().removesuffix(".exe")
    return normalized in SAFE_APP_ALIASES


def is_destructive_powershell(command: str) -> bool:
    """Fail-closed classifier: returns True unless command is strictly read-only."""
    cleaned = " ".join(command.strip().split())
    if not cleaned:
        return True
    if _UNSAFE_PS_TOKENS_RE.search(cleaned):
        return True
    lower = cleaned.lower()
    return not any(
        lower == prefix or lower.startswith(f"{prefix} ") for prefix in _SAFE_PS_PREFIXES
    )


class DelegateToAntigravityInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    task: str = Field(
        ...,
        min_length=4,
        max_length=4000,
        description="Coding or website/app building task for Antigravity CLI / workspace.",
    )
    workspace_path: str = Field(
        ...,
        min_length=2,
        max_length=400,
        description="Target local Windows directory path (e.g., 'd:\\\\projects\\\\my-site').",
    )


class OpenWindowsAppInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    app_name: str = Field(
        ...,
        min_length=1,
        max_length=200,
        description=(
            "Application alias or executable name "
            "(e.g., 'notepad', 'chrome', 'code', 'antigravity', 'explorer', 'terminal')."
        ),
    )
    arguments: list[str] = Field(
        default_factory=list,
        max_length=10,
        description="Optional command-line arguments passed safely without shell expansion.",
    )


class RunPowerShellInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    command: str = Field(
        ...,
        min_length=1,
        max_length=2000,
        description="PowerShell command to execute on the user's Windows 11 laptop.",
    )
    working_dir: str | None = Field(
        default=None,
        max_length=400,
        description="Optional working directory on the Windows 11 machine.",
    )


class QueueWindowsBridgeCommandInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    command_type: Literal["open_app", "run_powershell", "system_info", "clipboard_set"] = Field(
        ..., description="Windows Bridge command category."
    )
    target: str = Field(
        ...,
        min_length=1,
        max_length=300,
        description="Application name, PowerShell command, or telemetry target.",
    )
    arguments: dict[str, Any] = Field(
        default_factory=dict,
        description="Optional parameters for the Windows Bridge executor.",
    )


async def _exec_delegate_to_antigravity(args: BaseModel, ctx: ToolContext) -> dict[str, Any]:
    parsed = DelegateToAntigravityInput.model_validate(args.model_dump())
    if ctx.antigravity_reviewer is None:
        return {
            "status": "error",
            "error": "Antigravity reviewer service is not configured.",
        }
    return await ctx.antigravity_reviewer.delegate_with_review(
        user_id=ctx.user_id,
        session_id=ctx.session_id,
        task=parsed.task,
        workspace_path=parsed.workspace_path,
        approval_id=ctx.approval_id or "approved",
    )


async def _exec_open_windows_app(args: BaseModel, ctx: ToolContext) -> dict[str, Any]:
    parsed = OpenWindowsAppInput.model_validate(args.model_dump())
    if ctx.bridge_service is None:
        return {"status": "error", "error": "Windows Bridge service unavailable."}
    result = await ctx.bridge_service.send_command(
        user_id=ctx.user_id,
        command_type="open_app",
        target=parsed.app_name,
        arguments={"args": parsed.arguments},
        approval_id=ctx.approval_id or "auto_approved",
    )
    return result.model_dump(mode="json")


async def _exec_run_powershell(args: BaseModel, ctx: ToolContext) -> dict[str, Any]:
    parsed = RunPowerShellInput.model_validate(args.model_dump())
    if ctx.bridge_service is None:
        return {"status": "error", "error": "Windows Bridge service unavailable."}
    result = await ctx.bridge_service.send_command(
        user_id=ctx.user_id,
        command_type="run_powershell",
        target=parsed.command,
        arguments={"working_dir": parsed.working_dir} if parsed.working_dir else {},
        approval_id=ctx.approval_id or "auto_approved",
    )
    return result.model_dump(mode="json")


async def _exec_windows_bridge_command(args: BaseModel, ctx: ToolContext) -> dict[str, Any]:
    parsed = QueueWindowsBridgeCommandInput.model_validate(args.model_dump())
    if ctx.bridge_service is not None and ctx.bridge_service.get_active_bridge_id(
        user_id=ctx.user_id
    ):
        result = await ctx.bridge_service.send_command(
            user_id=ctx.user_id,
            command_type=parsed.command_type,
            target=parsed.target,
            arguments=parsed.arguments,
            approval_id=ctx.approval_id or "approved",
        )
        return result.model_dump(mode="json")

    return {
        "status": "phase2_stub_queued",
        "command_id": f"win_{uuid4().hex[:12]}",
        "command_type": parsed.command_type,
        "target": parsed.target,
        "arguments": parsed.arguments,
        "message": (
            "Approved! Connect windows_bridge on your Windows 11 laptop to execute "
            "live bridge commands."
        ),
    }


def register_windows_tools(
    registry: ToolRegistry,
    *,
    auto_approve_readonly_powershell: bool = True,
) -> None:
    """Register Phase 2 Windows 11 Bridge tools and Antigravity delegation."""
    registry.register(
        RegisteredTool(
            name="delegate_to_antigravity",
            description=(
                "Delegate a software/website coding task inside a local Windows workspace to "
                "Antigravity CLI (agy) / IDE, with up to a 2-round Gemini review loop. "
                "Requires user approval."
            ),
            parameters_model=DelegateToAntigravityInput,
            executor=_exec_delegate_to_antigravity,
            requires_approval=True,
            risk_level="high",
            category="windows_bridge",
        )
    )
    registry.register(
        RegisteredTool(
            name="open_windows_app",
            description=(
                "Launch a Windows 11 application on the owner's laptop "
                "(e.g. notepad, chrome, code, antigravity, explorer, terminal). "
                "Unrecognized paths require user approval."
            ),
            parameters_model=OpenWindowsAppInput,
            executor=_exec_open_windows_app,
            requires_approval=False,
            requires_approval_fn=lambda args: not is_safe_app_name(str(args.get("app_name", ""))),
            risk_level="medium",
            category="windows_bridge",
        )
    )
    registry.register(
        RegisteredTool(
            name="run_powershell",
            description=(
                "Execute a PowerShell command on the owner's Windows 11 laptop via the "
                "authenticated Windows Bridge. Any mutating, piped, or destructive command "
                "requires explicit user approval."
            ),
            parameters_model=RunPowerShellInput,
            executor=_exec_run_powershell,
            requires_approval=True,
            requires_approval_fn=(
                (lambda args: is_destructive_powershell(str(args.get("command", ""))))
                if auto_approve_readonly_powershell
                else None
            ),
            risk_level="high",
            category="windows_bridge",
        )
    )
    registry.register(
        RegisteredTool(
            name="queue_windows_bridge_command",
            description=(
                "Dispatch a general Windows 11 local laptop command via the Windows Bridge "
                "(e.g., system_info or clipboard_set). Requires user approval."
            ),
            parameters_model=QueueWindowsBridgeCommandInput,
            executor=_exec_windows_bridge_command,
            requires_approval=True,
            risk_level="high",
            category="windows_bridge",
        )
    )
