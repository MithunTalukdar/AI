"""Tests for Windows Bridge executors, workspace allowlists, and protocol."""

import subprocess
from pathlib import Path
from unittest.mock import MagicMock

import pytest

from windows_bridge.config import BridgeSettings
from windows_bridge.executors.antigravity import (
    execute_antigravity_task,
    validate_workspace_path,
)
from windows_bridge.executors.apps import launch_windows_app, resolve_app_executable
from windows_bridge.executors.powershell import execute_powershell
from windows_bridge.protocol import BridgeCommand, BridgeResult


def test_protocol_models_strict() -> None:
    cmd = BridgeCommand(
        command_id="cmd_1",
        command_type="open_app",
        target="notepad",
        arguments={"args": []},
    )
    assert cmd.type == "bridge_command"
    res = BridgeResult(command_id="cmd_1", status="success", output={"pid": 123})
    assert res.type == "bridge_result"


def test_app_resolution_and_injection_guard(monkeypatch: pytest.MonkeyPatch) -> None:
    assert resolve_app_executable("notepad; calc.exe") is None
    assert resolve_app_executable("chrome & del *") is None

    fake_proc = MagicMock(pid=9999)
    captured_cmds: list[list[str]] = []

    def fake_popen(cmd: list[str], **kwargs: object) -> MagicMock:
        assert kwargs.get("shell") is False
        captured_cmds.append(cmd)
        return fake_proc

    monkeypatch.setattr(subprocess, "Popen", fake_popen)
    out = launch_windows_app("notepad", ["C:\\notes.txt"])
    assert out["launched"] is True
    assert out["pid"] == 9999
    assert "notepad" in captured_cmds[0][0].lower()


@pytest.mark.asyncio
async def test_powershell_executor_runs_and_enforces_timeout() -> None:
    res = await execute_powershell("Write-Output 'BRIDGE_PS_OK'", timeout_seconds=10.0)
    assert res["exit_code"] == 0
    assert res["stdout"] == "BRIDGE_PS_OK"

    with pytest.raises(TimeoutError):
        await execute_powershell("Start-Sleep -Seconds 3", timeout_seconds=0.4)


@pytest.mark.asyncio
async def test_antigravity_workspace_allowlist_and_agy_cli_mock(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    allowed_root = tmp_path / "projects"
    allowed_root.mkdir()
    outside = tmp_path / "forbidden"
    outside.mkdir()

    with pytest.raises(PermissionError):
        validate_workspace_path(str(outside), [allowed_root])

    target_ws = allowed_root / "demo_site"
    settings = BridgeSettings(
        allowed_workspaces=str(allowed_root),
        antigravity_timeout_seconds=30.0,
    )

    # Create a fake agy.cmd script inside tmp_path to exercise real subprocess execution
    fake_agy = tmp_path / "agy.cmd"
    fake_agy.write_text(
        '@echo off\necho {"summary": "Created index.html cleanly"}\n',
        encoding="utf-8",
    )
    settings = settings.model_copy(update={"agy_cli_path": str(fake_agy)})

    out = await execute_antigravity_task(
        task="Create index.html",
        workspace_path=str(target_ws),
        round_num=1,
        settings=settings,
    )
    assert out["executor"] == "agy_cli"
    assert out["exit_code"] == 0
    assert "Created index.html cleanly" in out["summary"]
    assert target_ws.is_dir()
