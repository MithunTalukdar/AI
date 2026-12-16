"""Automated tests for Full Windows 11 control executors and agent dispatching."""

import sys
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

from windows_bridge.agent import WindowsBridgeAgent
from windows_bridge.config import BridgeSettings
from windows_bridge.executors import app_control, browser_control, file_control, system_control
from windows_bridge.executors.coding_agent import execute_antigravity_task
from windows_bridge.protocol import BridgeCommand


def test_app_registry_resolution_and_window_control(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    fake_exe = tmp_path / "CustomTool.exe"
    fake_exe.write_text("bin", encoding="utf-8")

    monkeypatch.setattr(
        app_control, "_lookup_registry_app_path", lambda names: str(fake_exe)
    )
    resolved = app_control.resolve_app_executable("CustomTool")
    assert resolved == str(fake_exe)

    # Injection guard still blocks shell metacharacters
    assert app_control.resolve_app_executable("spotify & del *") is None

    mock_win = MagicMock()
    mock_win.title = "Spotify Premium"
    mock_win.isMinimized = True
    mock_win._hWnd = None

    monkeypatch.setitem(
        sys.modules,
        "pygetwindow",
        SimpleNamespace(getAllWindows=lambda: [mock_win]),
    )
    listed = app_control.manage_window("list")
    assert listed["windows"] == ["Spotify Premium"]

    focused = app_control.manage_window("focus", "spotify")
    assert focused["window_title"] == "Spotify Premium"
    mock_win.activate.assert_called_once()

    app_control.manage_window("minimize", "spotify")
    mock_win.minimize.assert_called_once()

    app_control.manage_window("close", "spotify")
    mock_win.close.assert_called_once()


@pytest.mark.asyncio
async def test_browser_control_tabs_search_and_cyan_highlight(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls: list[tuple[str, object]] = []

    class FakePage:
        def __init__(self, url: str, title: str) -> None:
            self.url = url
            self._title = title
            self.closed = False

        async def title(self) -> str:
            return self._title

        async def goto(self, url: str, **kwargs: object) -> None:
            calls.append(("goto", url))
            self.url = url
            self._title = f"Search: {url}"

        async def bring_to_front(self) -> None:
            calls.append(("front", self.url))

        async def evaluate(self, script: str, arg: object = None) -> dict[str, object]:
            calls.append(("evaluate", arg))
            return {"matched": 1, "previews": ["Target Pricing Plan"]}

        async def close(self) -> None:
            self.closed = True
            calls.append(("close", self.url))

    existing_page = FakePage("https://example.com", "Example Docs")
    created_pages: list[FakePage] = []

    class FakeContext:
        @property
        def pages(self) -> list[FakePage]:
            return [existing_page, *created_pages]

        async def new_page(self) -> FakePage:
            p = FakePage("about:blank", "New Tab")
            created_pages.append(p)
            return p

    fake_ctx = FakeContext()

    class FakeBrowser:
        contexts = [fake_ctx]

        async def close(self) -> None:
            calls.append(("browser_disconnect", True))

    class FakePWCM:
        async def __aenter__(self) -> object:
            return SimpleNamespace(
                chromium=SimpleNamespace(connect_over_cdp=lambda url: _async_ret(FakeBrowser()))
            )

        async def __aexit__(self, *args: object) -> None:
            return None

    async def _async_ret(val: object) -> object:
        return val

    monkeypatch.setattr(
        browser_control, "require_active_chrome_cdp", lambda s: _async_ret(9222)
    )
    monkeypatch.setattr(browser_control, "_focus_chrome_window", lambda: None)
    monkeypatch.setitem(
        sys.modules,
        "playwright.async_api",
        SimpleNamespace(async_playwright=lambda: FakePWCM()),
    )

    # Path A: Fast OS-native Chrome tab opens without touching Playwright/CDP
    launched_cmds: list[list[str]] = []

    def fake_popen(cmd: list[str], **kwargs: object) -> SimpleNamespace:
        assert kwargs.get("shell") is False
        launched_cmds.append(cmd)
        return SimpleNamespace(pid=4242)

    monkeypatch.setattr(
        browser_control, "resolve_app_executable", lambda name: r"C:\Chrome\chrome.exe"
    )
    monkeypatch.setattr(browser_control.subprocess, "Popen", fake_popen)

    gmail_tab = browser_control.open_browser_tab(url="gmail")
    assert gmail_tab["opened"] is True
    assert gmail_tab["url"] == "https://mail.google.com"
    assert gmail_tab["launcher"] == "chrome_native"
    assert launched_cmds[-1][1] == "https://mail.google.com"

    yt_fast = browser_control.open_browser_tab(search_query="lofi coding beats", engine="youtube")
    assert "youtube.com/results?search_query=lofi+coding+beats" in yt_fast["url"]

    assert browser_control._resolve_chrome_profile(BridgeSettings()).name == "JarvisChromeProfile"

    # Path B: CDP 9222 list_tabs, highlight, and inactive guard
    tabs = await browser_control.execute_browser_action(action="list_tabs")
    assert tabs["count"] == 1
    assert tabs["tabs"][0]["title"] == "Example Docs"

    yt = await browser_control.execute_browser_action(
        action="search_youtube", query="lofi coding beats"
    )
    assert "youtube.com/results?search_query=lofi+coding+beats" in yt["url"]

    hl = await browser_control.execute_browser_action(
        action="highlight", selector_or_text="Pricing", tab_query="Example"
    )
    assert hl["result"]["matched"] == 1
    assert ("evaluate", ["Pricing", True]) in calls

    # When port 9222 is closed, CDP require raises actionable guidance without blank Chrome
    monkeypatch.undo()
    monkeypatch.setattr(browser_control, "_cdp_ready", lambda port: _async_ret(False))
    with pytest.raises(RuntimeError, match="launch_jarvis_chrome.bat"):
        await browser_control.execute_browser_action(action="list_tabs")


def test_file_search_and_safety_boundaries(tmp_path: Path) -> None:
    projects = tmp_path / "projects"
    projects.mkdir()
    doc = projects / "jarvis_notes.md"
    doc.write_text("initial", encoding="utf-8")

    ignored_dir = projects / "node_modules"
    ignored_dir.mkdir()
    (ignored_dir / "jarvis_ignored.md").write_text("skip", encoding="utf-8")

    settings = BridgeSettings(allowed_workspaces=str(projects))
    found = file_control.search_files("jarvis", folder=str(projects), settings=settings)
    assert found["count"] == 1
    assert found["items"][0]["name"] == "jarvis_notes.md"

    # Creating over existing file must raise without overwrite action
    with pytest.raises(FileExistsError):
        file_control.create_or_organize_file("create", path=str(doc), content="new")

    # Protected system directory blocked
    with pytest.raises(PermissionError):
        file_control.create_or_organize_file(
            "delete", path=r"C:\Windows\System32\notepad.exe"
        )

    # Rename & delete on test path succeeds cleanly
    renamed_res = file_control.create_or_organize_file(
        "rename", path=str(doc), destination="jarvis_renamed.md"
    )
    renamed_path = Path(renamed_res["destination"])
    assert renamed_path.exists()

    deleted = file_control.create_or_organize_file("delete", path=str(renamed_path))
    assert deleted["deleted"] is True
    assert not renamed_path.exists()


@pytest.mark.asyncio
async def test_system_controls_and_agent_dispatch(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    class FakeEndpoint:
        def __init__(self) -> None:
            self.scalar = 0.5
            self.muted = 0

        def GetMasterVolumeLevelScalar(self) -> float:
            return self.scalar

        def SetMasterVolumeLevelScalar(self, val: float, ctx: object) -> None:
            self.scalar = val

        def SetMute(self, val: int, ctx: object) -> None:
            self.muted = val

        def GetMute(self) -> int:
            return self.muted

    fake_ep = FakeEndpoint()
    monkeypatch.setitem(
        sys.modules,
        "comtypes",
        SimpleNamespace(CoInitialize=lambda: None, CoUninitialize=lambda: None, CLSCTX_ALL=1),
    )
    monkeypatch.setitem(
        sys.modules,
        "pycaw.pycaw",
        SimpleNamespace(
            AudioUtilities=SimpleNamespace(
                GetSpeakers=lambda: SimpleNamespace(EndpointVolume=fake_ep)
            ),
            IAudioEndpointVolume=object,
        ),
    )
    vol = system_control.set_volume(level=72, action="set")
    assert vol["volume_percent"] == 72

    brightness_state = {"val": 50}
    monkeypatch.setitem(
        sys.modules,
        "screen_brightness_control",
        SimpleNamespace(
            set_brightness=lambda v: brightness_state.update({"val": v}),
            get_brightness=lambda: [brightness_state["val"]],
        ),
    )
    br = system_control.set_brightness(level=85)
    assert br["brightness_percent"] == 85

    status = system_control.get_system_status()
    assert "cpu_percent" in status
    assert "ram_percent" in status
    assert "battery" in status

    agent = WindowsBridgeAgent(BridgeSettings(bridge_secret="dev-secret-12345"))
    res = await agent.handle_command(
        BridgeCommand(command_id="c1", command_type="system_status", target="all")
    )
    assert res.status == "success"
    assert "cpu_percent" in res.output

    # Coding agent creates workspace, skips external Chrome/VS Code gracefully, detects index.html
    ws_root = tmp_path / "proj"
    ws_root.mkdir()
    fake_agy = tmp_path / "agy.cmd"
    fake_agy.write_text('@echo off\necho {"summary": "Built app on http://localhost:5173"}\n')
    opened_urls: list[str] = []

    async def fake_browser(**kwargs: object) -> dict[str, object]:
        opened_urls.append(str(kwargs.get("url")))
        return {"action": "open_url", "url": kwargs.get("url")}

    monkeypatch.setattr(
        "windows_bridge.executors.coding_agent.execute_browser_action", fake_browser
    )
    monkeypatch.setattr(
        "windows_bridge.executors.coding_agent._launch_ide", lambda w, b: True
    )
    monkeypatch.setattr(
        "windows_bridge.executors.coding_agent.resolve_app_executable",
        lambda name: r"C:\VSCode\Code.exe",
    )

    code_out = await execute_antigravity_task(
        task="Build landing page",
        project_name="landing-demo",
        open_in_vscode=True,
        settings=BridgeSettings(
            allowed_workspaces=str(ws_root),
            agy_cli_path=str(fake_agy),
        ),
    )
    assert code_out["opened_vscode"] is True
    assert code_out["preview_url"] == "http://localhost:5173"
    assert code_out["opened_preview"] is True
    assert opened_urls == ["http://localhost:5173"]
