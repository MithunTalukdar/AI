"""Tests for Hybrid Voice Engine (ElevenLabs primary + edge-tts fallback + Gemini STT)."""

import pytest
from elevenlabs.core import ApiError
from fastapi import FastAPI
from httpx import AsyncClient

from app.core.config import Settings
from app.services.voice_service import VoiceService
from tests.conftest import FakeGeminiService


@pytest.mark.asyncio
async def test_tts_falls_back_to_edge_tts_when_elevenlabs_key_missing(
    client: AsyncClient,
    auth_headers: dict[str, str],
    test_app: FastAPI,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    voice_svc: VoiceService = test_app.state.voice_service
    captured_voices: list[str] = []

    async def fake_edge_tts(*, text: str, voice: str) -> bytes:
        captured_voices.append(voice)
        return b"FAKE_MP3_EDGE_AUDIO"

    monkeypatch.setattr(voice_svc, "_synthesize_edge_tts", fake_edge_tts)

    # English text -> en-GB-RyanNeural
    en_resp = await client.post(
        "/api/v1/voice/tts",
        headers=auth_headers,
        json={"text": "Systems online, sir."},
    )
    assert en_resp.status_code == 200
    assert en_resp.content == b"FAKE_MP3_EDGE_AUDIO"
    assert en_resp.headers["x-tts-provider-used"] == "edge-tts"
    assert en_resp.headers["x-tts-fallback"] == "true"
    assert en_resp.headers["x-tts-fallback-reason"] == "missing_api_key"
    assert en_resp.headers["x-tts-voice"] == "en-GB-RyanNeural"

    # Bengali text -> auto-detected bn-IN-BashkarNeural
    bn_resp = await client.post(
        "/api/v1/voice/tts",
        headers=auth_headers,
        json={"text": "সুপ্রভাত, সব সিস্টেম সচল আছে।"},
    )
    assert bn_resp.status_code == 200
    assert bn_resp.headers["x-tts-voice"] == "bn-IN-BashkarNeural"
    assert captured_voices == ["en-GB-RyanNeural", "bn-IN-BashkarNeural"]


@pytest.mark.asyncio
async def test_tts_uses_elevenlabs_and_falls_back_on_quota_exceeded(
    monkeypatch: pytest.MonkeyPatch,
    fake_gemini: FakeGeminiService,
) -> None:
    settings = Settings(
        app_env="test",
        jwt_secret="test-only-ephemeral-secret-key-at-least-32-bytes-long",
        elevenlabs_api_key="dummy-elevenlabs-key",
        default_tts_provider="auto",
    )
    svc = VoiceService(settings=settings, transcriber=fake_gemini)

    async def fake_elevenlabs_ok(*, text: str, api_key: str) -> bytes:
        assert api_key == "dummy-elevenlabs-key"
        return b"FAKE_MP3_ELEVENLABS"

    async def fake_edge_tts(*, text: str, voice: str) -> bytes:
        return b"FAKE_MP3_EDGE_FALLBACK"

    monkeypatch.setattr(svc, "_synthesize_elevenlabs", fake_elevenlabs_ok)
    monkeypatch.setattr(svc, "_synthesize_edge_tts", fake_edge_tts)

    ok_res = await svc.synthesize(text="Primary ElevenLabs active.")
    assert ok_res.provider_used == "elevenlabs"
    assert ok_res.fallback_triggered is False
    assert ok_res.audio_bytes == b"FAKE_MP3_ELEVENLABS"

    # Now simulate ElevenLabs 429 quota exceeded -> transparent edge-tts fallback
    async def fake_elevenlabs_quota(*, text: str, api_key: str) -> bytes:
        raise ApiError(status_code=429, body={"detail": {"status": "quota_exceeded"}})

    monkeypatch.setattr(svc, "_synthesize_elevenlabs", fake_elevenlabs_quota)
    fallback_res = await svc.synthesize(text="Quota exceeded fallback test.")
    assert fallback_res.provider_used == "edge-tts"
    assert fallback_res.fallback_triggered is True
    assert fallback_res.fallback_reason == "elevenlabs_quota_429"
    assert fallback_res.audio_bytes == b"FAKE_MP3_EDGE_FALLBACK"


@pytest.mark.asyncio
async def test_voice_transcribe_endpoint(
    client: AsyncClient,
    auth_headers: dict[str, str],
    fake_gemini: FakeGeminiService,
) -> None:
    fake_gemini.transcribe_result = ("Jarvis, remind me at 5 PM.", "en", "gemini-4-hydrogen")
    resp = await client.post(
        "/api/v1/voice/transcribe",
        headers=auth_headers,
        files={"file": ("voice.webm", b"RIFF_FAKE_WEBM_BYTES", "audio/webm")},
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["text"] == "Jarvis, remind me at 5 PM."
    assert body["detected_language"] == "en"
    assert body["model_used"] == "gemini-4-hydrogen"


@pytest.mark.asyncio
async def test_single_hop_voice_turn_low_latency_and_empty_silence(
    client: AsyncClient,
    auth_headers: dict[str, str],
    fake_gemini: FakeGeminiService,
) -> None:
    fake_gemini.transcribe_result = ("What is my schedule today?", "en", "gemini-4-hydrogen")
    fake_gemini.queue_text_response("You have zero conflicting events today.")

    resp = await client.post(
        "/api/v1/voice/turn",
        headers=auth_headers,
        files={"file": ("voice.webm", b"RIFF_FAKE_WEBM_BYTES", "audio/webm")},
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["transcript"] == "What is my schedule today?"
    assert body["turn_result"]["status"] == "completed"
    assert "zero conflicting" in body["turn_result"]["assistant_message"]["content"]
    assert fake_gemini.recorded_thinking_levels[-1] == "low"

    # Empty silence returns cleanly without invoking Gemini orchestrator
    fake_gemini.transcribe_result = ("   ", "en", "gemini-4-hydrogen")
    silent_resp = await client.post(
        "/api/v1/voice/turn",
        headers=auth_headers,
        files={"file": ("silence.webm", b"RIFF_SILENCE", "audio/webm")},
    )
    assert silent_resp.status_code == 200
    silent_body = silent_resp.json()
    assert silent_body["transcript"] == ""
    assert silent_body["turn_result"] is None


@pytest.mark.asyncio
async def test_direct_multimodal_audio_turn_bypasses_stt_and_runs_tools(
    client: AsyncClient,
    auth_headers: dict[str, str],
    fake_gemini: FakeGeminiService,
) -> None:
    # 1. [NO_SPEECH] response skips saving DB turns
    fake_gemini.queue_text_response("[NO_SPEECH]")
    quiet = await client.post(
        "/api/v1/voice/audio-turn",
        headers=auth_headers,
        files={"file": ("noise.webm", b"WEBM_NOISE_BYTES", "audio/webm")},
        data={"include_audio": "false"},
    )
    assert quiet.status_code == 200
    assert quiet.json()["transcript"] == ""
    assert quiet.json()["turn_result"] is None

    # 2. Direct Bangla/English voice command triggers tool immediately in one multimodal turn
    fake_gemini.queue_function_call_response(
        [("open_browser_tab", {"url": "https://mail.google.com"})],
        thought_signature=b"sig_direct_audio",
    )
    fake_gemini.queue_text_response("আপনার জিমেইল ট্যাব খুলে দিয়েছি।")

    resp = await client.post(
        "/api/v1/voice/audio-turn",
        headers=auth_headers,
        files={"file": ("bangla_cmd.webm", b"WEBM_OPUS_VOICE_BYTES", "audio/webm")},
        data={"thinking_level": "low", "include_audio": "false"},
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["detected_language"] == "bn"
    assert body["turn_result"]["status"] == "completed"
    assert "জিমেইল" in body["turn_result"]["assistant_message"]["content"]
    assert fake_gemini.recorded_thinking_levels[-1] == "low"
    # Verify raw WebM audio bytes were passed directly & tool response used role="user"
    initial_user_parts = fake_gemini.recorded_contents[-2][-1].parts
    assert any(getattr(p, "inline_data", None) is not None for p in initial_user_parts)
    tool_response_turn = fake_gemini.recorded_contents[-1][-1]
    assert tool_response_turn.role == "user"
    tool_parts = tool_response_turn.parts or []
    assert any(getattr(p, "function_response", None) is not None for p in tool_parts)


@pytest.mark.asyncio
async def test_malformed_audio_error_returns_empty_gracefully(
    client: AsyncClient,
    auth_headers: dict[str, str],
    fake_gemini: FakeGeminiService,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from app.core.exceptions import ExternalServiceError

    async def fail_malformed(**_kwargs: object) -> object:
        raise ExternalServiceError(
            "Gemini model call failed: 400 INVALID_ARGUMENT. "
            "Unable to process input: the file or media data is empty, corrupted, or malformed."
        )

    monkeypatch.setattr(fake_gemini, "generate_with_tools", fail_malformed)
    resp = await client.post(
        "/api/v1/voice/audio-turn",
        headers=auth_headers,
        files={"file": ("clipped.webm", b"PARTIAL_WEBM_HEADER", "audio/webm")},
        data={"include_audio": "false"},
    )
    assert resp.status_code == 200
    assert resp.json()["transcript"] == ""
    assert resp.json()["turn_result"] is None
