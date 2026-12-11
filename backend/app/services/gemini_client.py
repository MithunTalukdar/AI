"""Google GenAI SDK wrapper for gemini-4-hydrogen, embeddings, and audio transcription."""

import asyncio
import json
import logging
import time
from collections.abc import Awaitable, Callable
from typing import Any

from google import genai
from google.genai import errors as genai_errors
from google.genai import types

from app.core.config import Settings
from app.core.exceptions import ExternalServiceError

logger = logging.getLogger(__name__)

_FALLBACK_HTTP_CODES = {404, 429, 500, 502, 503, 504}


class GeminiService:
    """Async wrapper over google-genai for chat orchestration, embeddings, and STT."""

    def __init__(self, settings: Settings) -> None:
        self._settings = settings
        self._client: genai.Client | None = None
        self.last_model_used: str = settings.gemini_model
        self._cooldown_until: dict[str, float] = {}

    def _get_client(self) -> genai.Client:
        if self._client is None:
            api_key = self._settings.require_gemini_api_key()
            self._client = genai.Client(
                api_key=api_key,
                http_options=types.HttpOptions(
                    timeout=20_000,
                    retry_options=types.HttpRetryOptions(attempts=1),
                ),
            )
        return self._client

    async def _call_with_fallback(
        self,
        invoke: Callable[[genai.Client, str], Awaitable[types.GenerateContentResponse]],
    ) -> tuple[types.GenerateContentResponse, str]:
        """Try active models first and cool down 429/503 models to avoid repeated retry stalls."""
        client = self._get_client()
        candidates = self._settings.gemini_candidate_models
        now = time.monotonic()
        ordered = [m for m in candidates if self._cooldown_until.get(m, 0.0) <= now] + [
            m for m in candidates if self._cooldown_until.get(m, 0.0) > now
        ]
        last_exc: Exception | None = None

        for idx, model_name in enumerate(ordered):
            try:
                response = await asyncio.wait_for(invoke(client, model_name), timeout=8.5)
                self._cooldown_until.pop(model_name, None)
                self.last_model_used = model_name
                if model_name != candidates[0]:
                    logger.warning(
                        "Primary model '%s' unavailable; served via fallback '%s'.",
                        candidates[0],
                        model_name,
                    )
                return response, model_name
            except genai_errors.APIError as exc:
                last_exc = exc
                status_code = getattr(exc, "code", None)
                if status_code in _FALLBACK_HTTP_CODES and idx < len(ordered) - 1:
                    self._cooldown_until[model_name] = time.monotonic() + 300.0
                    logger.warning(
                        "Gemini model '%s' returned %s; cooling down and trying fallback.",
                        model_name,
                        status_code,
                    )
                    continue
                raise ExternalServiceError(
                    f"Gemini model call failed: {exc}",
                    details={"model": model_name, "status_code": status_code},
                ) from exc
            except Exception as exc:
                last_exc = exc
                if idx < len(ordered) - 1:
                    self._cooldown_until[model_name] = time.monotonic() + 300.0
                    logger.warning(
                        "Gemini model '%s' failed (%s); trying fallback model.",
                        model_name,
                        exc,
                    )
                    continue
                raise ExternalServiceError(
                    f"Gemini model call failed: {exc}",
                    details={"model": model_name},
                ) from exc

        raise ExternalServiceError(
            f"All Gemini candidate models failed: {last_exc}",
            details={"candidates": ordered},
        )

    async def generate_with_tools(
        self,
        *,
        contents: list[types.Content],
        tools: list[types.Tool],
        system_instruction: str,
        thinking_level: str | None = None,
    ) -> types.GenerateContentResponse:
        """Call gemini-4-hydrogen (with automatic fallback) and structured tool declarations."""
        effective_thinking = thinking_level or self._settings.gemini_thinking_level
        config = types.GenerateContentConfig(
            system_instruction=system_instruction,
            tools=tools if tools else None,
            thinking_config=types.ThinkingConfig(
                thinking_level=effective_thinking
            ),
            automatic_function_calling=types.AutomaticFunctionCallingConfig(disable=True),
        )
        response, _ = await self._call_with_fallback(
            lambda client, model: client.aio.models.generate_content(
                model=model,
                contents=contents,
                config=config,
            )
        )
        return response

    async def embed_text(self, text: str) -> list[float]:
        """Generate dense text embedding via gemini-embedding-001."""
        client = self._get_client()
        try:
            response = await client.aio.models.embed_content(
                model=self._settings.embedding_model,
                contents=text,
                config=types.EmbedContentConfig(
                    output_dimensionality=self._settings.embedding_dimensions
                ),
            )
            if not response.embeddings or not response.embeddings[0].values:
                raise ExternalServiceError("Gemini embedding response returned no vector values.")
            return [float(v) for v in response.embeddings[0].values]
        except ExternalServiceError:
            raise
        except Exception as exc:
            logger.exception("Gemini embed_content failed: %s", exc)
            raise ExternalServiceError(
                f"Embedding generation failed: {exc}",
                details={"model": self._settings.embedding_model},
            ) from exc

    async def transcribe_audio(
        self, audio_bytes: bytes, mime_type: str
    ) -> tuple[str, str, str]:
        """Transcribe uploaded audio clip quickly with minimal thinking latency."""
        prompt = (
            "Transcribe the exact spoken words in this audio recording. "
            "The user speaks English, Bengali, or mixed English+Bengali commands for Jarvis. "
            "If there is only silence or background noise with no clear speech, return \"\". "
            'Return ONLY valid JSON with keys "text" (string) and "detected_language" '
            '(ISO code "en" or "bn").'
        )
        contents = [
            types.Part.from_bytes(data=audio_bytes, mime_type=mime_type),
            prompt,
        ]
        config = types.GenerateContentConfig(
            response_mime_type="application/json",
            temperature=0.0,
            thinking_config=types.ThinkingConfig(thinking_level="minimal"),
            automatic_function_calling=types.AutomaticFunctionCallingConfig(disable=True),
        )
        response, model_used = await self._call_with_fallback(
            lambda client, model: client.aio.models.generate_content(
                model=model,
                contents=contents,
                config=config,
            )
        )
        raw_text = (response.text or "").strip()
        parsed = self._parse_transcription_json(raw_text)
        return (
            parsed["text"],
            parsed["detected_language"],
            model_used,
        )

    @staticmethod
    def _parse_transcription_json(raw_text: str) -> dict[str, str]:
        if not raw_text:
            return {"text": "", "detected_language": "en"}
        try:
            data: Any = json.loads(raw_text)
            if isinstance(data, dict):
                return {
                    "text": str(data.get("text", "")).strip(),
                    "detected_language": str(data.get("detected_language", "en")).strip() or "en",
                }
        except json.JSONDecodeError:
            pass
        return {"text": raw_text, "detected_language": "en"}
