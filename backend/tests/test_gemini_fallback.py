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


@pytest.mark.asyncio
async def test_gemini_clamps_minimal_thinking_for_hydrogen_and_keeps_for_flash(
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
    seen: list[tuple[str, str]] = []

    async def fake_generate_content(
        *,
        model: str,
        contents: list[types.Content],
        config: types.GenerateContentConfig,
    ) -> types.GenerateContentResponse:
        tc = config.thinking_config
        level = tc.thinking_level.value if tc and tc.thinking_level else ""
        seen.append((model, str(level)))
        if model == "gemini-4-hydrogen":
            raise genai_errors.ClientError(
                429,
                {"error": {"code": 429, "message": "Overloaded"}},
                MagicMock(),
            )
        json_reply = '{"text": "hi", "detected_language": "en"}'
        return types.GenerateContentResponse(
            candidates=[
                types.Candidate(
                    content=types.Content(
                        role="model",
                        parts=[types.Part.from_text(text=json_reply)],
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

    text, lang, used = await service.transcribe_audio(b"RIFF_DATA", "audio/wav")
    assert (text, lang, used) == ("hi", "en", "gemini-3.5-flash-lite")
    assert seen == [("gemini-4-hydrogen", "LOW"), ("gemini-3.5-flash-lite", "MINIMAL")]


@pytest.mark.asyncio
async def test_groq_chat_tool_loop_and_stt_silence_filter(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import httpx

    from app.tools.factory import build_default_tool_registry

    settings = Settings(
        app_env="test",
        jwt_secret="test-only-ephemeral-secret-key-at-least-32-bytes-long",
        gemini_api_key="test-only-dummy-key",
        groq_api_key="gsk_test_dummy",
        groq_models="qwen/qwen3.8-27b,openai/gpt-oss-120b",
        groq_stt_model="whisper-large-v3-turbo",
    )
    service = GeminiService(settings)
    posted: list[tuple[str, dict[str, object]]] = []

    class FakeHttp:
        is_closed = False

        async def post(self, url: str, **kwargs: object) -> httpx.Response:
            req = httpx.Request("POST", url)
            if url.endswith("/audio/transcriptions"):
                return httpx.Response(
                    200,
                    json={
                        "text": "Thank you.",
                        "language": "English",
                        "segments": [{"no_speech_prob": 0.92}],
                    },
                    request=req,
                )
            body = dict(kwargs.get("json") or {})
            posted.append((str(body.get("model")), body))
            msgs = list(body.get("messages") or [])
            if any(isinstance(m, dict) and m.get("role") == "tool" for m in msgs):
                return httpx.Response(
                    200,
                    json={
                        "choices": [
                            {
                                "message": {
                                    "role": "assistant",
                                    "content": "<think>internal</think>It is 9:45 PM.",
                                }
                            }
                        ]
                    },
                    request=req,
                )
            return httpx.Response(
                200,
                json={
                    "choices": [
                        {
                            "message": {
                                "role": "assistant",
                                "tool_calls": [
                                    {
                                        "id": "tc_1",
                                        "type": "function",
                                        "function": {
                                            "name": "get_current_datetime",
                                            "arguments": '{"tz_name": null}',
                                        },
                                    }
                                ],
                            }
                        }
                    ]
                },
                request=req,
            )

    monkeypatch.setattr(service, "_get_groq_http", lambda: FakeHttp())

    # Silent Whisper clip should resolve to empty text cleanly
    text, _, stt_model = await service.transcribe_audio(b"RIFF_SILENCE", "audio/wav")
    assert text == ""
    assert stt_model == "whisper-large-v3-turbo"

    # Tool-call + tool-result round trip strips null args and <think> tags
    reg = build_default_tool_registry()
    contents = [types.Content(role="user", parts=[types.Part.from_text(text="Time?")])]
    r1 = await service.generate_with_tools(
        contents=contents,
        tools=reg.gemini_tools(),
        system_instruction="Be concise.",
        thinking_level="low",
    )
    assert r1.function_calls and r1.function_calls[0].name == "get_current_datetime"
    assert r1.function_calls[0].args == {}

    contents.append(r1.candidates[0].content)
    contents.append(
        types.Content(
            role="tool",
            parts=[
                types.Part.from_function_response(
                    name="get_current_datetime",
                    id="tc_1",
                    response={"time": "21:45"},
                )
            ],
        )
    )
    r2 = await service.generate_with_tools(
        contents=contents,
        tools=reg.gemini_tools(),
        system_instruction="Be concise.",
        thinking_level="high",
    )
    assert r2.text == "It is 9:45 PM."
    assert posted[0][0] == "qwen/qwen3.8-27b"
    assert posted[1][0] == "openai/gpt-oss-120b"

    # Multimodal audio inline_data bypasses Groq chat and calls Gemini directly
    calls_before = len(posted)
    gemini_audio_called: list[str] = []

    async def fake_generate_content(**kwargs: object) -> types.GenerateContentResponse:
        gemini_audio_called.append(str(kwargs.get("model")))
        return types.GenerateContentResponse(
            candidates=[
                types.Candidate(
                    content=types.Content(
                        role="model",
                        parts=[types.Part.from_text(text="Direct audio handled.")],
                    )
                )
            ]
        )

    monkeypatch.setattr(
        service,
        "_get_client",
        lambda: SimpleNamespace(
            aio=SimpleNamespace(
                models=SimpleNamespace(generate_content=fake_generate_content)
            )
        ),
    )
    audio_contents = [
        types.Content(
            role="user",
            parts=[
                types.Part.from_bytes(data=b"WEBM_OPUS", mime_type="audio/webm"),
                types.Part.from_text(text="Listen and act."),
            ],
        )
    ]
    direct_res = await service.generate_with_tools(
        contents=audio_contents,
        tools=reg.gemini_tools(),
        system_instruction="Be concise.",
        thinking_level="low",
    )
    assert direct_res.text == "Direct audio handled."
    assert len(posted) == calls_before
    assert gemini_audio_called == ["gemini-4-hydrogen"]

    # Verify Groq message serializer converts role="user" function_response parts cleanly
    serialized = service._to_openai_messages(
        [
            types.Content(
                role="user",
                parts=[
                    types.Part.from_function_response(
                        name="get_current_datetime",
                        id="tc_user_role",
                        response={"status": "ok"},
                    )
                ],
            )
        ],
        system_instruction="Be concise.",
    )
    assert any(
        m.get("role") == "tool" and m.get("tool_call_id") == "tc_user_role"
        for m in serialized
    )
