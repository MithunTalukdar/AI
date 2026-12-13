"""Antigravity CLI / Coding Agent delegation with VS Code + auto Chrome preview."""

import asyncio
import json
import os
import re
import shutil
import subprocess
from pathlib import Path
from typing import Any

from windows_bridge.config import BridgeSettings
from windows_bridge.executors.app_control import resolve_app_executable
from windows_bridge.executors.browser_control import execute_browser_action

MAX_TAIL_CHARS = 12_000
_LOCAL_URL_RE = re.compile(r"https?://(?:localhost|127\.0\.0\.1):\d{2,5}[^\s\"'<>]*", re.I)


def validate_workspace_path(raw_path: str, allowed_roots: list[Path]) -> Path:
    """Resolve target workspace and ensure it resides within an allowed root."""
    candidate = Path(raw_path).expanduser().resolve()
    if not allowed_roots:
        raise PermissionError("ALLOWED_WORKSPACES is empty; refusing arbitrary directory access.")

    for root in allowed_roots:
        try:
            candidate.relative_to(root)
            return candidate
        except ValueError:
            continue

    allowed_str = ", ".join(str(r) for r in allowed_roots)
    raise PermissionError(
        f"Workspace '{candidate}' is outside ALLOWED_WORKSPACES ({allowed_str})."
    )


def resolve_project_workspace(
    *,
    workspace_path: str | None,
    project_name: str | None,
    settings: BridgeSettings,
) -> Path:
    """Resolve and validate either explicit workspace_path or friendly project_name."""
    if workspace_path and workspace_path.strip():
        return validate_workspace_path(workspace_path.strip(), settings.allowed_workspace_paths)

    if not settings.allowed_workspace_paths:
        raise PermissionError("ALLOWED_WORKSPACES is empty; cannot derive project workspace.")

    slug = re.sub(r"[^a-zA-Z0-9_-]+", "-", (project_name or "jarvis-app").strip()).strip("-_")
    slug = slug or "jarvis-app"
    candidate = settings.allowed_workspace_paths[0] / slug
    return validate_workspace_path(str(candidate), settings.allowed_workspace_paths)


def find_agy_cli(configured_path: str = "") -> str | None:
    """Locate local `agy` CLI executable if installed."""
    if configured_path.strip():
        expanded = Path(os.path.expandvars(configured_path.strip())).expanduser()
        if expanded.is_file():
            return str(expanded)
    for name in ("agy", "agy.exe", "agy.cmd"):
        found = shutil.which(name)
        if found:
            return found
    return None


def _collect_workspace_snapshot(workspace: Path) -> dict[str, Any]:
    """Capture concise git diff / file tree snapshot for the Gemini brain reviewer."""
    snapshot: dict[str, Any] = {"is_git_repo": False, "files": []}

    if (workspace / ".git").exists() and shutil.which("git"):
        snapshot["is_git_repo"] = True
        try:
            status_proc = subprocess.run(
                ["git", "status", "--short"],
                cwd=str(workspace),
                capture_output=True,
                text=True,
                timeout=10,
                check=False,
            )
            diff_proc = subprocess.run(
                ["git", "diff", "--stat"],
                cwd=str(workspace),
                capture_output=True,
                text=True,
                timeout=10,
                check=False,
            )
            snapshot["git_status"] = status_proc.stdout.strip()[:4000]
            snapshot["git_diff_stat"] = diff_proc.stdout.strip()[:4000]
        except Exception:
            pass

    top_files: list[str] = []
    for item in sorted(workspace.iterdir(), key=lambda p: p.name.lower())[:40]:
        if item.name in {"node_modules", ".git", ".venv", "__pycache__", ".next"}:
            continue
        top_files.append(f"{item.name}/" if item.is_dir() else item.name)
    snapshot["files"] = top_files
    return snapshot


def _launch_ide(workspace: Path, ide_bin: str | None) -> bool:
    if not ide_bin:
        return False
    launch_cmd = (
        ["cmd.exe", "/c", ide_bin, str(workspace)]
        if ide_bin.lower().endswith((".cmd", ".bat"))
        else [ide_bin, str(workspace)]
    )
    try:
        subprocess.Popen(
            launch_cmd,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            shell=False,
        )
        return True
    except Exception:
        return False


def _detect_preview_url(summary: str, workspace: Path) -> str | None:
    match = _LOCAL_URL_RE.search(summary)
    if match:
        return match.group(0).rstrip(".,);")
    for rel in ("index.html", "public/index.html", "dist/index.html"):
        candidate = workspace / rel
        if candidate.is_file():
            return candidate.resolve().as_uri()
    return None


async def execute_antigravity_task(
    *,
    task: str,
    workspace_path: str | None = None,
    project_name: str | None = None,
    round_num: int = 1,
    open_in_vscode: bool = True,
    open_preview_in_chrome: bool = True,
    settings: BridgeSettings,
) -> dict[str, Any]:
    """Run Antigravity CLI in workspace, open VS Code, and auto-open any preview URL in Chrome."""
    workspace = resolve_project_workspace(
        workspace_path=workspace_path,
        project_name=project_name,
        settings=settings,
    )
    workspace.mkdir(parents=True, exist_ok=True)

    agy_bin = find_agy_cli(settings.agy_cli_path)
    result_payload: dict[str, Any]

    if agy_bin is not None:
        cmd = [agy_bin, "-p", task, "--output-format", "json", "--mode", "accept-edits"]
        if agy_bin.lower().endswith((".cmd", ".bat")):
            cmd = [
                "cmd.exe",
                "/c",
                agy_bin,
                "-p",
                task,
                "--output-format",
                "json",
                "--mode",
                "accept-edits",
            ]

        proc = await asyncio.create_subprocess_exec(
            *cmd,
            cwd=str(workspace),
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
        try:
            out_b, err_b = await asyncio.wait_for(
                proc.communicate(),
                timeout=settings.antigravity_timeout_seconds,
            )
        except TimeoutError:
            proc.kill()
            await proc.communicate()
            return {
                "executor": "agy_cli",
                "round": round_num,
                "workspace": str(workspace),
                "retryable": True,
                "summary": (
                    f"Antigravity CLI timed out after {settings.antigravity_timeout_seconds:.0f}s."
                ),
                "snapshot": _collect_workspace_snapshot(workspace),
            }

        stdout = out_b.decode("utf-8", errors="replace").strip()[-MAX_TAIL_CHARS:]
        stderr = err_b.decode("utf-8", errors="replace").strip()[-4000:]

        parsed_json: Any = None
        if stdout:
            try:
                parsed_json = json.loads(stdout)
            except json.JSONDecodeError:
                parsed_json = None

        if isinstance(parsed_json, dict):
            summary = str(
                parsed_json.get("result")
                or parsed_json.get("summary")
                or parsed_json.get("response")
                or stdout
            )
        else:
            summary = stdout or stderr or f"agy exited with code {proc.returncode}"

        result_payload = {
            "executor": "agy_cli",
            "round": round_num,
            "workspace": str(workspace),
            "exit_code": proc.returncode,
            "summary": summary[:6000],
            "stderr": stderr,
            "snapshot": _collect_workspace_snapshot(workspace),
        }
    else:
        ide_bin = (
            settings.antigravity_ide_path.strip()
            or resolve_app_executable("antigravity")
            or resolve_app_executable("code")
        )
        opened_ide = await asyncio.to_thread(_launch_ide, workspace, ide_bin)
        snapshot = _collect_workspace_snapshot(workspace)
        summary = (
            f"Headless 'agy' CLI was not found on PATH. "
            f"{'Opened workspace in IDE (' + str(ide_bin) + '). ' if opened_ide else ''}"
            f"Workspace '{workspace}' prepared ({len(snapshot.get('files', []))} entries)."
        )
        result_payload = {
            "executor": "workspace_ide_fallback",
            "round": round_num,
            "workspace": str(workspace),
            "opened_ide": opened_ide,
            "ide_executable": ide_bin,
            "retryable": False,
            "summary": summary,
            "snapshot": snapshot,
        }

    # Open finished project in VS Code if requested
    if open_in_vscode:
        vscode_bin = resolve_app_executable("code")
        result_payload["opened_vscode"] = await asyncio.to_thread(
            _launch_ide, workspace, vscode_bin
        )
    else:
        result_payload["opened_vscode"] = False

    # Auto-open detected localhost/index.html preview in Chrome tab
    preview_url = _detect_preview_url(str(result_payload.get("summary", "")), workspace)
    result_payload["preview_url"] = preview_url
    result_payload["opened_preview"] = False
    if open_preview_in_chrome and preview_url:
        try:
            await execute_browser_action(
                action="open_url",
                url=preview_url,
                settings=settings,
            )
            result_payload["opened_preview"] = True
        except Exception as exc:
            result_payload["preview_error"] = str(exc)

    return result_payload
