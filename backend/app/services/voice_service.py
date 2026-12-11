"""Hybrid Voice Engine: ElevenLabs primary TTS with automatic edge-tts fallback + Gemini STT."""

import asyncio
import logging
import re
from dataclasses import dataclass
from typing import Literal, Protocol

import edge_tts
from elevenlabs.client import AsyncElevenLabs
from elevenlabs.core import ApiError

from app.core.config import Settings
from app.core.exceptions import ExternalServiceError, ValidationFailedError
from app.schemas.auth import TTSProvider, VoiceLanguage
from app.schemas.voice import TranscriptionResponse

logger = logging.getLogger(__name__)

_BENGALI_CHAR_RE = re.compile(r"[\u0980-\u09FF]")


@dataclass(frozen=True, slots=True)
class TTSResult:
    """Result returned by Hybrid Voice Engine synthesis."""

    audio_bytes: bytes
    content_type: str
    provider_used: Literal["elevenlabs", "edge-tts"]
    voice_used: str
    fallback_triggered: bool
    fallback_reason: str | None = None


class AudioTranscriber(Protocol):
    """Protocol for multimodal audio transcription."""

    async def transcribe_audio(
        self, audio_bytes: bytes, mime_type: str
    ) -> tuple[str, str, str]:
        """Return (text, detected_language, model_used)."""


def detect_language(text: str) -> Literal["en", "bn"]:
    """Detect Bengali script automatically; otherwise default to English."""
    if _BENGALI_CHAR_RE.search(text):
        return "bn"
    return "en"


class VoiceService:
    """Synthesizes speech via ElevenLabs with transparent fallback to free edge-tts."""

    def __init__(self, settings: Settings, transcriber: AudioTranscriber) -> None:
        self._settings = settings
        self._transcriber = transcriber
        self._elevenlabs_client: AsyncElevenLabs | None = None
        self._elevenlabs_client_key: str | None = None

    def _get_elevenlabs_client(self, api_key: str) -> AsyncElevenLabs:
        if self._elevenlabs_client is None or self._elevenlabs_client_key != api_key:
            self._elevenlabs_client = AsyncElevenLabs(api_key=api_key, timeout=15.0)
            self._elevenlabs_client_key = api_key
        return self._elevenlabs_client

    def resolve_edge_voice(self, language: VoiceLanguage, text: str) -> str:
        """Select en-GB-RyanNeural or bn-IN-BashkarNeural based on language setting or text."""
        effective_lang = detect_language(text) if language == "auto" else language
        if effective_lang == "bn":
            return self._settings.edge_tts_voice_bn
        return self._settings.edge_tts_voice_en

    async def synthesize(
        self,
        *,
        text: str,
        provider_preference: TTSProvider = "auto",
        language: VoiceLanguage = "auto",
    ) -> TTSResult:
        """Synthesize MP3 audio via ElevenLabs or automatic edge-tts fallback."""
        edge_voice = self.resolve_edge_voice(language, text)

        if provider_preference == "edge_tts":
            audio = await self._synthesize_edge_tts(text=text, voice=edge_voice)
            return TTSResult(
                audio_bytes=audio,
                content_type="audio/mpeg",
                provider_used="edge-tts",
                voice_used=edge_voice,
                fallback_triggered=False,
            )

        elevenlabs_key = self._settings.get_elevenlabs_api_key()
        if not elevenlabs_key:
            logger.info("ElevenLabs API key missing; using free edge-tts (%s).", edge_voice)
            audio = await self._synthesize_edge_tts(text=text, voice=edge_voice)
            return TTSResult(
                audio_bytes=audio,
                content_type="audio/mpeg",
                provider_used="edge-tts",
                voice_used=edge_voice,
                fallback_triggered=True,
                fallback_reason="missing_api_key",
            )

        try:
            audio = await self._synthesize_elevenlabs(text=text, api_key=elevenlabs_key)
            return TTSResult(
                audio_bytes=audio,
                content_type="audio/mpeg",
                provider_used="elevenlabs",
                voice_used=self._settings.elevenlabs_voice_id,
                fallback_triggered=False,
            )
        except Exception as exc:
            reason = self._classify_elevenlabs_error(exc)
            logger.warning(
                "ElevenLabs TTS failed (%s: %s). Falling back to edge-tts (%s).",
                reason,
                exc,
                edge_voice,
            )
            audio = await self._synthesize_edge_tts(text=text, voice=edge_voice)
            return TTSResult(
                audio_bytes=audio,
                content_type="audio/mpeg",
                provider_used="edge-tts",
                voice_used=edge_voice,
                fallback_triggered=True,
                fallback_reason=reason,
            )

    async def _synthesize_elevenlabs(self, *, text: str, api_key: str) -> bytes:
        """Stream MP3 audio from persistent ElevenLabs AsyncElevenLabs client."""
        client = self._get_elevenlabs_client(api_key)
        audio_stream = client.text_to_speech.convert(
            text=text,
            voice_id=self._settings.elevenlabs_voice_id,
            model_id=self._settings.elevenlabs_model_id,
            optimize_streaming_latency=3,
            output_format="mp3_44100_64",
        )
        # Support both awaitable coroutine and direct async iterator across SDK versions
        if hasattr(audio_stream, "__await__"):
            audio_stream = await audio_stream

        chunks: list[bytes] = []
        async for chunk in audio_stream:
            if chunk:
                chunks.append(chunk)

        audio = b"".join(chunks)
        if not audio:
            raise ExternalServiceError("ElevenLabs returned empty audio output.")
        return audio

    async def _synthesize_edge_tts(self, *, text: str, voice: str) -> bytes:
        """Synthesize MP3 audio via free Microsoft Neural edge-tts."""
        try:
            communicate = edge_tts.Communicate(text=text, voice=voice)
            chunks: list[bytes] = []
            async for chunk in communicate.stream():
                if chunk.get("type") == "audio" and chunk.get("data"):
                    chunks.append(chunk["data"])
            audio = b"".join(chunks)
            if not audio:
                raise ExternalServiceError("edge-tts returned empty audio output.")
            return audio
        except ExternalServiceError:
            raise
        except Exception as exc:
            raise ExternalServiceError(
                f"Both primary TTS and edge-tts synthesis failed: {exc}"
            ) from exc

    async def transcribe(self, *, audio_bytes: bytes, mime_type: str) -> TranscriptionResponse:
        """Transcribe uploaded audio clip via Gemini multimodal understanding."""
        if not audio_bytes:
            raise ValidationFailedError("Audio recording is empty.")
        if len(audio_bytes) > self._settings.voice_max_upload_bytes:
            max_bytes = self._settings.voice_max_upload_bytes
            raise ValidationFailedError(
                f"Audio upload exceeds maximum size of {max_bytes} bytes."
            )
        normalized_mime = (mime_type or "audio/webm").split(";")[0].strip().lower()
        text, detected_lang, model_used = await self._transcriber.transcribe_audio(
            audio_bytes, normalized_mime
        )
        return TranscriptionResponse(
            text=text,
            detected_language=detected_lang,
            model_used=model_used,
        )

    @staticmethod
    def _classify_elevenlabs_error(exc: Exception) -> str:
        if isinstance(exc, ApiError):
            status_code = getattr(exc, "status_code", None)
            if status_code in (401, 403):
                return f"elevenlabs_auth_{status_code}"
            if status_code in (402, 429):
                return f"elevenlabs_quota_{status_code}"
            return f"elevenlabs_api_{status_code or 'error'}"
        if isinstance(exc, (TimeoutError, asyncio.TimeoutError)):
            return "elevenlabs_timeout"
        return f"elevenlabs_{type(exc).__name__}"
