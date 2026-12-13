"""Tests for Google OAuth 2.0 credential loading, token refresh, endpoints, and tools."""

import json
from datetime import UTC, datetime, timedelta
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import httpx
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient

from app.core.config import Settings
from app.main import create_app
from app.services.device_service import DeviceService
from app.services.google_service import GOOGLE_PROVIDER, GoogleWorkspaceService
from app.services.memory_service import MemoryService
from app.tools.factory import build_default_tool_registry
from app.tools.registry import ToolContext
from tests.conftest import FakeGeminiService, InMemoryDatabaseManager


def _make_google_settings(tmp_path: Path) -> Settings:
    secret_file = tmp_path / "client_secret.json"
    secret_file.write_text(
        json.dumps(
            {
                "installed": {
                    "client_id": "test-client-123.apps.googleusercontent.com",
                    "project_id": "test-jarvis-proj",
                    "auth_uri": "https://accounts.google.com/o/oauth2/auth",
                    "token_uri": "https://oauth2.googleapis.com/token",
                    "client_secret": "GOCSPX-test-secret",
                    "redirect_uris": ["http://localhost"],
                }
            }
        ),
        encoding="utf-8",
    )
    return Settings(
        _env_file=None,
        app_env="test",
        jwt_secret="test-only-ephemeral-secret-key-at-least-32-bytes-long",
        gemini_api_key="test-only-dummy-gemini-key",
        mongodb_uri="mongodb://localhost:27017",
        mongodb_db_name="jarvis_test",
        google_oauth_credentials_path=str(secret_file),
        google_oauth_redirect_uri="http://localhost:8000/api/v1/google/auth/callback",
        google_frontend_return_url="http://localhost:3001",
    )


async def test_settings_loads_installed_client_secret_json(tmp_path: Path) -> None:
    settings = _make_google_settings(tmp_path)
    loaded = settings.get_google_oauth_client()
    assert loaded is not None
    assert loaded["client_id"] == "test-client-123.apps.googleusercontent.com"
    assert loaded["client_secret"] == "GOCSPX-test-secret"
    assert loaded["project_id"] == "test-jarvis-proj"
    assert loaded["redirect_uri"] == "http://localhost:8000/api/v1/google/auth/callback"


async def test_google_oauth_flow_callback_refresh_and_tools(
    tmp_path: Path,
    db_manager: InMemoryDatabaseManager,
    fake_gemini: FakeGeminiService,
) -> None:
    settings = _make_google_settings(tmp_path)
    app: FastAPI = create_app(
        settings_override=settings,
        db_manager_override=db_manager,
        gemini_service_override=fake_gemini,
    )

    seen_grants: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        if url.startswith("https://oauth2.googleapis.com/token"):
            body = parse_qs(request.content.decode("utf-8"))
            grant_type = body["grant_type"][0]
            seen_grants.append(grant_type)
            if grant_type == "authorization_code":
                return httpx.Response(
                    200,
                    json={
                        "access_token": "ya29.initial-token",
                        "refresh_token": "1//persist-refresh-token",
                        "expires_in": 3600,
                        "scope": (
                            "openid https://www.googleapis.com/auth/userinfo.email "
                            "https://www.googleapis.com/auth/gmail.readonly "
                            "https://www.googleapis.com/auth/calendar.readonly"
                        ),
                    },
                )
            if grant_type == "refresh_token":
                return httpx.Response(
                    200,
                    json={
                        "access_token": "ya29.refreshed-token",
                        "expires_in": 3600,
                    },
                )
        if url.startswith("https://www.googleapis.com/oauth2/v2/userinfo"):
            return httpx.Response(
                200,
                json={"email": "mithun@example.com", "name": "Mithun Talukdar"},
            )
        if url == "https://gmail.googleapis.com/gmail/v1/users/me/messages?q=is%3Aunread&maxResults=5":
            assert request.headers.get("Authorization") == "Bearer ya29.refreshed-token"
            return httpx.Response(200, json={"messages": [{"id": "msg_1"}]})
        if url.startswith("https://gmail.googleapis.com/gmail/v1/users/me/messages/msg_1"):
            return httpx.Response(
                200,
                json={
                    "id": "msg_1",
                    "snippet": "Your build succeeded.",
                    "payload": {
                        "headers": [
                            {"name": "Subject", "value": "Deploy Ready"},
                            {"name": "From", "value": "ci@example.com"},
                            {"name": "Date", "value": "Sun, 13 Dec 2026 10:00:00 +0000"},
                        ]
                    },
                },
            )
        if url.startswith("https://www.googleapis.com/calendar/v3/calendars/primary/events"):
            return httpx.Response(
                200,
                json={
                    "items": [
                        {
                            "id": "evt_1",
                            "summary": "Jarvis Demo",
                            "start": {"dateTime": "2026-12-14T09:00:00Z"},
                            "end": {"dateTime": "2026-12-14T10:00:00Z"},
                            "location": "Dhaka",
                        }
                    ]
                },
            )
        return httpx.Response(404, json={"error": f"unhandled url: {url}"})

    mock_http = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    google_service: GoogleWorkspaceService = app.state.google_service
    google_service._http_client = mock_http

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://testserver") as client:
        setup_resp = await client.post(
            "/api/v1/auth/setup",
            json={
                "username": "mithun_owner",
                "password": "StrongMasterPassword123!",
                "pin": "1111",
            },
        )
        assert setup_resp.status_code == 201
        token = setup_resp.json()["access_token"]
        user_id = setup_resp.json()["user"]["user_id"]
        headers = {"Authorization": f"Bearer {token}"}

        # 1. Initially configured but disconnected
        status_resp = await client.get("/api/v1/google/status", headers=headers)
        assert status_resp.status_code == 200
        assert status_resp.json()["configured"] is True
        assert status_resp.json()["connected"] is False

        # 2. Auth URL contains offline consent params & signed state
        url_resp = await client.get("/api/v1/google/auth/url", headers=headers)
        assert url_resp.status_code == 200
        auth_url = url_resp.json()["auth_url"]
        params = parse_qs(urlparse(auth_url).query)
        assert params["access_type"] == ["offline"]
        assert params["prompt"] == ["consent"]
        assert params["include_granted_scopes"] == ["true"]
        state = params["state"][0]

        # 3. Cancelled authorization renders helpful HTML without crashing
        cancel_resp = await client.get("/api/v1/google/auth/callback?error=access_denied")
        assert cancel_resp.status_code == 200
        assert "jarvis_google_error" in cancel_resp.text
        assert "Test users" in cancel_resp.text

        # 4. Successful callback exchanges code and stores offline refresh_token
        cb_resp = await client.get(f"/api/v1/google/auth/callback?code=auth-code-1&state={state}")
        assert cb_resp.status_code == 200
        assert "jarvis_google_connected" in cb_resp.text

        after_resp = await client.get("/api/v1/google/status", headers=headers)
        assert after_resp.status_code == 200
        data = after_resp.json()
        assert data["connected"] is True
        assert data["email"] == "mithun@example.com"
        assert data["has_refresh_token"] is True

        # 5. Force near-expiry to verify silent refresh preserves refresh_token
        await db_manager.oauth_tokens.update_one(
            {"user_id": user_id, "provider": GOOGLE_PROVIDER},
            {"$set": {"expires_at": datetime.now(UTC) - timedelta(seconds=10)}},
        )

        registry = build_default_tool_registry(settings)
        ctx = ToolContext(
            user_id=user_id,
            session_id="sess_google",
            memory_service=MemoryService(db_manager, settings, fake_gemini),
            device_service=DeviceService(db_manager),
            google_service=google_service,
        )
        gmail_result = await registry.execute(
            "gmail_list_unread", {"max_results": 5, "query": "is:unread"}, ctx
        )
        assert gmail_result["count"] == 1
        assert gmail_result["emails"][0]["subject"] == "Deploy Ready"

        cal_result = await registry.execute(
            "calendar_upcoming_events", {"max_results": 5}, ctx
        )
        assert cal_result["count"] == 1
        assert cal_result["events"][0]["summary"] == "Jarvis Demo"

        assert seen_grants == ["authorization_code", "refresh_token"]

        stored_doc = await db_manager.oauth_tokens.find_one(
            {"user_id": user_id, "provider": GOOGLE_PROVIDER}
        )
        assert stored_doc is not None
        assert stored_doc["refresh_token"] == "1//persist-refresh-token"
        assert stored_doc["access_token"] == "ya29.refreshed-token"

        # 6. Disconnect cleanly clears tokens
        disc_resp = await client.post("/api/v1/google/disconnect", headers=headers)
        assert disc_resp.status_code == 200
        assert disc_resp.json()["connected"] is False

    await mock_http.aclose()
