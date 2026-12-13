"""Windows 11 volume (pycaw), brightness, media keys, system telemetry, and PowerShell."""

import asyncio
import ctypes
import socket
import sys
from pathlib import Path
from typing import Any

import psutil

MAX_OUTPUT_CHARS = 16_000

_MEDIA_VIRTUAL_KEYS: dict[str, int] = {
    "play": 0xB3,  # VK_MEDIA_PLAY_PAUSE
    "pause": 0xB3,  # VK_MEDIA_PLAY_PAUSE
    "play_pause": 0xB3,
    "next": 0xB0,  # VK_MEDIA_NEXT_TRACK
    "previous": 0xB1,  # VK_MEDIA_PREV_TRACK
    "prev": 0xB1,
    "stop": 0xB2,  # VK_MEDIA_STOP
}


def set_volume(
    *,
    level: int | None = None,
    action: str = "set",
) -> dict[str, Any]:
    """Set master volume percentage, step up/down, mute, or unmute via pycaw."""
    import comtypes
    from pycaw.pycaw import AudioUtilities

    normalized = action.strip().lower()
    if normalized not in {"set", "up", "down", "mute", "unmute"}:
        raise ValueError(f"Unsupported volume action '{action}'.")

    comtypes.CoInitialize()
    try:
        speakers = AudioUtilities.GetSpeakers()
        endpoint = getattr(speakers, "EndpointVolume", None)
        if endpoint is None:
            from ctypes import POINTER, cast

            from comtypes import CLSCTX_ALL
            from pycaw.pycaw import IAudioEndpointVolume

            interface = speakers.Activate(IAudioEndpointVolume._iid_, CLSCTX_ALL, None)
            endpoint = cast(interface, POINTER(IAudioEndpointVolume))

        current_scalar = float(endpoint.GetMasterVolumeLevelScalar())
        if normalized == "mute":
            endpoint.SetMute(1, None)
        elif normalized == "unmute":
            endpoint.SetMute(0, None)
        elif normalized == "up":
            delta = (level / 100.0) if level is not None else 0.10
            target = min(1.0, max(0.0, current_scalar + delta))
            endpoint.SetMute(0, None)
            endpoint.SetMasterVolumeLevelScalar(target, None)
        elif normalized == "down":
            delta = (level / 100.0) if level is not None else 0.10
            target = min(1.0, max(0.0, current_scalar - delta))
            endpoint.SetMasterVolumeLevelScalar(target, None)
        else:
            if level is None:
                raise ValueError("level (0-100) is required when action='set'.")
            target = min(1.0, max(0.0, float(level) / 100.0))
            endpoint.SetMute(0, None)
            endpoint.SetMasterVolumeLevelScalar(target, None)

        new_percent = round(float(endpoint.GetMasterVolumeLevelScalar()) * 100)
        muted = bool(endpoint.GetMute())
        return {
            "action": normalized,
            "volume_percent": new_percent,
            "muted": muted,
        }
    finally:
        comtypes.CoUninitialize()


def set_brightness(*, level: int) -> dict[str, Any]:
    """Set laptop display brightness percentage via screen-brightness-control."""
    import screen_brightness_control as sbc

    clamped = max(0, min(100, int(level)))
    sbc.set_brightness(clamped)
    current = sbc.get_brightness()
    applied = current[0] if isinstance(current, list) and current else clamped
    return {
        "requested_percent": clamped,
        "brightness_percent": int(applied),
    }


def media_control(*, action: str) -> dict[str, Any]:
    """Send native Windows hardware media keys for Spotify, YouTube, and media apps."""
    normalized = action.strip().lower()
    vk_code = _MEDIA_VIRTUAL_KEYS.get(normalized)
    if vk_code is None:
        raise ValueError(
            f"Unsupported media action '{action}'. Use play, pause, next, previous, or stop."
        )

    if sys.platform != "win32":
        raise OSError("Windows media key control is only supported on Windows.")

    user32 = ctypes.windll.user32
    keyeventf_extendedkey = 0x0001
    keyeventf_keyup = 0x0002
    user32.keybd_event(vk_code, 0, keyeventf_extendedkey, 0)
    user32.keybd_event(vk_code, 0, keyeventf_extendedkey | keyeventf_keyup, 0)
    return {"action": normalized, "dispatched": True}


def get_system_status() -> dict[str, Any]:
    """Collect real-time Windows 11 laptop CPU, RAM, disk, and battery metrics."""
    cpu_pct = psutil.cpu_percent(interval=0.2)
    mem = psutil.virtual_memory()
    disk = psutil.disk_usage(str(Path.home().anchor or "C:\\"))
    battery = psutil.sensors_battery()

    battery_info: dict[str, Any] = {
        "present": battery is not None,
        "percent": round(float(battery.percent), 1) if battery is not None else None,
        "power_plugged": bool(battery.power_plugged) if battery is not None else None,
        "secs_left": (
            int(battery.secsleft)
            if battery is not None and isinstance(battery.secsleft, (int, float))
            and battery.secsleft >= 0
            else None
        ),
    }
    return {
        "hostname": socket.gethostname(),
        "cpu_percent": round(float(cpu_pct), 1),
        "ram_percent": round(float(mem.percent), 1),
        "ram_used_gb": round(mem.used / (1024**3), 2),
        "ram_total_gb": round(mem.total / (1024**3), 2),
        "disk_percent": round(float(disk.percent), 1),
        "disk_free_gb": round(disk.free / (1024**3), 2),
        "battery": battery_info,
    }


def _truncate(text: str) -> str:
    if len(text) <= MAX_OUTPUT_CHARS:
        return text
    return text[:MAX_OUTPUT_CHARS] + "\n...[truncated]..."


def _resolve_working_dir(working_dir: str | None) -> str | None:
    if not working_dir:
        return None
    resolved = Path(working_dir).expanduser().resolve()
    if not resolved.is_dir():
        raise FileNotFoundError(f"Working directory does not exist: {working_dir}")
    return str(resolved)


async def execute_powershell(
    command: str,
    *,
    working_dir: str | None = None,
    timeout_seconds: float = 45.0,
) -> dict[str, Any]:
    """Execute a PowerShell command non-interactively with strict timeout enforcement."""
    cwd = await asyncio.to_thread(_resolve_working_dir, working_dir)

    process = await asyncio.create_subprocess_exec(
        "powershell.exe",
        "-NoProfile",
        "-NonInteractive",
        "-ExecutionPolicy",
        "Bypass",
        "-Command",
        command,
        cwd=cwd,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
    )

    try:
        stdout_bytes, stderr_bytes = await asyncio.wait_for(
            process.communicate(),
            timeout=timeout_seconds,
        )
    except TimeoutError:
        process.kill()
        await process.communicate()
        raise TimeoutError(
            f"PowerShell command timed out after {timeout_seconds:.0f}s."
        ) from None

    stdout = _truncate(stdout_bytes.decode("utf-8", errors="replace").strip())
    stderr = _truncate(stderr_bytes.decode("utf-8", errors="replace").strip())
    return {
        "exit_code": process.returncode,
        "stdout": stdout,
        "stderr": stderr,
        "working_dir": cwd,
    }
