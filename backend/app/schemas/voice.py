"""Hybrid voice (TTS & STT) schemas."""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.schemas.auth import TTSProvider, VoiceLanguage
from app.schemas.chat import ChatTurnResponse


class TTSRequest(BaseModel):
    """Synthesize speech via ElevenLabs with automatic edge-tts fallback."""

    model_config = ConfigDict(extra="forbid")

    text: str = Field(..., min_length=1, max_length=4000)
    provider: TTSProvider | None = None
    language: VoiceLanguage | None = None

    @field_validator("text")
    @classmethod
    def _clean_text(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Text for TTS synthesis must not be empty.")
        return cleaned


class TranscriptionResponse(BaseModel):
    """Result of Gemini multimodal audio transcription."""

    text: str
    detected_language: str
    model_used: str
    provider: Literal["gemini"] = "gemini"


class VoiceTurnResponse(BaseModel):
    """Single-hop voice audio transcription + Gemini orchestrator response."""

    transcript: str
    detected_language: str
    model_used: str
    turn_result: ChatTurnResponse | None = None
    audio_base64: str | None = None
    audio_content_type: str | None = None
    tts_provider_used: str | None = None
