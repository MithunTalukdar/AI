"""Direct Windows 11 application launch & window management (App Paths, Start Menu, pygetwindow)."""

import ctypes
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

if sys.platform == "win32":
    import winreg
else:
    winreg = None  # type: ignore[assignment]

_DISALLOWED_CHARS_RE = re.compile(r"[;&|`$<>\"\'\n\r]")

# Known desktop aliases mapped to Windows executable / launcher paths
APP_ALIAS_CANDIDATES: dict[str, list[str]] = {
    "notepad": ["notepad.exe"],
    "calc": ["calc.exe"],
    "calculator": ["calc.exe"],
    "mspaint": ["mspaint.exe"],
    "paint": ["mspaint.exe"],
    "explorer": ["explorer.exe"],
    "file explorer": ["explorer.exe"],
    "taskmgr": ["taskmgr.exe"],
    "task manager": ["taskmgr.exe"],
    "wt": ["wt.exe"],
    "terminal": ["wt.exe", "powershell.exe"],
    "powershell": ["powershell.exe"],
    "cmd": ["cmd.exe"],
    "chrome": [
        "chrome.exe",
        r"%ProgramFiles%\Google\Chrome\Application\chrome.exe",
        r"%ProgramFiles(x86)%\Google\Chrome\Application\chrome.exe",
        r"%LocalAppData%\Google\Chrome\Application\chrome.exe",
    ],
    "google chrome": [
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
    "vs code": [
        "code.cmd",
        "code.exe",
        r"%LocalAppData%\Programs\Microsoft VS Code\Code.exe",
    ],
    "spotify": [
        r"%AppData%\Spotify\Spotify.exe",
        r"%LocalAppData%\Microsoft\WindowsApps\Spotify.exe",
        "spotify.exe",
    ],
    "word": [
        "winword.exe",
        r"%ProgramFiles%\Microsoft Office\root\Office16\WINWORD.EXE",
        r"%ProgramFiles(x86)%\Microsoft Office\root\Office16\WINWORD.EXE",
    ],
    "ms word": [
        "winword.exe",
        r"%ProgramFiles%\Microsoft Office\root\Office16\WINWORD.EXE",
        r"%ProgramFiles(x86)%\Microsoft Office\root\Office16\WINWORD.EXE",
    ],
    "winword": [
        "winword.exe",
        r"%ProgramFiles%\Microsoft Office\root\Office16\WINWORD.EXE",
        r"%ProgramFiles(x86)%\Microsoft Office\root\Office16\WINWORD.EXE",
    ],
    "excel": [
        "excel.exe",
        r"%ProgramFiles%\Microsoft Office\root\Office16\EXCEL.EXE",
        r"%ProgramFiles(x86)%\Microsoft Office\root\Office16\EXCEL.EXE",
    ],
    "powerpoint": [
        "powerpnt.exe",
        r"%ProgramFiles%\Microsoft Office\root\Office16\POWERPNT.EXE",
        r"%ProgramFiles(x86)%\Microsoft Office\root\Office16\POWERPNT.EXE",
    ],
    "outlook": [
        "olk.exe",
        "outlook.exe",
        r"%ProgramFiles%\Microsoft Office\root\Office16\OUTLOOK.EXE",
    ],
    "vlc": [
        "vlc.exe",
        r"%ProgramFiles%\VideoLAN\VLC\vlc.exe",
        r"%ProgramFiles(x86)%\VideoLAN\VLC\vlc.exe",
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

_WINDOW_TITLE_HINTS: dict[str, tuple[str, ...]] = {
    "vscode": ("visual studio code", "code"),
    "code": ("visual studio code", "code"),
    "chrome": ("google chrome", "chrome"),
    "edge": ("microsoft edge", "edge"),
    "explorer": ("file explorer", "explorer"),
    "terminal": ("windows powershell", "terminal", "command prompt"),
    "word": ("word",),
    "ms word": ("word",),
    "spotify": ("spotify",),
}


def _lookup_registry_app_path(exe_names: list[str]) -> str | None:
    """Query Windows Registry App Paths (HKCU / HKLM) for installed executables."""
    if winreg is None:
        return None
    subkey_bases = (
        r"SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths",
        r"SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\App Paths",
    )
    hives = (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE)
    for exe in exe_names:
        base_exe = exe if exe.lower().endswith(".exe") else f"{exe}.exe"
        for hive in hives:
            for base_subkey in subkey_bases:
                try:
                    with winreg.OpenKey(hive, f"{base_subkey}\\{base_exe}") as key:
                        raw_val, _ = winreg.QueryValueEx(key, None)
                        cleaned = os.path.expandvars(str(raw_val)).strip().strip('"')
                        if cleaned and Path(cleaned).is_file():
                            return cleaned
                except OSError:
                    continue
    return None


def _lookup_start_menu_shortcut(query: str) -> str | None:
    """Search Windows Start Menu folders for matching .lnk shortcuts."""
    lowered = query.strip().lower()
    if not lowered:
        return None
    roots = [
        Path(os.path.expandvars(r"%ProgramData%\Microsoft\Windows\Start Menu\Programs")),
        Path(os.path.expandvars(r"%AppData%\Microsoft\Windows\Start Menu\Programs")),
    ]
    exact_match: Path | None = None
    partial_match: Path | None = None
    for root in roots:
        if not root.is_dir():
            continue
        try:
            for lnk in root.rglob("*.lnk"):
                stem = lnk.stem.lower()
                if stem == lowered:
                    exact_match = lnk
                    break
                if lowered in stem and partial_match is None and "uninstall" not in stem:
                    partial_match = lnk
        except OSError:
            continue
        if exact_match is not None:
            break
    chosen = exact_match or partial_match
    return str(chosen) if chosen else None


def _lookup_uwp_app_id(query: str) -> str | None:
    """Lookup Windows Store / UWP AppID via Get-StartApps for modern apps like Spotify."""
    if sys.platform != "win32":
        return None
    safe_q = query.replace("'", "").strip()
    if not safe_q:
        return None
    try:
        ps_cmd = (
            "$apps = Get-StartApps | Where-Object { $_.Name -like '*"
            + safe_q
            + "*' } | Select-Object -First 1 -ExpandProperty AppID; "
            "if ($apps) { Write-Output $apps }"
        )
        proc = subprocess.run(
            ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", ps_cmd],
            capture_output=True,
            text=True,
            timeout=4,
            check=False,
        )
        app_id = proc.stdout.strip().splitlines()[0].strip() if proc.stdout.strip() else ""
        if app_id:
            return f"shell:AppsFolder\\{app_id}"
    except Exception:
        return None
    return None


def resolve_app_executable(app_name: str) -> str | None:
    """Resolve an alias, Registry App Path, Start Menu shortcut, UWP AppID, or PATH binary."""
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

    reg_match = _lookup_registry_app_path([key, *[Path(c).stem for c in candidates]])
    if reg_match:
        return reg_match

    lnk_match = _lookup_start_menu_shortcut(key)
    if lnk_match:
        return lnk_match

    return _lookup_uwp_app_id(key)


def open_app(
    app_name: str,
    arguments: list[str] | None = None,
) -> dict[str, Any]:
    """Launch a resolved Windows application safely with shell=False."""
    executable = resolve_app_executable(app_name)
    if executable is None:
        raise FileNotFoundError(
            f"Application '{app_name}' could not be resolved safely on this Windows machine."
        )

    safe_args = [
        str(arg) for arg in (arguments or []) if not _DISALLOWED_CHARS_RE.search(str(arg))
    ]
    lower_exec = executable.lower()

    if lower_exec.startswith("shell:appsfolder\\"):
        cmd = ["explorer.exe", executable]
        proc = subprocess.Popen(
            cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, shell=False
        )
        return {
            "launched": True,
            "app_name": app_name,
            "executable": executable,
            "pid": proc.pid,
        }

    if lower_exec.endswith(".lnk") and not safe_args:
        os.startfile(executable)  # type: ignore[attr-defined]
        return {
            "launched": True,
            "app_name": app_name,
            "executable": executable,
            "pid": None,
        }

    cmd = [executable, *safe_args]
    if lower_exec.endswith(".cmd") or lower_exec.endswith(".bat"):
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


def launch_windows_app(
    app_name: str,
    arguments: list[str] | None = None,
) -> dict[str, Any]:
    """Backwards-compatible alias for open_app."""
    return open_app(app_name=app_name, arguments=arguments)


def _bring_window_to_front(win: Any) -> None:
    """Reliably restore and foreground a pygetwindow window on Windows 11."""
    hwnd = getattr(win, "_hWnd", None)
    if sys.platform == "win32" and hwnd:
        user32 = ctypes.windll.user32
        if getattr(win, "isMinimized", False):
            user32.ShowWindow(int(hwnd), 9)  # SW_RESTORE
        user32.SetForegroundWindow(int(hwnd))
    try:
        win.activate()
    except Exception:
        pass


def manage_window(action: str, app_name: str = "") -> dict[str, Any]:
    """Focus, minimize, maximize, restore, close, or list open Windows desktop windows."""
    import pygetwindow as gw

    normalized_action = action.strip().lower()
    valid_actions = {"list", "focus", "minimize", "maximize", "restore", "close"}
    if normalized_action not in valid_actions:
        raise ValueError(f"Unsupported window action '{action}'.")

    all_windows = [w for w in gw.getAllWindows() if str(getattr(w, "title", "")).strip()]

    if normalized_action == "list":
        titles = [str(w.title).strip() for w in all_windows[:30]]
        return {"action": "list", "count": len(titles), "windows": titles}

    needle = app_name.strip().lower()
    if not needle:
        raise ValueError("app_name is required when managing a specific window.")

    search_terms = _WINDOW_TITLE_HINTS.get(needle, (needle,))
    matched = [
        w
        for w in all_windows
        if any(term in str(w.title).lower() for term in search_terms)
    ]
    if not matched:
        raise LookupError(f"No open window matching '{app_name}' was found.")

    target_win = matched[0]
    title = str(target_win.title).strip()

    if normalized_action == "focus":
        _bring_window_to_front(target_win)
    elif normalized_action == "minimize":
        target_win.minimize()
    elif normalized_action == "maximize":
        target_win.maximize()
    elif normalized_action == "restore":
        target_win.restore()
    elif normalized_action == "close":
        target_win.close()

    return {
        "action": normalized_action,
        "app_name": app_name,
        "window_title": title,
        "matched_count": len(matched),
    }
