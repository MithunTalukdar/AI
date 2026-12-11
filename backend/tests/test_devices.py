"""Tests for Phase 4 Mobile Companion Device API (register, action, WebSocket)."""

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from httpx import AsyncClient


@pytest.mark.asyncio
async def test_device_register_list_and_stub_action(
    client: AsyncClient,
    auth_headers: dict[str, str],
) -> None:
    reg_resp = await client.post(
        "/api/v1/devices/register",
        headers=auth_headers,
        json={
            "name": "Pixel 9 Pro",
            "platform": "android",
            "capabilities": ["notification", "macrodroid_webhook"],
        },
    )
    assert reg_resp.status_code == 201
    reg_data = reg_resp.json()
    device_id = reg_data["device"]["device_id"]
    assert reg_data["device_token"].startswith("jrv_dev_")
    assert reg_data["websocket_path"] == f"/api/v1/devices/{device_id}/ws"

    list_resp = await client.get("/api/v1/devices", headers=auth_headers)
    assert list_resp.status_code == 200
    assert len(list_resp.json()) == 1
    assert list_resp.json()[0]["name"] == "Pixel 9 Pro"

    action_resp = await client.post(
        f"/api/v1/devices/{device_id}/action",
        headers=auth_headers,
        json={
            "action": "send_notification",
            "payload": {"title": "Jarvis", "body": "Meeting in 10 mins"},
            "requires_ack": True,
        },
    )
    assert action_resp.status_code == 200
    action_data = action_resp.json()
    assert action_data["device_id"] == device_id
    assert action_data["delivery_status"] == "queued_stub"


def test_device_websocket_auth_and_heartbeat(test_app: FastAPI) -> None:
    with TestClient(test_app) as sync_client:
        setup = sync_client.post(
            "/api/v1/auth/setup",
            json={"username": "owner", "password": "StrongPassword123!"},
        )
        jwt_token = setup.json()["access_token"]
        headers = {"Authorization": f"Bearer {jwt_token}"}

        reg = sync_client.post(
            "/api/v1/devices/register",
            headers=headers,
            json={"name": "Galaxy S25", "platform": "android", "capabilities": ["tts"]},
        ).json()
        device_id = reg["device"]["device_id"]
        device_token = reg["device_token"]

        with sync_client.websocket_connect(
            f"/api/v1/devices/{device_id}/ws?token={device_token}"
        ) as ws:
            ws.send_json({"type": "heartbeat"})
            ack = ws.receive_json()
            assert ack == {"type": "heartbeat_ack"}

            # While device WS is connected, action dispatches via WebSocket!
            action_resp = sync_client.post(
                f"/api/v1/devices/{device_id}/action",
                headers=headers,
                json={"action": "vibrate", "payload": {"ms": 200}},
            )
            assert action_resp.status_code == 200
            assert action_resp.json()["delivery_status"] == "dispatched_ws"

            pushed = ws.receive_json()
            assert pushed["type"] == "device_action"
            assert pushed["action"] == "vibrate"
