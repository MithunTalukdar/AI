"""Optional local offline 'Hey Jarvis' wake-word listener using openWakeWord + sounddevice."""

import asyncio
import io
import logging
import time
import wave
from collections.abc import Awaitable, Callable
from typing import Any

logger = logging.getLogger(__name__)

SAMPLE_RATE = 16_000
CHUNK_SAMPLES = 1_280  # ~80ms frames expected by openWakeWord


def encode_pcm16_wav(samples: Any, sample_rate: int = SAMPLE_RATE) -> bytes:
    """Encode a 1-D int16 numpy array (or bytes-like buffer) into a WAV payload."""
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes(samples.tobytes() if hasattr(samples, "tobytes") else bytes(samples))
    return buf.getvalue()


def compute_rms_int16(frame: Any) -> float:
    """Compute normalized RMS amplitude (0.0 .. 1.0) for an int16 audio frame."""
    import numpy as np

    arr = np.asarray(frame, dtype=np.float32)
    if arr.size == 0:
        return 0.0
    return float(np.sqrt(np.mean(np.square(arr))) / 32768.0)


class WakeWordDecisionEngine:
    """Stateful threshold + cooldown + VAD speech-capture state machine (hardware-free)."""

    def __init__(
        self,
        *,
        model_key: str = "hey_jarvis",
        threshold: float = 0.55,
        cooldown_seconds: float = 3.0,
        max_capture_seconds: float = 8.0,
        silence_seconds: float = 1.2,
        vad_rms_threshold: float = 0.012,
    ) -> None:
        self.model_key = model_key
        self.threshold = threshold
        self.cooldown_seconds = cooldown_seconds
        self.max_capture_frames = max(1, int((max_capture_seconds * SAMPLE_RATE) / CHUNK_SAMPLES))
        self.silence_frames_limit = max(1, int((silence_seconds * SAMPLE_RATE) / CHUNK_SAMPLES))
        self.vad_rms_threshold = vad_rms_threshold

        self._last_trigger_ts: float = 0.0
        self._capturing: bool = False
        self._captured_frames: list[Any] = []
        self._silent_frames: int = 0
        self._heard_speech: bool = False

    @property
    def is_capturing(self) -> bool:
        return self._capturing

    def process_frame(
        self,
        *,
        frame: Any,
        predictions: dict[str, float] | None,
        now: float | None = None,
    ) -> tuple[bool, bytes | None]:
        """Advance wake-word / speech-capture state with a single 80ms PCM frame.

        Returns (triggered_now, finalized_wav_bytes_or_none).
        """
        current_ts = now if now is not None else time.monotonic()

        if self._capturing:
            self._captured_frames.append(frame)
            rms = compute_rms_int16(frame)
            if rms >= self.vad_rms_threshold:
                self._heard_speech = True
                self._silent_frames = 0
            else:
                self._silent_frames += 1

            reached_max = len(self._captured_frames) >= self.max_capture_frames
            ended_on_silence = (
                self._heard_speech and self._silent_frames >= self.silence_frames_limit
            )
            if reached_max or ended_on_silence:
                import numpy as np

                joined = np.concatenate(self._captured_frames)
                wav_bytes = encode_pcm16_wav(joined)
                self._reset_capture()
                self._last_trigger_ts = current_ts
                return False, wav_bytes
            return False, None

        if not predictions:
            return False, None

        if (current_ts - self._last_trigger_ts) < self.cooldown_seconds:
            return False, None

        score = 0.0
        for name, val in predictions.items():
            if self.model_key in name.lower():
                score = max(score, float(val))

        if score >= self.threshold:
            self._capturing = True
            self._captured_frames = []
            self._silent_frames = 0
            self._heard_speech = False
            self._last_trigger_ts = current_ts
            return True, None

        return False, None

    def _reset_capture(self) -> None:
        self._capturing = False
        self._captured_frames = []
        self._silent_frames = 0
        self._heard_speech = False


class LocalWakeWordListener:
    """Runs offline openWakeWord ('Hey Jarvis') on a background thread and emits WAV bytes."""

    def __init__(
        self,
        *,
        model_name: str = "hey_jarvis",
        threshold: float = 0.55,
        cooldown_seconds: float = 3.0,
        max_capture_seconds: float = 8.0,
        silence_seconds: float = 1.2,
        on_voice_captured: Callable[[bytes], Awaitable[None]],
    ) -> None:
        self._model_name = model_name
        self._on_voice_captured = on_voice_captured
        self._engine = WakeWordDecisionEngine(
            model_key=model_name,
            threshold=threshold,
            cooldown_seconds=cooldown_seconds,
            max_capture_seconds=max_capture_seconds,
            silence_seconds=silence_seconds,
        )

    async def run(self, stop_event: asyncio.Event) -> None:
        """Listen continuously until stop_event is set; fails loudly with helpful instructions."""
        try:
            import numpy as np
            import openwakeword
            import sounddevice as sd
            from openwakeword.model import Model
        except ImportError as exc:
            raise RuntimeError(
                "Wake-word dependencies are missing. Install optional wakeword packages "
                "using the instructions in windows_bridge/README.md "
                "(onnxruntime, sounddevice, numpy, and `pip install --no-deps openwakeword`)."
            ) from exc

        logger.info("Preparing openWakeWord model '%s' (ONNX)...", self._model_name)
        await asyncio.to_thread(openwakeword.utils.download_models, [self._model_name])
        oww_model = await asyncio.to_thread(
            lambda: Model(wakeword_models=[self._model_name], inference_framework="onnx")
        )

        loop = asyncio.get_running_loop()
        audio_queue: asyncio.Queue[Any] = asyncio.Queue(maxsize=64)

        def _audio_callback(indata: Any, frames: int, time_info: Any, status: Any) -> None:
            if status:
                logger.debug("Audio input status: %s", status)
            arr = np.frombuffer(indata, dtype=np.int16).copy()
            loop.call_soon_threadsafe(self._enqueue_safe, audio_queue, arr)

        logger.info("Offline wake-word listener active. Say 'Hey Jarvis' to capture a command.")
        with sd.InputStream(
            samplerate=SAMPLE_RATE,
            blocksize=CHUNK_SAMPLES,
            channels=1,
            dtype="int16",
            callback=_audio_callback,
        ):
            while not stop_event.is_set():
                try:
                    frame = await asyncio.wait_for(audio_queue.get(), timeout=0.4)
                except TimeoutError:
                    continue

                preds = (
                    None
                    if self._engine.is_capturing
                    else await asyncio.to_thread(oww_model.predict, frame)
                )
                triggered, wav_bytes = self._engine.process_frame(
                    frame=frame,
                    predictions=preds,
                )
                if triggered:
                    logger.info(
                        "Wake word '%s' detected! Listening for command...",
                        self._model_name,
                    )
                    self._play_chime()
                if wav_bytes is not None:
                    logger.info(
                        "Captured %d bytes of command audio; sending to Jarvis...",
                        len(wav_bytes),
                    )
                    await self._on_voice_captured(wav_bytes)

    @staticmethod
    def _enqueue_safe(q: asyncio.Queue[Any], item: Any) -> None:
        if q.full():
            try:
                q.get_nowait()
            except asyncio.QueueEmpty:
                pass
        q.put_nowait(item)

    @staticmethod
    def _play_chime() -> None:
        try:
            import winsound

            winsound.Beep(880, 110)
        except Exception:
            pass
