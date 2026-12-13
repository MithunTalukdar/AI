"""Windows 11 local file search, default/VS Code opening, and safe file management."""

import os
import shutil
import subprocess
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from windows_bridge.config import BridgeSettings
from windows_bridge.executors.app_control import resolve_app_executable

_SKIP_DIR_NAMES: frozenset[str] = frozenset(
    {
        ".git",
        "node_modules",
        ".venv",
        "venv",
        "__pycache__",
        ".next",
        ".pytest_cache",
        ".ruff_cache",
        "appdata",
        "$recycle.bin",
        "system volume information",
    }
)


def _resolve_search_roots(folder: str, settings: BridgeSettings) -> list[Path]:
    home = Path.home()
    named: dict[str, list[Path]] = {
        "desktop": [home / "Desktop", home / "OneDrive" / "Desktop"],
        "documents": [home / "Documents", home / "OneDrive" / "Documents"],
        "downloads": [home / "Downloads"],
        "projects": list(settings.allowed_workspace_paths),
        "home": [home],
    }
    key = folder.strip().lower()
    if key == "all" or not key:
        candidates = [
            *named["desktop"],
            *named["documents"],
            *named["downloads"],
            *named["projects"],
        ]
        seen: list[Path] = []
        for root in candidates:
            resolved = root.resolve()
            if resolved.is_dir() and resolved not in seen:
                seen.append(resolved)
        return seen

    if key in named:
        return [p.resolve() for p in named[key] if p.resolve().is_dir()]

    explicit = Path(folder).expanduser().resolve()
    if explicit.is_dir():
        return [explicit]
    raise FileNotFoundError(f"Search folder '{folder}' does not exist.")


def _assert_not_system_critical(target: Path) -> None:
    """Block mutations inside Windows system folders or drive roots."""
    resolved = target.resolve()
    if resolved == Path(resolved.anchor):
        raise PermissionError(f"Refusing write/delete on drive root '{resolved}'.")

    lower = str(resolved).lower()
    protected_prefixes = (
        r"c:\windows",
        r"c:\program files",
        r"c:\program files (x86)",
        r"c:\programdata",
        r"c:\users\default",
    )
    for prefix in protected_prefixes:
        if lower == prefix or lower.startswith(f"{prefix}\\"):
            raise PermissionError(f"Refusing mutation on protected system path '{resolved}'.")


def search_files(
    query: str,
    *,
    folder: str = "all",
    max_results: int = 20,
    settings: BridgeSettings | None = None,
) -> dict[str, Any]:
    """Recursively search files/folders across Desktop, Documents, Downloads, and Projects."""
    active_settings = settings or BridgeSettings()
    clamped = max(1, min(int(max_results), 50))
    needle = query.strip().lower()
    if not needle:
        raise ValueError("Search query cannot be empty.")

    roots = _resolve_search_roots(folder, active_settings)
    matches: list[dict[str, Any]] = []
    deadline = time.monotonic() + 4.0
    max_depth = 6

    stack: list[tuple[Path, int]] = [(r, 0) for r in reversed(roots)]
    while stack and len(matches) < clamped and time.monotonic() < deadline:
        current_dir, depth = stack.pop()
        if depth > max_depth:
            continue
        try:
            with os.scandir(current_dir) as entries:
                for entry in entries:
                    if len(matches) >= clamped or time.monotonic() >= deadline:
                        break
                    name_lower = entry.name.lower()
                    if name_lower in _SKIP_DIR_NAMES:
                        continue
                    try:
                        is_dir = entry.is_dir(follow_symlinks=False)
                        if needle in name_lower:
                            stat = entry.stat(follow_symlinks=False)
                            matches.append(
                                {
                                    "name": entry.name,
                                    "path": str(Path(entry.path)),
                                    "is_dir": is_dir,
                                    "size_bytes": 0 if is_dir else stat.st_size,
                                    "modified_at": datetime.fromtimestamp(
                                        stat.st_mtime, tz=UTC
                                    ).isoformat(),
                                }
                            )
                        if is_dir and depth < max_depth:
                            stack.append((Path(entry.path), depth + 1))
                    except OSError:
                        continue
        except OSError:
            continue

    return {
        "query": query,
        "folder": folder,
        "count": len(matches),
        "roots_searched": [str(r) for r in roots],
        "items": matches,
    }


def open_file_or_folder(
    path: str,
    *,
    open_in: str = "default",
) -> dict[str, Any]:
    """Open an existing local file or folder in its default Windows app or VS Code."""
    resolved = Path(path).expanduser().resolve()
    if not resolved.exists():
        raise FileNotFoundError(f"Path '{path}' does not exist.")

    mode = open_in.strip().lower()
    if mode in {"vscode", "code"}:
        code_bin = resolve_app_executable("code")
        if not code_bin:
            raise FileNotFoundError("VS Code executable was not found on this laptop.")
        cmd = (
            ["cmd.exe", "/c", code_bin, str(resolved)]
            if code_bin.lower().endswith((".cmd", ".bat"))
            else [code_bin, str(resolved)]
        )
        proc = subprocess.Popen(
            cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, shell=False
        )
        return {
            "opened": True,
            "path": str(resolved),
            "app": "vscode",
            "pid": proc.pid,
        }

    os.startfile(str(resolved))  # type: ignore[attr-defined]
    return {
        "opened": True,
        "path": str(resolved),
        "app": "default",
    }


def create_or_organize_file(
    action: str,
    *,
    path: str,
    content: str | None = None,
    destination: str | None = None,
) -> dict[str, Any]:
    """Create, append, overwrite, mkdir, move, rename, or delete a local file safely."""
    normalized = action.strip().lower()
    valid = {"create", "overwrite", "append", "mkdir", "move", "rename", "delete"}
    if normalized not in valid:
        raise ValueError(f"Unsupported file action '{action}'.")

    target = Path(path).expanduser().resolve()
    _assert_not_system_critical(target)

    if normalized == "mkdir":
        target.mkdir(parents=True, exist_ok=True)
        return {"action": "mkdir", "path": str(target), "ok": True}

    if normalized == "create":
        if target.exists():
            raise FileExistsError(
                f"File '{target}' already exists. Use action='overwrite' (requires approval)."
            )
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content or "", encoding="utf-8")
        return {"action": "create", "path": str(target), "bytes_written": len(content or "")}

    if normalized == "overwrite":
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content or "", encoding="utf-8")
        return {"action": "overwrite", "path": str(target), "bytes_written": len(content or "")}

    if normalized == "append":
        target.parent.mkdir(parents=True, exist_ok=True)
        with target.open("a", encoding="utf-8") as fh:
            fh.write(content or "")
        return {"action": "append", "path": str(target), "bytes_appended": len(content or "")}

    if normalized in {"move", "rename"}:
        if not target.exists():
            raise FileNotFoundError(f"Source path '{target}' does not exist.")
        if not destination or not destination.strip():
            raise ValueError("destination is required for move or rename.")
        dest_raw = Path(destination.strip()).expanduser()
        dest_path = (
            (target.parent / dest_raw).resolve()
            if normalized == "rename" and not dest_raw.is_absolute()
            else dest_raw.resolve()
        )
        _assert_not_system_critical(dest_path)
        dest_path.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(str(target), str(dest_path))
        return {
            "action": normalized,
            "source": str(target),
            "destination": str(dest_path),
            "ok": True,
        }

    # normalized == "delete"
    if not target.exists():
        raise FileNotFoundError(f"Path '{target}' does not exist.")
    if target.is_dir():
        shutil.rmtree(target)
    else:
        target.unlink()
    return {"action": "delete", "path": str(target), "deleted": True}
