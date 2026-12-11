"""Safe Windows 11 application launcher without shell=True."""

import os
import re
import shutil
import subprocess
from pathlib import Path
from typing import Any

_DISALLOWED_CHARS_RE = re.compile(r"[;&|`$<>\"\'\n\r]")

# Known desktop aliases mapped to Windows executable / launcher paths
APP_ALIAS_CANDIDATES: dict[str, list[str]] = {
    "notepad": ["notepad.exe"],
    "calc": ["calc.exe"],
    "calculator": ["calc.exe"],
    "mspaint": ["mspaint.exe"],
    "paint": ["mspaint.exe"],
    "explorer": ["explorer.exe"],
    "taskmgr": ["taskmgr.exe"],
    "wt": ["wt.exe"],
    "terminal": ["wt.exe", "powershell.exe"],
    "chrome": [
        "chrome.exe",
        r"%ProgramFiles%\Google\Chrome\Application\chrome.exe",
        r"%ProgramFiles(x86)%\Google\Chrome\Application\chrome.exe",
        r"%LocalAppData%\Google\Chrome\Application\chrome.exe",
    ],
    "edge": [
        "msedge.exe",
        r"%ProgramFiles(x86)%\Microsoft\Edge\Application\msedge.exe",
        r"%ProgramFiles%\Microsoft\Edge\Application\msedge.exe",
    ],
    "msedge": [
        "msedge.exe",
        r"%ProgramFiles(x86)%\Microsoft\Edge\Application\msedge.exe",
        r"%ProgramFiles%\Microsoft\Edge\Application\msedge.exe",
    ],
    "code": [
        "code.cmd",
        "code.exe",
        r"%LocalAppData%\Programs\Microsoft VS Code\Code.exe",
    ],
    "vscode": [
        "code.cmd",
        "code.exe",
        r"%LocalAppData%\Programs\Microsoft VS Code\Code.exe",
    ],
    "antigravity": [
        "antigravity-ide.cmd",
        r"%LocalAppData%\Programs\Antigravity IDE\Antigravity IDE.exe",
    ],
    "antigravity-ide": [
        "antigravity-ide.cmd",
        r"%LocalAppData%\Programs\Antigravity IDE\Antigravity IDE.exe",
    ],
}


def resolve_app_executable(app_name: str) -> str | None:
    """Resolve an alias or safe executable path on Windows 11."""
    cleaned = app_name.strip()
    if not cleaned or _DISALLOWED_CHARS_RE.search(cleaned):
        return None

    key = cleaned.lower().removesuffix(".exe")
    candidates = APP_ALIAS_CANDIDATES.get(key, [cleaned])

    for candidate in candidates:
        expanded = os.path.expandvars(candidate)
        if Path(expanded).is_file():
            return expanded
        found = shutil.which(expanded)
        if found:
            return found
    return None


def launch_windows_app(
    app_name: str,
    arguments: list[str] | None = None,
) -> dict[str, Any]:
    """Launch a resolved Windows executable cleanly with shell=False."""
    executable = resolve_app_executable(app_name)
    if executable is None:
        raise FileNotFoundError(
            f"Application '{app_name}' could not be resolved safely on this Windows machine."
        )

    safe_args = [str(arg) for arg in (arguments or []) if not _DISALLOWED_CHARS_RE.search(str(arg))]
    cmd = [executable, *safe_args]
    if executable.lower().endswith(".cmd") or executable.lower().endswith(".bat"):
        cmd = ["cmd.exe", "/c", executable, *safe_args]

    proc = subprocess.Popen(
        cmd,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        shell=False,
    )
    return {
        "launched": True,
        "app_name": app_name,
        "executable": executable,
        "pid": proc.pid,
    }
