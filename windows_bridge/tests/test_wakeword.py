"""Unit tests for offline openWakeWord decision engine & VAD WAV capture (hardware-free)."""

import io
import struct
import wave

from windows_bridge.wakeword import CHUNK_SAMPLES, WakeWordDecisionEngine, encode_pcm16_wav


class _FakeInt16Array:
    """Minimal array-like PCM16 buffer compatible with numpy-free test fallback if needed."""

    def __init__(self, value: int, length: int = CHUNK_SAMPLES) -> None:
        self._data = struct.pack(f"<{length}h", *([value] * length))

    def tobytes(self) -> bytes:
        return self._data


def test_encode_pcm16_wav_produces_valid_wav_header() -> None:
    samples = _FakeInt16Array(500, 1600)
    wav_bytes = encode_pcm16_wav(samples)
    with wave.open(io.BytesIO(wav_bytes), "rb") as wf:
        assert wf.getnchannels() == 1
        assert wf.getsampwidth() == 2
        assert wf.getframerate() == 16000
        assert wf.getnframes() == 1600


def test_wakeword_trigger_cooldown_and_vad_cutoff() -> None:
    pytest = __import__("pytest")
    np = pytest.importorskip("numpy")

    engine = WakeWordDecisionEngine(
        model_key="hey_jarvis",
        threshold=0.55,
        cooldown_seconds=3.0,
        max_capture_seconds=2.0,
        silence_seconds=0.25,
        vad_rms_threshold=0.02,
    )
    silent = np.zeros(CHUNK_SAMPLES, dtype=np.int16)
    speech = np.full(CHUNK_SAMPLES, 4000, dtype=np.int16)

    # Below threshold -> does not trigger
    trig, wav = engine.process_frame(frame=silent, predictions={"hey_jarvis": 0.2}, now=10.0)
    assert trig is False
    assert wav is None

    # Above threshold -> triggers capture
    trig, wav = engine.process_frame(frame=silent, predictions={"hey_jarvis": 0.82}, now=11.0)
    assert trig is True
    assert wav is None
    assert engine.is_capturing is True

    # Feed speech frames, then silence frames -> finalizes WAV early via VAD
    _, wav1 = engine.process_frame(frame=speech, predictions=None, now=11.1)
    assert wav1 is None
    _, wav2 = engine.process_frame(frame=speech, predictions=None, now=11.2)
    assert wav2 is None

    final_wav = None
    for i in range(6):
        _, candidate = engine.process_frame(frame=silent, predictions=None, now=11.3 + i * 0.08)
        if candidate is not None:
            final_wav = candidate
            break

    assert final_wav is not None
    assert engine.is_capturing is False
    assert final_wav.startswith(b"RIFF")

    # Inside cooldown window (3.0s) -> ignores immediate re-trigger
    trig_cooldown, _ = engine.process_frame(
        frame=silent, predictions={"hey_jarvis": 0.9}, now=12.0
    )
    assert trig_cooldown is False
