"""Full Windows 11 Laptop Control tools registered for Gemini 4 Hydrogen & HITL."""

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
        "file explorer",
        "chrome",
        "google chrome",
        "edge",
        "msedge",
        "code",
        "vscode",
        "vs code",
        "spotify",
        "word",
        "ms word",
        "winword",
        "excel",
        "powerpoint",
        "outlook",
        "vlc",
        "antigravity",
        "antigravity-ide",
        "wt",
        "terminal",
        "powershell",
        "taskmgr",
        "task manager",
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


def _requires_app_approval(args: dict[str, Any]) -> bool:
    """Require approval when launching explicit filesystem paths/executables outside aliases."""
    raw = str(args.get("app_name", "")).strip()
    if not raw:
        return True
    if is_safe_app_name(raw):
        return False
    return any(ch in raw for ch in ("\\", "/", ":")) or raw.lower().endswith(
        (".exe", ".bat", ".cmd", ".ps1", ".msi")
    )


def is_destructive_file_action(action: str) -> bool:
    """Require user approval for deleting, overwriting, moving, or renaming files."""
    normalized = action.strip().lower()
    return normalized not in {"mkdir", "create", "append"}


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


# --- Pydantic Tool Input Schemas ---


class OpenAppInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    app_name: str = Field(
        ...,
        min_length=1,
        max_length=200,
        description=(
            "App name (e.g., 'chrome', 'vscode', 'spotify', 'ms word', "
            "'explorer', 'terminal', or installed Windows app name)."
        ),
    )
    arguments: list[str] = Field(
        default_factory=list,
        max_length=10,
        description="Optional safe command-line arguments passed without shell expansion.",
    )


class ManageWindowInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    action: Literal["focus", "minimize", "maximize", "restore", "close", "list"] = Field(
        ...,
        description="Window operation to perform.",
    )
    app_name: str = Field(
        default="",
        max_length=160,
        description="Target application or window title substring (optional for 'list').",
    )


class OpenBrowserTabInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    url: str | None = Field(
        default=None,
        max_length=2000,
        description=(
            "Target website URL or shortcut ('gmail', 'youtube', 'google', 'github', 'chatgpt', "
            "'drive', 'calendar')."
        ),
    )
    search_query: str | None = Field(
        default=None,
        max_length=500,
        description="Search terms to search directly on Google or YouTube in a new Chrome tab.",
    )
    engine: Literal["google", "youtube"] = Field(
        default="google",
        description="Search engine for search_query ('google' or 'youtube').",
    )


class BrowserControlInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    action: Literal[
        "open_url",
        "search_google",
        "search_youtube",
        "list_tabs",
        "switch_tab",
        "close_tab",
        "highlight",
        "clear_highlights",
    ] = Field(..., description="Chrome CDP browser action to execute.")
    url: str | None = Field(
        default=None,
        max_length=2000,
        description="Full URL for 'open_url'.",
    )
    query: str | None = Field(
        default=None,
        max_length=500,
        description="Search terms for 'search_google' or 'search_youtube'.",
    )
    selector_or_text: str | None = Field(
        default=None,
        max_length=400,
        description="Visible text phrase or CSS selector to highlight on the active webpage.",
    )
    tab_query: str | None = Field(
        default=None,
        max_length=200,
        description="Tab title, URL substring, or 1-based index for switch/close/highlight.",
    )
    clear_previous: bool = Field(
        default=True,
        description="Whether to clear existing Jarvis cyan highlights before adding new ones.",
    )


class SearchFilesInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    query: str = Field(..., min_length=1, max_length=200, description="Filename text to match.")
    folder: str = Field(
        default="all",
        max_length=260,
        description="'all', 'desktop', 'documents', 'downloads', 'projects', or explicit folder.",
    )
    max_results: int = Field(default=20, ge=1, le=50)


class OpenFileOrFolderInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    path: str = Field(..., min_length=1, max_length=500, description="Full local file/folder path.")
    open_in: Literal["default", "vscode"] = Field(
        default="default",
        description="Open in Windows default app or VS Code.",
    )


class CreateOrOrganizeFileInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    action: Literal["create", "overwrite", "append", "mkdir", "move", "rename", "delete"] = Field(
        ...,
        description="File system action (delete, overwrite, move, rename pause for approval).",
    )
    path: str = Field(..., min_length=1, max_length=500, description="Target local file/folder.")
    content: str | None = Field(
        default=None,
        max_length=100_000,
        description="Text content for create, overwrite, or append.",
    )
    destination: str | None = Field(
        default=None,
        max_length=500,
        description="Target destination path or new filename for move/rename.",
    )


class SetVolumeInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    level: int | None = Field(default=None, ge=0, le=100, description="Target volume 0-100.")
    action: Literal["set", "up", "down", "mute", "unmute"] = Field(default="set")


class SetBrightnessInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    level: int = Field(..., ge=0, le=100, description="Screen brightness percentage (0-100).")


class MediaControlInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    action: Literal["play", "pause", "play_pause", "next", "previous", "stop"] = Field(
        ..., description="Media playback action for Spotify, YouTube, or Windows media."
    )


class SystemStatusInput(BaseModel):
    model_config = ConfigDict(extra="forbid")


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


class DelegateToAntigravityInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    task: str = Field(
        ...,
        min_length=4,
        max_length=4000,
        description="Coding or website/app building task for Antigravity CLI.",
    )
    project_name: str | None = Field(
        default=None,
        min_length=1,
        max_length=120,
        description="Friendly project folder name under workspace root (e.g., 'portfolio-site').",
    )
    workspace_path: str | None = Field(
        default=None,
        min_length=2,
        max_length=400,
        description="Optional explicit Windows workspace path within ALLOWED_WORKSPACES.",
    )
    open_in_vscode: bool = Field(
        default=True,
        description="Whether to open the finished workspace automatically in VS Code.",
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


# --- Async Tool Executors ---


async def _dispatch(
    ctx: ToolContext,
    *,
    command_type: Any,
    target: str,
    arguments: dict[str, Any] | None = None,
) -> dict[str, Any]:
    if ctx.bridge_service is None:
        return {"status": "error", "error": "Windows Bridge service unavailable."}
    result = await ctx.bridge_service.send_command(
        user_id=ctx.user_id,
        command_type=command_type,
        target=target,
        arguments=arguments or {},
        approval_id=ctx.approval_id or "auto_approved",
    )
    return result.model_dump(mode="json")


async def _exec_open_app(args: BaseModel, ctx: ToolContext) -> dict[str, Any]:
    parsed = OpenAppInput.model_validate(args.model_dump())
    return await _dispatch(
        ctx,
        command_type="open_app",
        target=parsed.app_name,
        arguments={"args": parsed.arguments},
    )


async def _exec_manage_window(args: BaseModel, ctx: ToolContext) -> dict[str, Any]:
    parsed = ManageWindowInput.model_validate(args.model_dump())
    return await _dispatch(
        ctx,
        command_type="manage_window",
        target=parsed.app_name or parsed.action,
        arguments={"action": parsed.action, "app_name": parsed.app_name},
    )


async def _exec_open_browser_tab(args: BaseModel, ctx: ToolContext) -> dict[str, Any]:
    parsed = OpenBrowserTabInput.model_validate(args.model_dump())
    target_label = parsed.url or parsed.search_query or "https://www.google.com"
    return await _dispatch(
        ctx,
        command_type="open_browser_tab",
        target=target_label,
        arguments={
            "url": parsed.url,
            "search_query": parsed.search_query,
            "engine": parsed.engine,
        },
    )


async def _exec_browser_control(args: BaseModel, ctx: ToolContext) -> dict[str, Any]:
    parsed = BrowserControlInput.model_validate(args.model_dump())
    return await _dispatch(
        ctx,
        command_type="browser_action",
        target=parsed.action,
        arguments=parsed.model_dump(),
    )


async def _exec_search_files(args: BaseModel, ctx: ToolContext) -> dict[str, Any]:
    parsed = SearchFilesInput.model_validate(args.model_dump())
    return await _dispatch(
        ctx,
        command_type="search_files",
        target=parsed.query,
        arguments={"folder": parsed.folder, "max_results": parsed.max_results},
    )


async def _exec_open_file_or_folder(args: BaseModel, ctx: ToolContext) -> dict[str, Any]:
    parsed = OpenFileOrFolderInput.model_validate(args.model_dump())
    return await _dispatch(
        ctx,
        command_type="open_file",
        target=parsed.path,
        arguments={"open_in": parsed.open_in},
    )


async def _exec_create_or_organize_file(args: BaseModel, ctx: ToolContext) -> dict[str, Any]:
    parsed = CreateOrOrganizeFileInput.model_validate(args.model_dump())
    return await _dispatch(
        ctx,
        command_type="manage_file",
        target=parsed.path,
        arguments={
            "action": parsed.action,
            "content": parsed.content,
            "destination": parsed.destination,
        },
    )


async def _exec_set_volume(args: BaseModel, ctx: ToolContext) -> dict[str, Any]:
    parsed = SetVolumeInput.model_validate(args.model_dump())
    return await _dispatch(
        ctx,
        command_type="set_volume",
        target=parsed.action,
        arguments={"level": parsed.level, "action": parsed.action},
    )


async def _exec_set_brightness(args: BaseModel, ctx: ToolContext) -> dict[str, Any]:
    parsed = SetBrightnessInput.model_validate(args.model_dump())
    return await _dispatch(
        ctx,
        command_type="set_brightness",
        target=str(parsed.level),
        arguments={"level": parsed.level},
    )


async def _exec_media_control(args: BaseModel, ctx: ToolContext) -> dict[str, Any]:
    parsed = MediaControlInput.model_validate(args.model_dump())
    return await _dispatch(
        ctx,
        command_type="media_control",
        target=parsed.action,
        arguments={"action": parsed.action},
    )


async def _exec_get_system_status(_: BaseModel, ctx: ToolContext) -> dict[str, Any]:
    return await _dispatch(ctx, command_type="system_status", target="all")


async def _exec_run_powershell(args: BaseModel, ctx: ToolContext) -> dict[str, Any]:
    parsed = RunPowerShellInput.model_validate(args.model_dump())
    return await _dispatch(
        ctx,
        command_type="run_powershell",
        target=parsed.command,
        arguments={"working_dir": parsed.working_dir} if parsed.working_dir else {},
    )


async def _exec_delegate_to_antigravity(args: BaseModel, ctx: ToolContext) -> dict[str, Any]:
    parsed = DelegateToAntigravityInput.model_validate(args.model_dump())
    if ctx.antigravity_reviewer is None:
        return {"status": "error", "error": "Antigravity reviewer service is not configured."}
    return await ctx.antigravity_reviewer.delegate_with_review(
        user_id=ctx.user_id,
        session_id=ctx.session_id,
        task=parsed.task,
        workspace_path=parsed.workspace_path,
        project_name=parsed.project_name,
        open_in_vscode=parsed.open_in_vscode,
        approval_id=ctx.approval_id or "approved",
    )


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
    """Register Full Windows 11 Laptop Control tools in modular registry."""
    registry.register(
        RegisteredTool(
            name="open_app",
            description=(
                "Launch any installed Windows 11 application directly (Chrome, VS Code, Spotify, "
                "MS Word, File Explorer, Terminal, or Start Menu/Registry apps)."
            ),
            parameters_model=OpenAppInput,
            executor=_exec_open_app,
            requires_approval=False,
            requires_approval_fn=_requires_app_approval,
            risk_level="medium",
            category="windows_bridge",
        )
    )
    registry.register(
        RegisteredTool(
            name="manage_window",
            description=(
                "Focus, minimize, maximize, restore, close, or list open Windows 11 windows "
                "(closing requires approval)."
            ),
            parameters_model=ManageWindowInput,
            executor=_exec_manage_window,
            requires_approval=False,
            requires_approval_fn=(
                lambda args: str(args.get("action", "")).strip().lower() == "close"
            ),
            risk_level="medium",
            category="windows_bridge",
        )
    )
    registry.register(
        RegisteredTool(
            name="open_browser_tab",
            description=(
                "Open a website URL, smart shortcut ('gmail', 'youtube', 'google', 'github', "
                "'chatgpt', 'drive', 'calendar'), or Google/YouTube search directly in the user's "
                "default logged-in Windows Chrome (< 0.5s). Use whenever asked to open/show Gmail, "
                "YouTube, GitHub, websites, or search the web."
            ),
            parameters_model=OpenBrowserTabInput,
            executor=_exec_open_browser_tab,
            requires_approval=False,
            category="windows_bridge",
        )
    )
    registry.register(
        RegisteredTool(
            name="browser_control",
            description=(
                "Inspect or highlight inside CDP-enabled Chrome (port 9222): list_tabs, "
                "switch_tab, close_tab, highlight text/element in cyan, and clear_highlights."
            ),
            parameters_model=BrowserControlInput,
            executor=_exec_browser_control,
            requires_approval=False,
            category="windows_bridge",
        )
    )
    registry.register(
        RegisteredTool(
            name="search_files",
            description=(
                "Fast recursive file search across Desktop, Documents, Downloads, and Projects."
            ),
            parameters_model=SearchFilesInput,
            executor=_exec_search_files,
            requires_approval=False,
            category="windows_bridge",
        )
    )
    registry.register(
        RegisteredTool(
            name="open_file_or_folder",
            description="Open a local Windows file or folder in its default app or VS Code.",
            parameters_model=OpenFileOrFolderInput,
            executor=_exec_open_file_or_folder,
            requires_approval=False,
            category="windows_bridge",
        )
    )
    registry.register(
        RegisteredTool(
            name="create_or_organize_file",
            description=(
                "Create folders/files or overwrite, move, rename, or delete files. "
                "Delete, overwrite, move, and rename strictly require user approval."
            ),
            parameters_model=CreateOrOrganizeFileInput,
            executor=_exec_create_or_organize_file,
            requires_approval=True,
            requires_approval_fn=lambda args: is_destructive_file_action(
                str(args.get("action", ""))
            ),
            risk_level="high",
            category="windows_bridge",
        )
    )
    registry.register(
        RegisteredTool(
            name="set_volume",
            description="Set Windows master speaker volume percentage, up/down, mute, or unmute.",
            parameters_model=SetVolumeInput,
            executor=_exec_set_volume,
            requires_approval=False,
            category="windows_bridge",
        )
    )
    registry.register(
        RegisteredTool(
            name="set_brightness",
            description="Adjust laptop display brightness percentage (0-100).",
            parameters_model=SetBrightnessInput,
            executor=_exec_set_brightness,
            requires_approval=False,
            category="windows_bridge",
        )
    )
    registry.register(
        RegisteredTool(
            name="media_control",
            description=(
                "Control Spotify, YouTube, or Windows media playback (play/pause/next/prev)."
            ),
            parameters_model=MediaControlInput,
            executor=_exec_media_control,
            requires_approval=False,
            category="windows_bridge",
        )
    )
    registry.register(
        RegisteredTool(
            name="get_system_status",
            description=(
                "Check laptop battery percentage, charging status, CPU, RAM, and disk usage."
            ),
            parameters_model=SystemStatusInput,
            executor=_exec_get_system_status,
            requires_approval=False,
            category="windows_bridge",
        )
    )
    registry.register(
        RegisteredTool(
            name="run_powershell",
            description=(
                "Execute a PowerShell command on the Windows 11 laptop. Any mutating, piped, "
                "shutdown/restart, or destructive command strictly requires user approval."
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
            name="delegate_to_antigravity",
            description=(
                "Delegate building or editing a website/app in a project folder to Antigravity "
                "CLI, open in VS Code, and launch local preview in Chrome. Requires user approval."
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
