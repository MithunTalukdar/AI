"""AI orchestrator wrapper: Groq LPU fast inference + Whisper STT with Gemini fallback."""

import asyncio
import json
import logging
import re
import time
from collections.abc import Awaitable, Callable
from typing import Any

import httpx
from google import genai
from google.genai import errors as genai_errors
from google.genai import types

from app.core.config import Settings
from app.core.exceptions import ExternalServiceError

logger = logging.getLogger(__name__)

_FALLBACK_HTTP_CODES = {404, 429, 500, 502, 503, 504}
_THINK_TAG_RE = re.compile(r"<think>.*?</think>\s*", re.DOTALL)
_SILENCE_PHRASES = {"", "thank you", "thank you.", "thanks", "thanks.", "you", "bye", "bye."}


def _supports_minimal_thinking(model_name: str) -> bool:
    """Only Flash-series models reliably accept thinking_level='minimal'."""
    lowered = model_name.lower()
    return "flash" in lowered and "hydrogen" not in lowered


def _resolve_thinking_level(model_name: str, requested: str) -> str:
    """Downgrade unsupported 'minimal' requests cleanly to 'low' per model."""
    if requested == "minimal" and not _supports_minimal_thinking(model_name):
        return "low"
    return requested


class GeminiService:
    """Async multi-provider brain: Groq LPU fast primary + Google Gemini automatic fallback."""

    def __init__(self, settings: Settings) -> None:
        self._settings = settings
        self._client: genai.Client | None = None
        self._groq_http: httpx.AsyncClient | None = None
        self.last_model_used: str = settings.gemini_model
        self._cooldown_until: dict[str, float] = {}

    def _get_groq_http(self) -> httpx.AsyncClient:
        if self._groq_http is None or self._groq_http.is_closed:
            self._groq_http = httpx.AsyncClient(timeout=10.0)
        return self._groq_http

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
        *,
        timeout_seconds: float = 6.5,
    ) -> tuple[types.GenerateContentResponse, str]:
        """Try active models first and cool down slow/429/503/unsupported models."""
        client = self._get_client()
        candidates = self._settings.gemini_candidate_models
        now = time.monotonic()
        ordered = [m for m in candidates if self._cooldown_until.get(m, 0.0) <= now] + [
            m for m in candidates if self._cooldown_until.get(m, 0.0) > now
        ]
        last_exc: Exception | None = None

        for idx, model_name in enumerate(ordered):
            try:
                response = await asyncio.wait_for(
                    invoke(client, model_name), timeout=timeout_seconds
                )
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
                can_fallback = status_code in _FALLBACK_HTTP_CODES or (
                    status_code == 400 and "thinking" in str(exc).lower()
                )
                if can_fallback and idx < len(ordered) - 1:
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
                        "Gemini model '%s' failed (%s: %s); trying fallback model.",
                        model_name,
                        type(exc).__name__,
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
        """Route fast text via Groq LPU; route multimodal audio directly to Gemini 4 Hydrogen."""
        requested_thinking = thinking_level or self._settings.gemini_thinking_level
        has_multimodal = any(
            getattr(part, "inline_data", None) is not None
            for content in contents
            for part in (content.parts or [])
        )

        groq_key = None if has_multimodal else self._settings.get_groq_api_key()
        if groq_key:
            groq_resp = await self._try_groq_chat(
                api_key=groq_key,
                contents=contents,
                tools=tools,
                system_instruction=system_instruction,
                thinking_level=requested_thinking,
            )
            if groq_resp is not None:
                return groq_resp

        def _invoke(client: genai.Client, model: str) -> Awaitable[types.GenerateContentResponse]:
            effective = _resolve_thinking_level(model, requested_thinking)
            config = types.GenerateContentConfig(
                system_instruction=system_instruction,
                tools=tools if tools else None,
                thinking_config=types.ThinkingConfig(thinking_level=effective),
                automatic_function_calling=types.AutomaticFunctionCallingConfig(disable=True),
            )
            return client.aio.models.generate_content(
                model=model,
                contents=contents,
                config=config,
            )

        timeout_sec = 12.0 if has_multimodal else 7.0
        response, _ = await self._call_with_fallback(_invoke, timeout_seconds=timeout_sec)
        return response

    async def _try_groq_chat(
        self,
        *,
        api_key: str,
        contents: list[types.Content],
        tools: list[types.Tool],
        system_instruction: str,
        thinking_level: str,
    ) -> types.GenerateContentResponse | None:
        base_candidates = self._settings.groq_candidate_models
        if not base_candidates:
            return None

        # Use flagship 120B first when medium/high reasoning requested; ultra-fast model otherwise
        if thinking_level in ("medium", "high"):
            ordered_base = sorted(
                base_candidates,
                key=lambda m: (0 if "120b" in m else 1),
            )
        else:
            ordered_base = list(base_candidates)

        now = time.monotonic()
        ordered = [m for m in ordered_base if self._cooldown_until.get(m, 0.0) <= now]
        if not ordered:
            return None

        messages = self._to_openai_messages(contents, system_instruction)
        oa_tools = self._to_openai_tools(tools)
        client = self._get_groq_http()
        url = f"{self._settings.groq_base_url.rstrip('/')}/chat/completions"

        for model_name in ordered:
            payload: dict[str, Any] = {
                "model": model_name,
                "messages": messages,
                "temperature": 0.3,
                "max_tokens": 900,
            }
            if oa_tools:
                payload["tools"] = oa_tools
                payload["tool_choice"] = "auto"

            try:
                resp = await asyncio.wait_for(
                    client.post(
                        url,
                        headers={"Authorization": f"Bearer {api_key}"},
                        json=payload,
                    ),
                    timeout=7.0,
                )
                if resp.status_code != 200:
                    self._cooldown_until[model_name] = time.monotonic() + 180.0
                    logger.warning(
                        "Groq model '%s' returned %s; trying next model.",
                        model_name,
                        resp.status_code,
                    )
                    continue

                parsed = self._parse_groq_response(resp.json())
                self._cooldown_until.pop(model_name, None)
                self.last_model_used = model_name
                return parsed
            except Exception as exc:
                self._cooldown_until[model_name] = time.monotonic() + 180.0
                logger.warning("Groq model '%s' failed (%s); trying next model.", model_name, exc)

        return None

    @staticmethod
    def _to_openai_messages(
        contents: list[types.Content],
        system_instruction: str,
    ) -> list[dict[str, Any]]:
        messages: list[dict[str, Any]] = []
        if system_instruction.strip():
            messages.append({"role": "system", "content": system_instruction})

        fallback_call_idx = 0
        for turn in contents:
            parts = list(turn.parts or [])
            if turn.role == "user":
                for p in parts:
                    fr = getattr(p, "function_response", None)
                    if fr is None:
                        continue
                    call_id = str(getattr(fr, "id", None) or f"call_{fallback_call_idx}")
                    messages.append(
                        {
                            "role": "tool",
                            "tool_call_id": call_id,
                            "content": json.dumps(fr.response if fr.response is not None else {}),
                        }
                    )
                texts = [p.text for p in parts if getattr(p, "text", None)]
                if texts:
                    messages.append({"role": "user", "content": "\n".join(texts)})
                continue

            if turn.role == "model":
                texts = [p.text for p in parts if getattr(p, "text", None)]
                tool_calls: list[dict[str, Any]] = []
                for p in parts:
                    fc = getattr(p, "function_call", None)
                    if fc is None or not fc.name:
                        continue
                    fallback_call_idx += 1
                    call_id = str(getattr(fc, "id", None) or f"call_{fallback_call_idx}")
                    tool_calls.append(
                        {
                            "id": call_id,
                            "type": "function",
                            "function": {
                                "name": fc.name,
                                "arguments": json.dumps(dict(fc.args or {})),
                            },
                        }
                    )
                msg: dict[str, Any] = {
                    "role": "assistant",
                    "content": "\n".join(t for t in texts if t) or None,
                }
                if tool_calls:
                    msg["tool_calls"] = tool_calls
                if msg["content"] is not None or tool_calls:
                    messages.append(msg)
                continue

            if turn.role == "tool":
                for p in parts:
                    fr = getattr(p, "function_response", None)
                    if fr is None:
                        continue
                    call_id = str(getattr(fr, "id", None) or f"call_{fallback_call_idx}")
                    messages.append(
                        {
                            "role": "tool",
                            "tool_call_id": call_id,
                            "content": json.dumps(fr.response if fr.response is not None else {}),
                        }
                    )
        return messages

    @staticmethod
    def _to_openai_tools(tools: list[types.Tool]) -> list[dict[str, Any]]:
        oa_tools: list[dict[str, Any]] = []
        for tool_bundle in tools:
            for fd in tool_bundle.function_declarations or []:
                if not fd.name:
                    continue
                schema = dict(fd.parameters_json_schema or {"type": "object", "properties": {}})
                oa_tools.append(
                    {
                        "type": "function",
                        "function": {
                            "name": fd.name,
                            "description": fd.description or "",
                            "parameters": schema,
                        },
                    }
                )
        return oa_tools

    @staticmethod
    def _parse_groq_response(payload: dict[str, Any]) -> types.GenerateContentResponse:
        choices = payload.get("choices") or []
        message = choices[0].get("message", {}) if choices else {}
        tool_calls = message.get("tool_calls") or []

        parts: list[types.Part] = []
        if tool_calls:
            for tc in tool_calls:
                fn = tc.get("function") or {}
                name = str(fn.get("name") or "").strip()
                if not name:
                    continue
                raw_args = fn.get("arguments") or "{}"
                try:
                    parsed_args = (
                        json.loads(raw_args)
                        if isinstance(raw_args, str)
                        else dict(raw_args)
                    )
                except json.JSONDecodeError:
                    parsed_args = {}
                clean_args = (
                    {k: v for k, v in parsed_args.items() if v is not None}
                    if isinstance(parsed_args, dict)
                    else {}
                )
                parts.append(
                    types.Part(
                        function_call=types.FunctionCall(
                            id=str(tc.get("id") or "") or None,
                            name=name,
                            args=clean_args,
                        )
                    )
                )
        else:
            raw_content = str(message.get("content") or "")
            cleaned = _THINK_TAG_RE.sub("", raw_content).strip()
            parts.append(types.Part.from_text(text=cleaned))

        return types.GenerateContentResponse(
            candidates=[
                types.Candidate(
                    content=types.Content(role="model", parts=parts)
                )
            ]
        )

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
        """Transcribe uploaded audio quickly via Groq Whisper first, falling back to Gemini."""
        groq_key = self._settings.get_groq_api_key()
        stt_model = self._settings.groq_stt_model
        if groq_key and stt_model and self._cooldown_until.get(stt_model, 0.0) <= time.monotonic():
            ext = "wav" if "wav" in mime_type else ("ogg" if "ogg" in mime_type else "webm")
            url = f"{self._settings.groq_base_url.rstrip('/')}/audio/transcriptions"
            try:
                client = self._get_groq_http()
                resp = await asyncio.wait_for(
                    client.post(
                        url,
                        headers={"Authorization": f"Bearer {groq_key}"},
                        data={"model": stt_model, "response_format": "verbose_json"},
                        files={"file": (f"command.{ext}", audio_bytes, mime_type)},
                    ),
                    timeout=5.0,
                )
                if resp.status_code == 200:
                    data = resp.json()
                    raw_text = str(data.get("text") or "").strip()
                    segments = list(data.get("segments") or [])
                    if segments:
                        avg_no_speech = sum(
                            float(seg.get("no_speech_prob", 0.0)) for seg in segments
                        ) / len(segments)
                        min_no_speech = min(
                            float(seg.get("no_speech_prob", 0.0)) for seg in segments
                        )
                        if min_no_speech > 0.78 or (
                            raw_text.lower() in _SILENCE_PHRASES and avg_no_speech > 0.45
                        ):
                            return ("", "en", stt_model)
                    lang_raw = str(data.get("language") or "en").strip().lower()
                    lang = "bn" if ("bn" in lang_raw or "bengali" in lang_raw) else "en"
                    return (raw_text, lang, stt_model)

                self._cooldown_until[stt_model] = time.monotonic() + 120.0
                logger.warning(
                    "Groq STT returned %s; falling back to Gemini STT.", resp.status_code
                )
            except Exception as exc:
                self._cooldown_until[stt_model] = time.monotonic() + 120.0
                logger.warning("Groq STT failed (%s); falling back to Gemini STT.", exc)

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
        def _invoke_stt(
            client: genai.Client, model: str
        ) -> Awaitable[types.GenerateContentResponse]:
            config = types.GenerateContentConfig(
                response_mime_type="application/json",
                temperature=0.0,
                thinking_config=types.ThinkingConfig(
                    thinking_level=_resolve_thinking_level(model, "minimal")
                ),
                automatic_function_calling=types.AutomaticFunctionCallingConfig(disable=True),
            )
            return client.aio.models.generate_content(
                model=model,
                contents=contents,
                config=config,
            )

        response, model_used = await self._call_with_fallback(_invoke_stt, timeout_seconds=4.5)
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
