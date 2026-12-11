"""Non-interactive Windows PowerShell command executor with strict timeout & output caps."""

import asyncio
from pathlib import Path
from typing import Any

MAX_OUTPUT_CHARS = 16_000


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
