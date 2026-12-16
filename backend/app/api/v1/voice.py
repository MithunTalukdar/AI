"""Hybrid Voice Engine TTS, STT, and direct multimodal audio turn endpoints."""

import base64
import logging
from typing import Literal

from fastapi import APIRouter, Depends, File, Form, Response, UploadFile

from app.api.deps import get_app_settings, get_current_user, get_orchestrator, get_voice_service
from app.core.config import Settings
from app.core.exceptions import ValidationFailedError
from app.schemas.auth import UserProfile
from app.schemas.chat import ChatTurnResponse
from app.schemas.voice import TranscriptionResponse, TTSRequest, VoiceTurnResponse
from app.services.orchestrator import JarvisOrchestrator
from app.services.voice_service import VoiceService, detect_language

router = APIRouter(prefix="/voice", tags=["voice"])
logger = logging.getLogger(__name__)

_NOISE_TRANSCRIPTS = {"", ".", "..", "...", "[silence]", "(silence)", "[inaudible]", "(inaudible)"}


async def _synthesize_inline_tts(
    *,
    turn: ChatTurnResponse,
    current_user: UserProfile,
    voice_service: VoiceService,
) -> tuple[str | None, str | None, str | None]:
    speech_text: str | None = None
    if turn.pending_approvals:
        first_tool = turn.pending_approvals[0].tool_name.replace("_", " ")
        speech_text = f"Authorization required for {first_tool}. Say Approve or Cancel."
    elif turn.assistant_message and turn.assistant_message.content.strip():
        speech_text = turn.assistant_message.content.strip()

    if not speech_text:
        return (None, None, None)

    try:
        tts = await voice_service.synthesize(
            text=speech_text,
            provider_preference=current_user.preferences.tts_provider,
            language=current_user.preferences.language,
        )
        return (
            base64.b64encode(tts.audio_bytes).decode("ascii"),
            tts.content_type,
            tts.provider_used,
        )
    except Exception as exc:
        logger.warning("Inline TTS synthesis failed in voice turn: %s", exc)
        return (None, None, None)


async def _run_direct_audio_turn(
    *,
    audio_bytes: bytes,
    mime_type: str,
    session_id: str | None,
    thinking_level: Literal["minimal", "low", "medium", "high"] | None,
    include_audio: bool,
    current_user: UserProfile,
    voice_service: VoiceService,
    orchestrator: JarvisOrchestrator,
    settings: Settings,
) -> VoiceTurnResponse:
    if not audio_bytes:
        raise ValidationFailedError("Uploaded audio recording is empty.")
    if len(audio_bytes) > settings.voice_max_upload_bytes:
        raise ValidationFailedError("Audio recording exceeds upload size limit.")

    effective_thinking = thinking_level or settings.gemini_voice_thinking_level
    clean_session = session_id.strip() if session_id and session_id.strip() else None

    label, turn = await orchestrator.run_audio_turn(
        user_id=current_user.user_id,
        session_id=clean_session,
        audio_bytes=audio_bytes,
        mime_type=mime_type,
        thinking_level=effective_thinking,
    )
    model_used = getattr(orchestrator._model, "last_model_used", settings.gemini_model)
    if turn is None or not label:
        return VoiceTurnResponse(
            transcript="",
            detected_language="en",
            model_used=model_used,
            turn_result=None,
        )

    reply_text = turn.assistant_message.content if turn.assistant_message else ""
    detected_lang = detect_language(reply_text)
    audio_b64: str | None = None
    audio_ct: str | None = None
    tts_provider_used: str | None = None
    if include_audio:
        audio_b64, audio_ct, tts_provider_used = await _synthesize_inline_tts(
            turn=turn,
            current_user=current_user,
            voice_service=voice_service,
        )

    return VoiceTurnResponse(
        transcript=label,
        detected_language=detected_lang,
        model_used=model_used,
        turn_result=turn,
        audio_base64=audio_b64,
        audio_content_type=audio_ct,
        tts_provider_used=tts_provider_used,
    )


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


@router.post("/audio-turn", response_model=VoiceTurnResponse)
async def process_direct_audio_turn(
    file: UploadFile = File(...),
    session_id: str | None = Form(default=None),
    thinking_level: Literal["minimal", "low", "medium", "high"] | None = Form(default="low"),
    include_audio: bool = Form(default=True),
    current_user: UserProfile = Depends(get_current_user),
    voice_service: VoiceService = Depends(get_voice_service),
    orchestrator: JarvisOrchestrator = Depends(get_orchestrator),
    settings: Settings = Depends(get_app_settings),
) -> VoiceTurnResponse:
    """Single-call multimodal audio turn: passes WebM/Opus straight to gemini-4-hydrogen."""
    audio_bytes = await file.read()
    mime_type = file.content_type or "audio/webm"
    return await _run_direct_audio_turn(
        audio_bytes=audio_bytes,
        mime_type=mime_type,
        session_id=session_id,
        thinking_level=thinking_level or "low",
        include_audio=include_audio,
        current_user=current_user,
        voice_service=voice_service,
        orchestrator=orchestrator,
        settings=settings,
    )


@router.post("/turn", response_model=VoiceTurnResponse)
async def process_voice_turn(
    file: UploadFile = File(...),
    session_id: str | None = Form(default=None),
    thinking_level: Literal["minimal", "low", "medium", "high"] | None = Form(default=None),
    include_audio: bool = Form(default=False),
    mode: Literal["transcribe_first", "direct_audio"] = Form(default="transcribe_first"),
    current_user: UserProfile = Depends(get_current_user),
    voice_service: VoiceService = Depends(get_voice_service),
    orchestrator: JarvisOrchestrator = Depends(get_orchestrator),
    settings: Settings = Depends(get_app_settings),
) -> VoiceTurnResponse:
    """Execute a voice turn (direct multimodal Gemini audio or transcribe-first compatibility)."""
    audio_bytes = await file.read()
    mime_type = file.content_type or "audio/webm"

    if mode == "direct_audio":
        return await _run_direct_audio_turn(
            audio_bytes=audio_bytes,
            mime_type=mime_type,
            session_id=session_id,
            thinking_level=thinking_level or "low",
            include_audio=include_audio,
            current_user=current_user,
            voice_service=voice_service,
            orchestrator=orchestrator,
            settings=settings,
        )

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
        audio_b64, audio_ct, tts_provider_used = await _synthesize_inline_tts(
            turn=turn,
            current_user=current_user,
            voice_service=voice_service,
        )

    return VoiceTurnResponse(
        transcript=cleaned_text,
        detected_language=transcription.detected_language,
        model_used=transcription.model_used,
        turn_result=turn,
        audio_base64=audio_b64,
        audio_content_type=audio_ct,
        tts_provider_used=tts_provider_used,
    )
