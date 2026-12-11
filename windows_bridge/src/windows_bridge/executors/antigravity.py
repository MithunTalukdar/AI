"""Antigravity CLI (agy) / Workspace delegation executor with path-allowlist protection."""

import asyncio
import json
import os
import shutil
import subprocess
from pathlib import Path
from typing import Any

from windows_bridge.config import BridgeSettings
from windows_bridge.executors.apps import resolve_app_executable

MAX_TAIL_CHARS = 12_000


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


async def execute_antigravity_task(
    *,
    task: str,
    workspace_path: str,
    round_num: int,
    settings: BridgeSettings,
) -> dict[str, Any]:
    """Run an Antigravity CLI task in workspace_path or fall back cleanly to IDE launch."""
    workspace = validate_workspace_path(workspace_path, settings.allowed_workspace_paths)
    workspace.mkdir(parents=True, exist_ok=True)

    agy_bin = find_agy_cli(settings.agy_cli_path)
    if agy_bin is not None:
        cmd = [agy_bin, "-p", task, "--output-format", "json", "--mode", "accept-edits"]
        if agy_bin.lower().endswith(".cmd") or agy_bin.lower().endswith(".bat"):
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

        summary = ""
        if isinstance(parsed_json, dict):
            summary = str(
                parsed_json.get("result")
                or parsed_json.get("summary")
                or parsed_json.get("response")
                or stdout
            )
        else:
            summary = stdout or stderr or f"agy exited with code {proc.returncode}"

        return {
            "executor": "agy_cli",
            "round": round_num,
            "workspace": str(workspace),
            "exit_code": proc.returncode,
            "summary": summary[:6000],
            "stderr": stderr,
            "snapshot": _collect_workspace_snapshot(workspace),
        }

    # Graceful fallback: open workspace in Antigravity IDE or VS Code if available
    ide_bin = (
        settings.antigravity_ide_path.strip()
        or resolve_app_executable("antigravity")
        or resolve_app_executable("code")
    )
    opened_ide = False
    if ide_bin:
        launch_cmd = (
            ["cmd.exe", "/c", ide_bin, str(workspace)]
            if ide_bin.lower().endswith((".cmd", ".bat"))
            else [ide_bin, str(workspace)]
        )
        try:
            await asyncio.to_thread(
                subprocess.Popen,
                launch_cmd,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                shell=False,
            )
            opened_ide = True
        except Exception:
            opened_ide = False

    snapshot = _collect_workspace_snapshot(workspace)
    return {
        "executor": "workspace_ide_fallback",
        "round": round_num,
        "workspace": str(workspace),
        "opened_ide": opened_ide,
        "ide_executable": ide_bin,
        "retryable": False,
        "summary": (
            f"Headless 'agy' CLI was not found on PATH. "
            f"{'Opened workspace in IDE (' + str(ide_bin) + '). ' if opened_ide else ''}"
            f"Workspace '{workspace}' prepared "
            f"({len(snapshot.get('files', []))} top-level entries). "
            "Install `agy` CLI (or set AGY_CLI_PATH) to enable autonomous headless edits."
        ),
        "snapshot": snapshot,
    }
