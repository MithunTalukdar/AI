"""Tests for Phase 2 Windows 11 Bridge, dynamic PowerShell gating, and 2-round Antigravity loop."""

import base64
import json
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from httpx import AsyncClient
from starlette.websockets import WebSocketDisconnect

from app.services.bridge_service import BridgeService
from app.tools.windows_tools import is_destructive_powershell, is_safe_app_name
from tests.conftest import FakeGeminiService


class _FakeBridgeSocket:
    """In-memory WebSocket stub that intercepts bridge_command frames and replies cleanly."""

    def __init__(self, bridge_service: BridgeService, handler: Any) -> None:
        self._bridge_service = bridge_service
        self._handler = handler
        self.commands_received: list[dict[str, Any]] = []

    async def send_json(self, payload: dict[str, Any]) -> None:
        self.commands_received.append(payload)
        result_payload = self._handler(payload)
        self._bridge_service.resolve_result(result_payload)

    async def close(self, code: int = 1000, reason: str = "") -> None:
        return None


def test_powershell_and_app_safety_classifiers() -> None:
    assert is_safe_app_name("notepad") is True
    assert is_safe_app_name("Antigravity") is True
    assert is_safe_app_name("C:\\Tools\\custom.exe") is False

    assert is_destructive_powershell("Get-Date") is False
    assert is_destructive_powershell("Get-Process") is False
    assert is_destructive_powershell("git status") is False

    assert is_destructive_powershell("Remove-Item C:\\temp\\a.txt") is True
    assert is_destructive_powershell("Get-Process | Stop-Process") is True
    assert is_destructive_powershell("Get-Date; whoami") is True
    assert is_destructive_powershell("powershell -enc aQBlAHgA") is True


@pytest.mark.asyncio
async def test_run_powershell_readonly_auto_and_destructive_hitl(
    client: AsyncClient,
    auth_headers: dict[str, str],
    test_app: FastAPI,
    fake_gemini: FakeGeminiService,
) -> None:
    reg = (
        await client.post(
            "/api/v1/bridge/register",
            headers=auth_headers,
            json={"name": "ThinkPad-Win11", "hostname": "WIN11-HOST"},
        )
    ).json()
    bridge_id = reg["bridge"]["bridge_id"]
    user_id = (await client.get("/api/v1/auth/me", headers=auth_headers)).json()["user_id"]

    bridge_svc: BridgeService = test_app.state.bridge_service

    def responder(cmd: dict[str, Any]) -> dict[str, Any]:
        return {
            "type": "bridge_result",
            "command_id": cmd["command_id"],
            "status": "success",
            "output": {"exit_code": 0, "stdout": f"executed:{cmd['target']}"},
        }

    fake_ws = _FakeBridgeSocket(bridge_svc, responder)
    await bridge_svc.attach_ws(
        bridge_id=bridge_id, user_id=user_id, websocket=fake_ws  # type: ignore[arg-type]
    )

    # 1. Read-only PowerShell runs automatically without approval pause
    fake_gemini.queue_function_call_response(
        [("run_powershell", {"command": "Get-Date"})],
        thought_signature=b"sig_ps_ro",
    )
    fake_gemini.queue_text_response("Current laptop time retrieved.")

    ro_resp = await client.post(
        "/api/v1/chat/message",
        headers=auth_headers,
        json={"message": "Check current date on my laptop."},
    )
    assert ro_resp.status_code == 200
    assert ro_resp.json()["status"] == "completed"
    assert len(fake_ws.commands_received) == 1
    assert fake_ws.commands_received[0]["target"] == "Get-Date"

    # 2. Destructive PowerShell pauses with HITL approval card, then executes on approval
    fake_gemini.queue_function_call_response(
        [("run_powershell", {"command": "Remove-Item D:\\temp\\old.log"})],
        thought_signature=b"sig_ps_destr",
    )
    fake_gemini.queue_text_response("Removed D:\\temp\\old.log after your approval.")

    paused = await client.post(
        "/api/v1/chat/message",
        headers=auth_headers,
        json={"message": "Delete D:\\temp\\old.log."},
    )
    assert paused.status_code == 200
    assert paused.json()["status"] == "awaiting_approval"
    assert len(fake_ws.commands_received) == 1  # Not executed before approval!

    approval_id = paused.json()["pending_approvals"][0]["approval_id"]
    approved = await client.post(
        f"/api/v1/approvals/{approval_id}/decision",
        headers=auth_headers,
        json={"decision": "approve"},
    )
    assert approved.status_code == 200
    assert approved.json()["turn_result"]["status"] == "completed"
    assert len(fake_ws.commands_received) == 2
    assert fake_ws.commands_received[1]["target"] == "Remove-Item D:\\temp\\old.log"


@pytest.mark.asyncio
async def test_delegate_to_antigravity_max_2_round_review_loop(
    client: AsyncClient,
    auth_headers: dict[str, str],
    test_app: FastAPI,
    fake_gemini: FakeGeminiService,
) -> None:
    reg = (
        await client.post(
            "/api/v1/bridge/register",
            headers=auth_headers,
            json={"name": "Dev-Laptop", "hostname": "DEV-WIN11"},
        )
    ).json()
    bridge_id = reg["bridge"]["bridge_id"]
    user_id = (await client.get("/api/v1/auth/me", headers=auth_headers)).json()["user_id"]

    bridge_svc: BridgeService = test_app.state.bridge_service
    observed_rounds: list[int] = []

    def responder(cmd: dict[str, Any]) -> dict[str, Any]:
        round_num = int(cmd["arguments"]["round"])
        observed_rounds.append(round_num)
        return {
            "type": "bridge_result",
            "command_id": cmd["command_id"],
            "status": "success",
            "output": {
                "executor": "agy_cli",
                "round": round_num,
                "summary": f"Round {round_num} edits completed.",
            },
        }

    fake_ws = _FakeBridgeSocket(bridge_svc, responder)
    await bridge_svc.attach_ws(
        bridge_id=bridge_id, user_id=user_id, websocket=fake_ws  # type: ignore[arg-type]
    )

    # 1. Main Gemini requests delegate_to_antigravity -> HITL pause
    fake_gemini.queue_function_call_response(
        [
            (
                "delegate_to_antigravity",
                {"task": "Build landing page", "workspace_path": "d:\\projects\\site"},
            )
        ],
        thought_signature=b"sig_agy_1",
    )
    # 2. Reviewer Round 1 rejects (requests responsive navbar fix)
    fake_gemini.queue_text_response(
        json.dumps(
            {
                "approved": False,
                "feedback": "Add mobile responsive hamburger navbar.",
                "summary": "Round 1 built hero section; missing mobile navbar.",
            }
        )
    )
    # 3. Reviewer Round 2 still complains, yet loop MUST hard-cap at 2 rounds!
    fake_gemini.queue_text_response(
        json.dumps(
            {
                "approved": True,
                "feedback": "Looks clean after Round 2.",
                "summary": "Landing page and responsive navbar completed across 2 rounds.",
            }
        )
    )
    # 4. Main Jarvis final answer
    fake_gemini.queue_text_response("Landing page built and verified in 2 rounds.")

    pause_resp = await client.post(
        "/api/v1/chat/message",
        headers=auth_headers,
        json={"message": "Build a landing page in d:\\projects\\site"},
    )
    assert pause_resp.status_code == 200
    assert pause_resp.json()["status"] == "awaiting_approval"
    approval_id = pause_resp.json()["pending_approvals"][0]["approval_id"]

    res = await client.post(
        f"/api/v1/approvals/{approval_id}/decision",
        headers=auth_headers,
        json={"decision": "approve"},
    )
    assert res.status_code == 200
    assert res.json()["turn_result"]["status"] == "completed"
    assert observed_rounds == [1, 2]
    assert "mobile responsive hamburger navbar" in fake_ws.commands_received[1]["arguments"]["task"]


def test_bridge_websocket_auth_heartbeat_and_voice_command(
    test_app: FastAPI,
    fake_gemini: FakeGeminiService,
) -> None:
    with TestClient(test_app) as sync_client:
        setup = sync_client.post(
            "/api/v1/auth/setup",
            json={"username": "bridge_owner", "password": "StrongPassword123!"},
        )
        headers = {"Authorization": f"Bearer {setup.json()['access_token']}"}

        reg = sync_client.post(
            "/api/v1/bridge/register",
            headers=headers,
            json={"name": "Laptop", "hostname": "MY-LAPTOP"},
        ).json()
        bridge_id = reg["bridge"]["bridge_id"]
        bridge_token = reg["bridge_token"]
        assert bridge_token.startswith("jrv_brg_")

        # Wrong token closes with 4401
        with sync_client.websocket_connect(
            "/api/v1/bridge/ws",
            headers={"X-Bridge-Id": bridge_id, "X-Bridge-Token": "wrong_token"},
        ) as bad_ws:
            with pytest.raises(WebSocketDisconnect):
                bad_ws.receive_json()

        # Valid token connects, sends heartbeat, and processes wake-word voice_command
        fake_gemini.transcribe_result = ("What is the status?", "en", "gemini-4-hydrogen")
        fake_gemini.queue_text_response("All Windows Bridge systems nominal.")

        with sync_client.websocket_connect(
            "/api/v1/bridge/ws",
            headers={"X-Bridge-Id": bridge_id, "X-Bridge-Token": bridge_token},
        ) as ws:
            connected = ws.receive_json()
            assert connected == {"type": "connected", "bridge_id": bridge_id}

            ws.send_json({"type": "heartbeat", "hostname": "MY-LAPTOP"})
            assert ws.receive_json() == {"type": "heartbeat_ack"}

            # Verify bridge shows online
            listed = sync_client.get("/api/v1/bridge", headers=headers).json()
            assert listed[0]["status"] == "online"

            ws.send_json(
                {
                    "type": "voice_command",
                    "request_id": "voc_1",
                    "audio_base64": base64.b64encode(b"FAKE_WAV_HEADER_BYTES").decode("ascii"),
                    "mime_type": "audio/wav",
                }
            )
            reply = ws.receive_json()
            assert reply["type"] == "voice_reply"
            assert reply["request_id"] == "voc_1"
            assert reply["transcript"] == "What is the status?"
            assert "nominal" in reply["reply_text"]


@pytest.mark.asyncio
async def test_bridge_secret_auth_and_destructive_tool_gates(
    test_settings: Any,
    db_manager: Any,
    fake_gemini: FakeGeminiService,
) -> None:
    from app.main import create_app
    from app.tools.factory import build_default_tool_registry
    from app.tools.windows_tools import is_destructive_file_action

    # Verify strict file action classification
    assert is_destructive_file_action("mkdir") is False
    assert is_destructive_file_action("create") is False
    assert is_destructive_file_action("append") is False
    assert is_destructive_file_action("delete") is True
    assert is_destructive_file_action("overwrite") is True
    assert is_destructive_file_action("move") is True
    assert is_destructive_file_action("rename") is True

    registry = build_default_tool_registry(test_settings)

    def needs_approval(tool_name: str, args: dict[str, Any]) -> bool:
        tool = registry.get(tool_name)
        assert tool is not None, f"Missing tool {tool_name}"
        return tool.should_require_approval(args)

    assert needs_approval("open_app", {"app_name": "spotify"}) is False
    assert needs_approval("open_app", {"app_name": "C:\\Tools\\bad.exe"}) is True
    assert needs_approval("open_browser_tab", {"url": "https://mail.google.com"}) is False
    assert needs_approval("read_recent_emails", {"max_results": 5}) is False
    assert needs_approval("manage_window", {"action": "focus", "app_name": "chrome"}) is False
    assert needs_approval("manage_window", {"action": "close", "app_name": "chrome"}) is True
    assert (
        needs_approval(
            "browser_control", {"action": "highlight", "selector_or_text": "Docs"}
        )
        is False
    )
    assert needs_approval("search_files", {"query": "resume"}) is False
    assert needs_approval("set_volume", {"level": 45, "action": "set"}) is False
    assert needs_approval("set_brightness", {"level": 70}) is False
    assert needs_approval("media_control", {"action": "play_pause"}) is False
    assert needs_approval("get_system_status", {}) is False
    assert (
        needs_approval(
            "create_or_organize_file",
            {"action": "delete", "path": "D:\\temp\\a.txt"},
        )
        is True
    )
    assert (
        needs_approval(
            "create_or_organize_file",
            {"action": "overwrite", "path": "D:\\temp\\a.txt", "content": "x"},
        )
        is True
    )
    assert needs_approval("run_powershell", {"command": "Restart-Computer"}) is True

    # Shared BRIDGE_SECRET WebSocket authentication
    secret_settings = test_settings.model_copy(
        update={"bridge_secret": "shared-bridge-secret-xyz"}
    )
    app = create_app(
        settings_override=secret_settings,
        db_manager_override=db_manager,
        gemini_service_override=fake_gemini,
    )
    with TestClient(app) as sync_client:
        setup = sync_client.post(
            "/api/v1/auth/setup",
            json={"username": "secret_owner", "password": "StrongPassword123!"},
        )
        headers = {"Authorization": f"Bearer {setup.json()['access_token']}"}

        with sync_client.websocket_connect(
            "/api/v1/bridge/ws",
            headers={"X-Bridge-Secret": "wrong-secret", "X-Bridge-Id": "win11_pc"},
        ) as bad_ws:
            with pytest.raises(WebSocketDisconnect):
                bad_ws.receive_json()

        with sync_client.websocket_connect(
            "/api/v1/bridge/ws",
            headers={
                "X-Bridge-Secret": "shared-bridge-secret-xyz",
                "X-Bridge-Id": "win11_master_pc",
                "X-Bridge-Hostname": "WIN11-STUDIO",
            },
        ) as ws:
            assert ws.receive_json() == {"type": "connected", "bridge_id": "win11_master_pc"}
            listed = sync_client.get("/api/v1/bridge", headers=headers).json()
            assert listed[0]["bridge_id"] == "win11_master_pc"
            assert listed[0]["status"] == "online"

        # End-to-end HITL pause on destructive delete file tool
        fake_gemini.queue_function_call_response(
            [("create_or_organize_file", {"action": "delete", "path": "D:\\temp\\secret.txt"})],
            thought_signature=b"sig_del_file",
        )
        res = sync_client.post(
            "/api/v1/chat/message",
            headers=headers,
            json={"message": "Delete D:\\temp\\secret.txt"},
        )
        assert res.status_code == 200
        body = res.json()
        assert body["status"] == "awaiting_approval"
        assert body["pending_approvals"][0]["tool_name"] == "create_or_organize_file"
