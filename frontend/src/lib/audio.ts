const PREFERRED_MIME_TYPES = [
  "audio/webm;codecs=opus",
  "audio/webm",
  "audio/mp4",
  "audio/ogg;codecs=opus",
];

let sharedAudioContext: AudioContext | null = null;

export function getOrCreateAudioContext(): AudioContext | null {
  if (typeof window === "undefined") {
    return null;
  }
  const Ctor =
    window.AudioContext ||
    (window as Window & { webkitAudioContext?: typeof AudioContext }).webkitAudioContext;
  if (!Ctor) {
    return null;
  }
  if (!sharedAudioContext || sharedAudioContext.state === "closed") {
    sharedAudioContext = new Ctor();
  }
  return sharedAudioContext;
}

export async function unlockAudioContext(): Promise<AudioContext | null> {
  const ctx = getOrCreateAudioContext();
  if (!ctx) {
    return null;
  }
  if (ctx.state === "suspended") {
    try {
      await ctx.resume();
    } catch {
      // Ignore if invoked outside gesture; later gesture will resume
    }
  }
  return ctx;
}

export async function playSciFiChime(
  variant: "wake" | "ready" | "approve" = "wake"
): Promise<void> {
  const ctx = await unlockAudioContext();
  if (!ctx || ctx.state !== "running") return;

  const now = ctx.currentTime;
  const playTone = (freq: number, startOffset: number, duration: number, peakGain: number) => {
    const osc = ctx.createOscillator();
    const gain = ctx.createGain();
    osc.type = "sine";
    osc.frequency.setValueAtTime(freq, now + startOffset);
    gain.gain.setValueAtTime(0.0001, now + startOffset);
    gain.gain.exponentialRampToValueAtTime(peakGain, now + startOffset + 0.015);
    gain.gain.exponentialRampToValueAtTime(0.0001, now + startOffset + duration);
    osc.connect(gain);
    gain.connect(ctx.destination);
    osc.start(now + startOffset);
    osc.stop(now + startOffset + duration + 0.02);
  };

  if (variant === "wake") {
    playTone(587.33, 0.0, 0.11, 0.08);
    playTone(880.0, 0.07, 0.16, 0.09);
  } else if (variant === "approve") {
    playTone(523.25, 0.0, 0.1, 0.07);
    playTone(659.25, 0.06, 0.1, 0.07);
    playTone(1046.5, 0.12, 0.18, 0.08);
  } else {
    playTone(698.46, 0.0, 0.1, 0.05);
  }
}

export function selectRecorderMimeType(): string {
  if (typeof MediaRecorder === "undefined") {
    return "audio/webm";
  }
  for (const mime of PREFERRED_MIME_TYPES) {
    if (MediaRecorder.isTypeSupported(mime)) {
      return mime;
    }
  }
  return "audio/webm";
}

function downsampleTo16k(input: Float32Array, sourceRate: number): Int16Array {
  const targetRate = 16000;
  if (sourceRate <= targetRate) {
    const out = new Int16Array(input.length);
    for (let i = 0; i < input.length; i += 1) {
      const clamped = Math.max(-1, Math.min(1, input[i] ?? 0));
      out[i] = clamped < 0 ? clamped * 0x8000 : clamped * 0x7fff;
    }
    return out;
  }

  const ratio = sourceRate / targetRate;
  const newLen = Math.max(1, Math.round(input.length / ratio));
  const out = new Int16Array(newLen);
  let offsetResult = 0;
  let offsetBuffer = 0;

  while (offsetResult < newLen) {
    const nextOffsetBuffer = Math.min(input.length, Math.round((offsetResult + 1) * ratio));
    let accum = 0;
    let count = 0;
    for (let i = offsetBuffer; i < nextOffsetBuffer; i += 1) {
      accum += input[i] ?? 0;
      count += 1;
    }
    const sample = count > 0 ? accum / count : 0;
    const clamped = Math.max(-1, Math.min(1, sample));
    out[offsetResult] = clamped < 0 ? clamped * 0x8000 : clamped * 0x7fff;
    offsetResult += 1;
    offsetBuffer = nextOffsetBuffer;
  }
  return out;
}

function encodeInt16Wav(chunks: Int16Array[], sampleRate = 16000): Blob {
  let totalSamples = 0;
  let peak = 0;
  for (const c of chunks) {
    totalSamples += c.length;
    for (let i = 0; i < c.length; i += 1) {
      const absVal = Math.abs(c[i] ?? 0);
      if (absVal > peak) peak = absVal;
    }
  }

  // Boost quiet laptop microphones smoothly without clipping so STT catches every word clearly
  const gain = peak > 300 && peak < 14000 ? Math.min(4.5, 22000 / peak) : 1;

  const dataByteLen = totalSamples * 2;
  const buffer = new ArrayBuffer(44 + dataByteLen);
  const view = new DataView(buffer);

  const writeStr = (offset: number, str: string) => {
    for (let i = 0; i < str.length; i += 1) {
      view.setUint8(offset + i, str.charCodeAt(i));
    }
  };

  writeStr(0, "RIFF");
  view.setUint32(4, 36 + dataByteLen, true);
  writeStr(8, "WAVE");
  writeStr(12, "fmt ");
  view.setUint32(16, 16, true); // PCM chunk size
  view.setUint16(20, 1, true); // PCM format
  view.setUint16(22, 1, true); // Mono
  view.setUint32(24, sampleRate, true);
  view.setUint32(28, sampleRate * 2, true); // Byte rate
  view.setUint16(32, 2, true); // Block align
  view.setUint16(34, 16, true); // Bits per sample
  writeStr(36, "data");
  view.setUint32(40, dataByteLen, true);

  let offset = 44;
  for (const chunk of chunks) {
    for (let i = 0; i < chunk.length; i += 1) {
      const raw = chunk[i] ?? 0;
      const sample =
        gain === 1 ? raw : Math.max(-32768, Math.min(32767, Math.round(raw * gain)));
      view.setInt16(offset, sample, true);
      offset += 2;
    }
  }

  return new Blob([buffer], { type: "audio/wav" });
}

export interface VadCaptureCallbacks {
  continuousStandby?: boolean;
  onSpeechStart?: () => void;
  onSpeechCaptured: (blob: Blob, filename?: string) => void;
  onNoSpeech: () => void;
  onError: (message: string) => void;
}

/**
 * Adaptive Always-Listening VAD recorder with 700ms pre-roll PCM ring buffer.
 * Works identically on Microsoft Edge, Chrome, and Android without clipping first syllables.
 */
export class VadVoiceRecorder {
  private stream: MediaStream | null = null;
  private sourceNode: MediaStreamAudioSourceNode | null = null;
  private analyser: AnalyserNode | null = null;
  private processorNode: ScriptProcessorNode | null = null;
  private zeroGainNode: GainNode | null = null;
  private active = false;
  private finalized = false;

  private capturedChunks: Int16Array[] = [];
  private speechStarted = false;
  private sampleRate = 16000;
  private callbacks: VadCaptureCallbacks | null = null;

  public getAnalyser(): AnalyserNode | null {
    return this.analyser;
  }

  public isActive(): boolean {
    return this.active;
  }

  public hasLiveStream(): boolean {
    return Boolean(
      this.stream && this.stream.getAudioTracks().some((t) => t.readyState === "live")
    );
  }

  public async start(callbacks: VadCaptureCallbacks): Promise<void> {
    this.abort(false);
    if (typeof navigator === "undefined" || !navigator.mediaDevices?.getUserMedia) {
      throw new Error("Microphone recording is not supported in this browser.");
    }

    let stream = this.stream;
    const streamAlive = Boolean(
      stream && stream.getAudioTracks().some((t) => t.readyState === "live")
    );
    if (!streamAlive || !stream) {
      stream = await navigator.mediaDevices.getUserMedia({
        audio: {
          echoCancellation: true,
          noiseSuppression: true,
          autoGainControl: true,
        },
      });
    } else {
      for (const t of stream.getAudioTracks()) {
        t.enabled = true;
      }
    }

    const ctx = await unlockAudioContext();
    if (!ctx) {
      for (const t of stream.getTracks()) t.stop();
      this.stream = null;
      throw new Error("Web Audio API is unavailable in this browser.");
    }

    this.stream = stream;
    this.sampleRate = ctx.sampleRate || 48000;
    this.callbacks = callbacks;
    this.active = true;
    this.finalized = false;
    this.speechStarted = false;
    this.capturedChunks = [];

    const source = ctx.createMediaStreamSource(stream);
    const analyser = ctx.createAnalyser();
    analyser.fftSize = 128;
    analyser.smoothingTimeConstant = 0.78;

    const processor = ctx.createScriptProcessor(2048, 1, 1);
    const zeroGain = ctx.createGain();
    zeroGain.gain.value = 0;

    source.connect(analyser);
    source.connect(processor);
    processor.connect(zeroGain);
    zeroGain.connect(ctx.destination);

    this.sourceNode = source;
    this.analyser = analyser;
    this.processorNode = processor;
    this.zeroGainNode = zeroGain;

    const continuousStandby = Boolean(callbacks.continuousStandby);
    const startedAt = performance.now();
    const preRollMaxChunks = Math.max(4, Math.ceil((0.65 * this.sampleRate) / 2048));
    const preRollChunks: Int16Array[] = [];
    const calibrationSamples: number[] = [];
    let frameIndex = 0;
    let noiseFloor = 0.0055;
    let consecutiveSpeechFrames = 0;
    let speechStartedAt = 0;
    let silenceSince: number | null = null;

    const SILENCE_HOLD_MS = 680;
    const NO_SPEECH_TIMEOUT_MS = 4500;
    const MAX_CAPTURE_MS = 14000;
    const MIN_SPEECH_MS = 200;

    processor.onaudioprocess = (event) => {
      if (!this.active || this.finalized) return;

      const input = event.inputBuffer.getChannelData(0);
      let sumSq = 0;
      for (let i = 0; i < input.length; i += 1) {
        const s = input[i] ?? 0;
        sumSq += s * s;
      }
      const rms = Math.sqrt(sumSq / Math.max(1, input.length));
      const now = performance.now();
      const pcm16 = downsampleTo16k(input, this.sampleRate);
      frameIndex += 1;

      // Skip initial AGC click frames (1-3), then calibrate gently across frames 4-9
      if (!this.speechStarted && frameIndex > 3 && calibrationSamples.length < 6) {
        calibrationSamples.push(rms);
        if (calibrationSamples.length === 6) {
          const sorted = [...calibrationSamples].sort((a, b) => a - b);
          const median = sorted[3] ?? 0.0055;
          noiseFloor = Math.max(0.0035, Math.min(0.015, median));
        }
      }

      const speechThreshold = Math.max(0.0085, noiseFloor * 1.9);
      const silenceThreshold = Math.max(0.0055, noiseFloor * 1.35);

      if (!this.speechStarted) {
        preRollChunks.push(pcm16);
        if (preRollChunks.length > preRollMaxChunks) {
          preRollChunks.shift();
        }

        if (rms >= speechThreshold) {
          consecutiveSpeechFrames += 1;
          const requiredFrames = continuousStandby ? 2 : 1;
          if (consecutiveSpeechFrames >= requiredFrames) {
            this.speechStarted = true;
            speechStartedAt = now;
            silenceSince = null;
            this.capturedChunks = [...preRollChunks];
            if (continuousStandby) {
              callbacks.onSpeechStart?.();
            }
          }
        } else {
          consecutiveSpeechFrames = 0;
          if (!continuousStandby && now - startedAt >= NO_SPEECH_TIMEOUT_MS) {
            this.finishCapture(false);
          }
        }
        return;
      }

      this.capturedChunks.push(pcm16);

      if (now - speechStartedAt >= MAX_CAPTURE_MS) {
        this.finishCapture(true);
        return;
      }

      if (rms < silenceThreshold) {
        if (silenceSince === null) {
          silenceSince = now;
        } else if (now - silenceSince >= SILENCE_HOLD_MS) {
          const validLen = now - speechStartedAt >= MIN_SPEECH_MS;
          this.finishCapture(validLen);
        }
      } else {
        silenceSince = null;
      }
    };
  }

  public async stopEarly(): Promise<Blob | null> {
    if (!this.active || this.finalized) {
      this.cleanup(false);
      return null;
    }
    this.finalized = true;
    this.active = false;
    const wav =
      this.capturedChunks.length > 0 ? encodeInt16Wav(this.capturedChunks, 16000) : null;
    this.cleanup(false);
    return wav && wav.size > 256 ? wav : null;
  }

  public abort(releaseHardware = true): void {
    this.finalized = true;
    this.active = false;
    this.cleanup(releaseHardware);
  }

  private finishCapture(hadSpeech: boolean): void {
    if (this.finalized) return;
    this.finalized = true;
    this.active = false;
    const cb = this.callbacks;
    const chunks = this.capturedChunks;
    this.cleanup(false);

    if (!cb) return;
    if (!hadSpeech || chunks.length === 0) {
      cb.onNoSpeech();
      return;
    }
    const wavBlob = encodeInt16Wav(chunks, 16000);
    if (wavBlob.size < 1024) {
      cb.onNoSpeech();
      return;
    }
    cb.onSpeechCaptured(wavBlob, "command.wav");
  }

  private cleanup(releaseHardware: boolean): void {
    this.callbacks = null;
    this.capturedChunks = [];
    this.speechStarted = false;
    if (this.processorNode) {
      try {
        this.processorNode.onaudioprocess = null;
        this.processorNode.disconnect();
      } catch {
        // ignore
      }
      this.processorNode = null;
    }
    if (this.zeroGainNode) {
      try {
        this.zeroGainNode.disconnect();
      } catch {
        // ignore
      }
      this.zeroGainNode = null;
    }
    if (this.sourceNode) {
      try {
        this.sourceNode.disconnect();
      } catch {
        // ignore
      }
      this.sourceNode = null;
    }
    this.analyser = null;
    if (this.stream) {
      for (const track of this.stream.getTracks()) {
        if (releaseHardware) {
          track.stop();
        } else {
          // Mute microphone hardware track while speaking/thinking to stop echo without re-init delay
          track.enabled = false;
        }
      }
      if (releaseHardware) {
        this.stream = null;
      }
    }
  }
}

export class AudioPlaybackController {
  private sourceNode: AudioBufferSourceNode | null = null;
  private analyser: AnalyserNode | null = null;
  private fallbackAudio: HTMLAudioElement | null = null;
  private objectUrl: string | null = null;
  private onEndedCb: (() => void) | null = null;

  public getAnalyser(): AnalyserNode | null {
    return this.analyser;
  }

  public async playBlob(blob: Blob, onEnded?: () => void): Promise<void> {
    this.stop();
    this.onEndedCb = onEnded ?? null;

    const ctx = await unlockAudioContext();
    if (ctx && ctx.state === "running") {
      try {
        const arrayBuf = await blob.arrayBuffer();
        const audioBuffer = await ctx.decodeAudioData(arrayBuf.slice(0));
        const source = ctx.createBufferSource();
        source.buffer = audioBuffer;

        const analyser = ctx.createAnalyser();
        analyser.fftSize = 128;
        analyser.smoothingTimeConstant = 0.76;

        source.connect(analyser);
        analyser.connect(ctx.destination);

        this.sourceNode = source;
        this.analyser = analyser;

        source.onended = () => {
          const cb = this.onEndedCb;
          this.cleanupWebAudio();
          cb?.();
        };

        source.start(0);
        return;
      } catch {
        this.cleanupWebAudio();
        // Fall through to HTMLAudioElement fallback
      }
    }

    const url = URL.createObjectURL(blob);
    const audio = new Audio(url);
    this.objectUrl = url;
    this.fallbackAudio = audio;

    audio.onended = () => {
      const cb = this.onEndedCb;
      this.cleanupFallback();
      cb?.();
    };
    audio.onerror = () => {
      const cb = this.onEndedCb;
      this.cleanupFallback();
      cb?.();
    };

    await audio.play();
  }

  public stop(): void {
    this.onEndedCb = null;
    this.cleanupWebAudio();
    this.cleanupFallback();
  }

  private cleanupWebAudio(): void {
    if (this.sourceNode) {
      try {
        this.sourceNode.onended = null;
        this.sourceNode.stop();
        this.sourceNode.disconnect();
      } catch {
        // Ignore if already stopped
      }
      this.sourceNode = null;
    }
    if (this.analyser) {
      try {
        this.analyser.disconnect();
      } catch {
        // ignore
      }
      this.analyser = null;
    }
  }

  private cleanupFallback(): void {
    if (this.fallbackAudio) {
      this.fallbackAudio.pause();
      this.fallbackAudio.currentTime = 0;
      this.fallbackAudio = null;
    }
    if (this.objectUrl) {
      URL.revokeObjectURL(this.objectUrl);
      this.objectUrl = null;
    }
  }
}
