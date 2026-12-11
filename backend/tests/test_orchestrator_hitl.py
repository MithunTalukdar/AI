"""Tests for Gemini 4 Hydrogen tool loop, thought_signature retention, and HITL approvals."""

import pytest
from httpx import AsyncClient

from tests.conftest import FakeGeminiService


@pytest.mark.asyncio
async def test_safe_tool_execution_and_short_term_history(
    client: AsyncClient,
    auth_headers: dict[str, str],
    fake_gemini: FakeGeminiService,
) -> None:
    # Turn 1: Model calls save_memory (safe), then answers
    fake_gemini.queue_function_call_response(
        [("save_memory", {"fact": "Owner works out at 6 AM.", "category": "health"})],
        thought_signature=b"sig_safe_tool_turn",
    )
    fake_gemini.queue_text_response("Got it! I have saved your 6 AM workout routine.")

    resp = await client.post(
        "/api/v1/chat/message",
        headers=auth_headers,
        json={"message": "Remember that I work out at 6 AM."},
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["status"] == "completed"
    assert data["pending_approvals"] == []
    assert "6 AM" in data["assistant_message"]["content"]

    session_id = data["session_id"]

    # Verify thought_signature was preserved in the second Gemini call's history
    second_call_contents = fake_gemini.recorded_contents[1]
    model_turn = second_call_contents[-2]
    assert model_turn.role == "model"
    assert model_turn.parts[0].thought_signature == b"sig_safe_tool_turn"
    assert second_call_contents[-1].role == "tool"

    # Verify short-term messages persisted in chronological order
    msgs_resp = await client.get(
        f"/api/v1/chat/sessions/{session_id}/messages",
        headers=auth_headers,
    )
    assert msgs_resp.status_code == 200
    messages = msgs_resp.json()
    assert [m["role"] for m in messages] == ["user", "assistant"]


@pytest.mark.asyncio
async def test_hitl_approval_pause_approve_and_reject_flow(
    client: AsyncClient,
    auth_headers: dict[str, str],
    fake_gemini: FakeGeminiService,
) -> None:
    # Seed a memory first so delete_memory has a real target
    mem_resp = await client.post(
        "/api/v1/memories",
        headers=auth_headers,
        json={"fact": "Temporary reminder to test deletion.", "category": "general"},
    )
    assert mem_resp.status_code == 201
    memory_id = mem_resp.json()["memory_id"]

    # Scenario A: Model invokes approval-gated delete_memory -> pauses -> user APPROVES
    fake_gemini.queue_function_call_response(
        [("delete_memory", {"memory_id": memory_id, "reason": "No longer needed"})],
        thought_signature=b"sig_hitl_approve_123",
    )
    fake_gemini.queue_text_response("Memory permanently deleted as approved.")

    turn_resp = await client.post(
        "/api/v1/chat/message",
        headers=auth_headers,
        json={"message": f"Delete memory {memory_id}."},
    )
    assert turn_resp.status_code == 200
    turn_data = turn_resp.json()
    assert turn_data["status"] == "awaiting_approval"
    assert turn_data["assistant_message"] is None
    assert len(turn_data["pending_approvals"]) == 1

    approval_id = turn_data["pending_approvals"][0]["approval_id"]
    assert turn_data["pending_approvals"][0]["tool_name"] == "delete_memory"

    # Verify memory is NOT deleted yet before approval
    memories_before = (await client.get("/api/v1/memories", headers=auth_headers)).json()
    assert any(m["memory_id"] == memory_id for m in memories_before)

    # Approve via endpoint
    approve_resp = await client.post(
        f"/api/v1/approvals/{approval_id}/decision",
        headers=auth_headers,
        json={"decision": "approve"},
    )
    assert approve_resp.status_code == 200
    approved_payload = approve_resp.json()
    assert approved_payload["approval"]["status"] == "approved"
    assert approved_payload["turn_result"]["status"] == "completed"
    assert "deleted" in approved_payload["turn_result"]["assistant_message"]["content"].lower()

    # Verify thought_signature remained intact across MongoDB persistence!
    resumed_contents = fake_gemini.recorded_contents[-1]
    assert resumed_contents[-2].parts[0].thought_signature == b"sig_hitl_approve_123"

    # Duplicate decision must fail with 409 Conflict
    dup_resp = await client.post(
        f"/api/v1/approvals/{approval_id}/decision",
        headers=auth_headers,
        json={"decision": "approve"},
    )
    assert dup_resp.status_code == 409

    # Verify memory actually got deleted
    memories_after = (await client.get("/api/v1/memories", headers=auth_headers)).json()
    assert not any(m["memory_id"] == memory_id for m in memories_after)

    # Scenario B: Model requests Windows Bridge command -> user REJECTS
    fake_gemini.queue_function_call_response(
        [
            (
                "queue_windows_bridge_command",
                {"command_type": "open_app", "target": "notepad.exe", "arguments": {}},
            )
        ],
        thought_signature=b"sig_hitl_reject_456",
    )
    fake_gemini.queue_text_response("Understood, I cancelled opening Notepad.")

    pause_resp = await client.post(
        "/api/v1/chat/message",
        headers=auth_headers,
        json={"message": "Open Notepad on my Windows laptop."},
    )
    assert pause_resp.status_code == 200
    reject_approval_id = pause_resp.json()["pending_approvals"][0]["approval_id"]

    reject_resp = await client.post(
        f"/api/v1/approvals/{reject_approval_id}/decision",
        headers=auth_headers,
        json={"decision": "reject", "reason": "Not right now"},
    )
    assert reject_resp.status_code == 200
    rej_data = reject_resp.json()
    assert rej_data["approval"]["status"] == "rejected"
    assert rej_data["turn_result"]["status"] == "completed"
    assert "cancelled" in rej_data["turn_result"]["assistant_message"]["content"].lower()


@pytest.mark.asyncio
async def test_parallel_safe_and_gated_batch_plus_live_ws_events(
    test_app: object,
    fake_gemini: FakeGeminiService,
) -> None:
    """Verify safe+gated parallel tool calls in one batch & real-time WS activity events."""
    from fastapi import FastAPI
    from fastapi.testclient import TestClient

    assert isinstance(test_app, FastAPI)
    with TestClient(test_app) as sync_client:
        setup = sync_client.post(
            "/api/v1/auth/setup",
            json={"username": "ws_owner", "password": "StrongPassword123!"},
        )
        token = setup.json()["access_token"]
        headers = {"Authorization": f"Bearer {token}"}

        with sync_client.websocket_connect(f"/api/v1/ws?token={token}") as ws:
            connected = ws.receive_json()
            assert connected["type"] == "connected"

            # Model emits 2 calls in one batch: safe get_current_datetime + gated Windows Bridge
            fake_gemini.queue_function_call_response(
                [
                    ("get_current_datetime", {"tz_name": "Asia/Kolkata"}),
                    (
                        "queue_windows_bridge_command",
                        {
                            "command_type": "system_info",
                            "target": "battery",
                            "arguments": {},
                        },
                    ),
                ],
                thought_signature=b"sig_parallel_batch",
            )
            fake_gemini.queue_text_response("Checked time and queued Windows battery check.")

            resp = sync_client.post(
                "/api/v1/chat/message",
                headers=headers,
                json={"message": "Check time and my laptop battery."},
            )
            assert resp.status_code == 200
            assert resp.json()["status"] == "awaiting_approval"
            approval_id = resp.json()["pending_approvals"][0]["approval_id"]

            # Drain WS events emitted so far and verify approval_required arrived live
            events = [ws.receive_json() for _ in range(4)]
            event_types = [e["data"]["event_type"] for e in events]
            assert event_types == [
                "thinking",
                "tool_started",
                "tool_completed",
                "approval_required",
            ]

            approve_res = sync_client.post(
                f"/api/v1/approvals/{approval_id}/decision",
                headers=headers,
                json={"decision": "approve"},
            )
            assert approve_res.status_code == 200
            assert approve_res.json()["turn_result"]["status"] == "completed"

            # Resume batch must contain BOTH FunctionResponses (get_current_datetime + windows stub)
            resumed_tool_turn = fake_gemini.recorded_contents[-1][-1]
            assert resumed_tool_turn.role == "tool"
            assert len(resumed_tool_turn.parts) == 2

