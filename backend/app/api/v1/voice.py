"""Hybrid Voice Engine TTS, STT, and single-hop low-latency voice turn endpoints."""

import base64
import logging
from typing import Literal

from fastapi import APIRouter, Depends, File, Form, Response, UploadFile

from app.api.deps import get_app_settings, get_current_user, get_orchestrator, get_voice_service
from app.core.config import Settings
from app.schemas.auth import UserProfile
from app.schemas.voice import TranscriptionResponse, TTSRequest, VoiceTurnResponse
from app.services.orchestrator import JarvisOrchestrator
from app.services.voice_service import VoiceService

router = APIRouter(prefix="/voice", tags=["voice"])
logger = logging.getLogger(__name__)


@router.post("/tts")
async def text_to_speech(
    payload: TTSRequest,
    current_user: UserProfile = Depends(get_current_user),
    voice_service: VoiceService = Depends(get_voice_service),
) -> Response:
    """Synthesize MP3 audio via ElevenLabs or automatic edge-tts fallback."""
    provider = payload.provider or current_user.preferences.tts_provider
    language = payload.language or current_user.preferences.language
    result = await voice_service.synthesize(
        text=payload.text,
        provider_preference=provider,
        language=language,
    )
    headers = {
        "X-TTS-Provider-Used": result.provider_used,
        "X-TTS-Voice": result.voice_used,
        "X-TTS-Fallback": "true" if result.fallback_triggered else "false",
    }
    if result.fallback_reason:
        headers["X-TTS-Fallback-Reason"] = result.fallback_reason

    return Response(
        content=result.audio_bytes,
        media_type=result.content_type,
        headers=headers,
    )


@router.post("/transcribe", response_model=TranscriptionResponse)
async def transcribe_voice(
    file: UploadFile = File(...),
    _: UserProfile = Depends(get_current_user),
    voice_service: VoiceService = Depends(get_voice_service),
) -> TranscriptionResponse:
    """Transcribe recorded PWA voice audio using Gemini multimodal audio input."""
    audio_bytes = await file.read()
    mime_type = file.content_type or "audio/webm"
    return await voice_service.transcribe(audio_bytes=audio_bytes, mime_type=mime_type)


_NOISE_TRANSCRIPTS = {"", ".", "..", "...", "[silence]", "(silence)", "[inaudible]", "(inaudible)"}


@router.post("/turn", response_model=VoiceTurnResponse)
async def process_voice_turn(
    file: UploadFile = File(...),
    session_id: str | None = Form(default=None),
    thinking_level: Literal["minimal", "low", "medium", "high"] | None = Form(default=None),
    include_audio: bool = Form(default=False),
    current_user: UserProfile = Depends(get_current_user),
    voice_service: VoiceService = Depends(get_voice_service),
    orchestrator: JarvisOrchestrator = Depends(get_orchestrator),
    settings: Settings = Depends(get_app_settings),
) -> VoiceTurnResponse:
    """Transcribe audio and execute a low-latency Jarvis turn (optionally with inline TTS)."""
    audio_bytes = await file.read()
    mime_type = file.content_type or "audio/webm"
    transcription = await voice_service.transcribe(audio_bytes=audio_bytes, mime_type=mime_type)

    cleaned_text = transcription.text.strip()
    if cleaned_text.lower() in _NOISE_TRANSCRIPTS or len(cleaned_text) < 2:
        return VoiceTurnResponse(
            transcript="",
            detected_language=transcription.detected_language,
            model_used=transcription.model_used,
            turn_result=None,
        )

    effective_thinking = thinking_level or settings.gemini_voice_thinking_level
    turn = await orchestrator.run_turn(
        user_id=current_user.user_id,
        session_id=session_id.strip() if session_id and session_id.strip() else None,
        user_message=cleaned_text,
        thinking_level=effective_thinking,
    )

    audio_b64: str | None = None
    audio_ct: str | None = None
    tts_provider_used: str | None = None

    if include_audio:
        speech_text: str | None = None
        if turn.pending_approvals:
            first_tool = turn.pending_approvals[0].tool_name.replace("_", " ")
            speech_text = f"Authorization required for {first_tool}. Say Approve or Cancel."
        elif turn.assistant_message and turn.assistant_message.content.strip():
            speech_text = turn.assistant_message.content.strip()

        if speech_text:
            try:
                tts = await voice_service.synthesize(
                    text=speech_text,
                    provider_preference=current_user.preferences.tts_provider,
                    language=current_user.preferences.language,
                )
                audio_b64 = base64.b64encode(tts.audio_bytes).decode("ascii")
                audio_ct = tts.content_type
                tts_provider_used = tts.provider_used
            except Exception as exc:
                logger.warning("Inline TTS synthesis failed in /voice/turn: %s", exc)

    return VoiceTurnResponse(
        transcript=cleaned_text,
        detected_language=transcription.detected_language,
        model_used=transcription.model_used,
        turn_result=turn,
        audio_base64=audio_b64,
        audio_content_type=audio_ct,
        tts_provider_used=tts_provider_used,
    )
