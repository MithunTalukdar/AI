"""Tests for GeminiService fast fallback on transient 503/429 overload."""

from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest
from google.genai import errors as genai_errors
from google.genai import types

from app.core.config import Settings
from app.services.gemini_client import GeminiService


@pytest.mark.asyncio
async def test_gemini_falls_back_quickly_on_503(monkeypatch: pytest.MonkeyPatch) -> None:
    settings = Settings(
        app_env="test",
        jwt_secret="test-only-ephemeral-secret-key-at-least-32-bytes-long",
        gemini_api_key="test-only-dummy-key",
        gemini_model="gemini-4-hydrogen",
        gemini_fallback_models="gemini-3.6-flash,gemini-3.5-flash",
    )
    service = GeminiService(settings)
    called_models: list[str] = []

    async def fake_generate_content(
        *,
        model: str,
        contents: list[types.Content],
        config: types.GenerateContentConfig,
    ) -> types.GenerateContentResponse:
        called_models.append(model)
        if model == "gemini-4-hydrogen":
            raise genai_errors.ServerError(
                503,
                {"error": {"code": 503, "message": "Overloaded"}},
                MagicMock(),
            )
        return types.GenerateContentResponse(
            candidates=[
                types.Candidate(
                    content=types.Content(
                        role="model",
                        parts=[types.Part.from_text(text="Fallback reply OK")],
                    )
                )
            ]
        )

    fake_client = SimpleNamespace(
        aio=SimpleNamespace(
            models=SimpleNamespace(generate_content=fake_generate_content)
        )
    )
    monkeypatch.setattr(service, "_get_client", lambda: fake_client)

    resp = await service.generate_with_tools(
        contents=[types.Content(role="user", parts=[types.Part.from_text(text="Hi")])],
        tools=[],
        system_instruction="Be helpful.",
    )
    assert resp.text == "Fallback reply OK"
    assert called_models == ["gemini-4-hydrogen", "gemini-3.6-flash"]
    assert service.last_model_used == "gemini-3.6-flash"


@pytest.mark.asyncio
async def test_gemini_skips_cooled_down_model_on_next_call(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    settings = Settings(
        app_env="test",
        jwt_secret="test-only-ephemeral-secret-key-at-least-32-bytes-long",
        gemini_api_key="test-only-dummy-key",
        gemini_model="gemini-4-hydrogen",
        gemini_fallback_models="gemini-3.5-flash-lite",
    )
    service = GeminiService(settings)
    called_models: list[str] = []

    async def fake_generate_content(
        *,
        model: str,
        contents: list[types.Content],
        config: types.GenerateContentConfig,
    ) -> types.GenerateContentResponse:
        called_models.append(model)
        if model == "gemini-4-hydrogen":
            raise genai_errors.ClientError(
                429,
                {"error": {"code": 429, "message": "Quota exceeded"}},
                MagicMock(),
            )
        return types.GenerateContentResponse(
            candidates=[
                types.Candidate(
                    content=types.Content(
                        role="model",
                        parts=[types.Part.from_text(text="Fast reply")],
                    )
                )
            ]
        )

    fake_client = SimpleNamespace(
        aio=SimpleNamespace(
            models=SimpleNamespace(generate_content=fake_generate_content)
        )
    )
    monkeypatch.setattr(service, "_get_client", lambda: fake_client)

    msg = [types.Content(role="user", parts=[types.Part.from_text(text="Hi")])]
    await service.generate_with_tools(contents=msg, tools=[], system_instruction="Be brief.")
    await service.generate_with_tools(contents=msg, tools=[], system_instruction="Be brief.")

    # Call 1 hits 429 then falls back; Call 2 skips cooled-down model immediately
    assert called_models == ["gemini-4-hydrogen", "gemini-3.5-flash-lite", "gemini-3.5-flash-lite"]
