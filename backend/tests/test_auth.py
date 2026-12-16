"""Tests for personal owner setup, password/PIN login, JWT guards, and preferences."""

import pytest
from httpx import AsyncClient


@pytest.mark.asyncio
async def test_setup_lockout_and_password_pin_login(client: AsyncClient) -> None:
    # 1. Initially uninitialized
    status_resp = await client.get("/api/v1/auth/status")
    assert status_resp.status_code == 200
    assert status_resp.json() == {"initialized": False}

    # 2. Setup personal owner account
    setup_resp = await client.post(
        "/api/v1/auth/setup",
        json={
            "username": "arjun",
            "password": "MasterPassword!99",
            "pin": "1357",
        },
    )
    assert setup_resp.status_code == 201
    data = setup_resp.json()
    assert data["token_type"] == "bearer"
    assert data["user"]["username"] == "arjun"
    assert data["user"]["has_pin"] is True

    # 3. Second setup attempt must be blocked permanently
    locked_resp = await client.post(
        "/api/v1/auth/setup",
        json={"username": "attacker", "password": "OtherPassword123!"},
    )
    assert locked_resp.status_code == 409

    # 4. Status now reflects initialized=True
    assert (await client.get("/api/v1/auth/status")).json() == {"initialized": True}

    # 5. Password login succeeds
    pw_login = await client.post(
        "/api/v1/auth/login",
        json={"username": "arjun", "password": "MasterPassword!99"},
    )
    assert pw_login.status_code == 200
    assert pw_login.json()["user"]["username"] == "arjun"

    # 6. Quick PIN login succeeds
    pin_login = await client.post(
        "/api/v1/auth/login",
        json={"username": "arjun", "pin": "1357"},
    )
    assert pin_login.status_code == 200
    token = pin_login.json()["access_token"]

    # 7. Wrong PIN fails
    bad_pin = await client.post(
        "/api/v1/auth/login",
        json={"username": "arjun", "pin": "9999"},
    )
    assert bad_pin.status_code == 401

    # 8. Preferences update works and persists
    pref_resp = await client.patch(
        "/api/v1/auth/preferences",
        headers={"Authorization": f"Bearer {token}"},
        json={"tts_provider": "edge_tts", "language": "bn", "auto_speak": False},
    )
    assert pref_resp.status_code == 200
    prefs = pref_resp.json()["preferences"]
    assert prefs == {
        "tts_provider": "edge_tts",
        "language": "bn",
        "auto_speak": False,
        "voice_input_mode": "gemini_direct",
    }

    pref_mode = await client.patch(
        "/api/v1/auth/preferences",
        headers={"Authorization": f"Bearer {token}"},
        json={"voice_input_mode": "web_speech"},
    )
    assert pref_mode.status_code == 200
    assert pref_mode.json()["preferences"]["voice_input_mode"] == "web_speech"


@pytest.mark.asyncio
async def test_protected_routes_reject_missing_or_bad_jwt(client: AsyncClient) -> None:
    no_auth = await client.get("/api/v1/auth/me")
    assert no_auth.status_code == 401

    bad_auth = await client.get(
        "/api/v1/auth/me",
        headers={"Authorization": "Bearer invalid.jwt.token"},
    )
    assert bad_auth.status_code == 401
