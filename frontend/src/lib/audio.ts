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

export interface VadCaptureCallbacks {
  continuousStandby?: boolean;
  onSpeechStart?: () => void;
  onSpeechCaptured: (blob: Blob, filename?: string) => void;
  onNoSpeech: () => void;
  onError: (message: string) => void;
}

/**
 * Lightweight AnalyserNode VAD + MediaRecorder WebM/Opus capture (~1.0s silence cutoff).
 * Preserves first syllables cleanly via idle rolling recorder resets without ScriptProcessorNode.
 */
export class VadVoiceRecorder {
  private stream: MediaStream | null = null;
  private sourceNode: MediaStreamAudioSourceNode | null = null;
  private analyser: AnalyserNode | null = null;
  private monitorTimer: ReturnType<typeof setInterval> | null = null;
  private recorder: MediaRecorder | null = null;
  private recordedChunks: Blob[] = [];
  private recorderMime = "audio/webm";
  private recorderStartedAt = 0;
  private discardOnStop = false;

  private active = false;
  private finalized = false;
  private speechStarted = false;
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

  private spawnRecorder(stream: MediaStream): void {
    if (typeof MediaRecorder === "undefined") {
      throw new Error("MediaRecorder is not supported in this browser.");
    }
    const recChunks: Blob[] = [];
    this.recordedChunks = recChunks;
    this.discardOnStop = false;
    const mime = selectRecorderMimeType();
    this.recorderMime = mime;
    const options: MediaRecorderOptions = mime ? { mimeType: mime, audioBitsPerSecond: 24000 } : {};
    const rec = new MediaRecorder(stream, options);
    rec.ondataavailable = (ev) => {
      if (ev.data && ev.data.size > 0) {
        recChunks.push(ev.data);
      }
    };
    rec.start(200);
    this.recorder = rec;
    this.recorderStartedAt = performance.now();
  }

  private rotateIdleRecorder(stream: MediaStream): void {
    const old = this.recorder;
    this.recorder = null;
    if (old && old.state !== "inactive") {
      this.discardOnStop = true;
      try {
        old.ondataavailable = null;
        old.onstop = null;
        old.stop();
      } catch {
        // ignore
      }
    }
    this.spawnRecorder(stream);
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
    this.callbacks = callbacks;
    this.active = true;
    this.finalized = false;
    this.speechStarted = false;

    const source = ctx.createMediaStreamSource(stream);
    const analyser = ctx.createAnalyser();
    analyser.fftSize = 256;
    analyser.smoothingTimeConstant = 0.72;
    source.connect(analyser);

    this.sourceNode = source;
    this.analyser = analyser;

    try {
      this.spawnRecorder(stream);
    } catch (err) {
      this.cleanup(false);
      throw err;
    }

    const continuousStandby = Boolean(callbacks.continuousStandby);
    const startedAt = performance.now();
    const timeBuf = new Float32Array(analyser.fftSize);
    const calibrationSamples: number[] = [];
    let frameIndex = 0;
    let noiseFloor = 0.0055;
    let consecutiveSpeechFrames = 0;
    let speechStartedAt = 0;
    let silenceSince: number | null = null;

    const SILENCE_HOLD_MS = 1000;
    const NO_SPEECH_TIMEOUT_MS = 4800;
    const MAX_CAPTURE_MS = 14000;
    const MIN_SPEECH_MS = 220;
    const IDLE_ROTATE_MS = 3200;

    this.monitorTimer = setInterval(() => {
      if (!this.active || this.finalized || !this.analyser || !this.stream) return;

      this.analyser.getFloatTimeDomainData(timeBuf);
      let sumSq = 0;
      for (let i = 0; i < timeBuf.length; i += 1) {
        const s = timeBuf[i] ?? 0;
        sumSq += s * s;
      }
      const rms = Math.sqrt(sumSq / Math.max(1, timeBuf.length));
      const now = performance.now();
      frameIndex += 1;

      if (!this.speechStarted && frameIndex > 2 && calibrationSamples.length < 6) {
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
        if (rms >= speechThreshold) {
          consecutiveSpeechFrames += 1;
          const requiredFrames = continuousStandby ? 2 : 1;
          if (consecutiveSpeechFrames >= requiredFrames) {
            this.speechStarted = true;
            speechStartedAt = now;
            silenceSince = null;
            if (continuousStandby) {
              callbacks.onSpeechStart?.();
            }
          }
        } else {
          consecutiveSpeechFrames = 0;
          if (!continuousStandby && now - startedAt >= NO_SPEECH_TIMEOUT_MS) {
            this.finishCapture(false);
            return;
          }
          if (continuousStandby && now - this.recorderStartedAt >= IDLE_ROTATE_MS) {
            this.rotateIdleRecorder(this.stream);
          }
        }
        return;
      }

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
    }, 45);
  }

  public async stopEarly(): Promise<Blob | null> {
    if (!this.active || this.finalized) {
      this.cleanup(false);
      return null;
    }
    this.finalized = true;
    this.active = false;
    const rec = this.recorder;
    const mime = this.recorderMime;
    const existing = [...this.recordedChunks];

    if (!rec || rec.state === "inactive") {
      this.cleanup(false);
      if (existing.length === 0) return null;
      const blob = new Blob(existing, { type: mime });
      return blob.size >= 1400 ? blob : null;
    }

    const stoppedBlob = await new Promise<Blob | null>((resolve) => {
      rec.onstop = () => {
        const finalChunks = [...existing];
        if (finalChunks.length === 0) {
          resolve(null);
          return;
        }
        const blob = new Blob(finalChunks, { type: mime });
        resolve(blob.size >= 1400 ? blob : null);
      };
      try {
        rec.stop();
      } catch {
        resolve(null);
      }
    });
    this.cleanup(false);
    return stoppedBlob;
  }

  public abort(releaseHardware = true): void {
    this.finalized = true;
    this.active = false;
    this.discardOnStop = true;
    this.cleanup(releaseHardware);
  }

  private finishCapture(hadSpeech: boolean): void {
    if (this.finalized) return;
    this.finalized = true;
    this.active = false;
    const cb = this.callbacks;
    const rec = this.recorder;
    const mime = this.recorderMime;

    if (!hadSpeech) {
      this.discardOnStop = true;
      this.cleanup(false);
      cb?.onNoSpeech();
      return;
    }

    const chunks = this.recordedChunks;
    if (!rec || rec.state === "inactive") {
      const captured = [...chunks];
      this.cleanup(false);
      if (!cb) return;
      const blob = new Blob(captured, { type: mime });
      if (blob.size < 1400) {
        cb.onNoSpeech();
      } else {
        const ext = mime.includes("mp4") ? "command.m4a" : mime.includes("ogg") ? "command.ogg" : "command.webm";
        cb.onSpeechCaptured(blob, ext);
      }
      return;
    }

    this.recorder = null;
    rec.onstop = () => {
      const captured = [...chunks];
      const wasDiscarded = this.discardOnStop;
      this.cleanup(false);
      if (!cb) return;
      if (wasDiscarded || captured.length === 0) {
        cb.onNoSpeech();
        return;
      }
      const blob = new Blob(captured, { type: mime });
      if (blob.size < 1400) {
        cb.onNoSpeech();
        return;
      }
      const ext = mime.includes("mp4") ? "command.m4a" : mime.includes("ogg") ? "command.ogg" : "command.webm";
      cb.onSpeechCaptured(blob, ext);
    };
    try {
      rec.stop();
    } catch {
      this.cleanup(false);
      cb?.onNoSpeech();
    }
  }

  private cleanup(releaseHardware: boolean): void {
    this.callbacks = null;
    this.speechStarted = false;
    if (this.monitorTimer) {
      clearInterval(this.monitorTimer);
      this.monitorTimer = null;
    }
    if (this.recorder) {
      const rec = this.recorder;
      this.recorder = null;
      if (rec.state !== "inactive") {
        try {
          rec.ondataavailable = null;
          rec.onstop = null;
          rec.stop();
        } catch {
          // ignore
        }
      }
    }
    this.recordedChunks = [];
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
        analyser.smoothingTimeConstant = 0.78;

        source.connect(analyser);
        analyser.connect(ctx.destination);

        this.sourceNode = source;
        this.analyser = analyser;

        source.onended = () => {
          const cb = this.onEndedCb;
          this.stop();
          cb?.();
        };
        source.start(0);
        return;
      } catch {
        // Fall through to HTMLAudioElement playback
      }
    }

    const url = URL.createObjectURL(blob);
    this.objectUrl = url;
    const audio = new Audio(url);
    this.fallbackAudio = audio;
    audio.onended = () => {
      const cb = this.onEndedCb;
      this.stop();
      cb?.();
    };
    audio.onerror = () => {
      const cb = this.onEndedCb;
      this.stop();
      cb?.();
    };
    await audio.play();
  }

  public stop(): void {
    this.onEndedCb = null;
    if (this.sourceNode) {
      try {
        this.sourceNode.onended = null;
        this.sourceNode.stop();
        this.sourceNode.disconnect();
      } catch {
        // ignore
      }
      this.sourceNode = null;
    }
    this.analyser = null;
    if (this.fallbackAudio) {
      try {
        this.fallbackAudio.pause();
        this.fallbackAudio.onended = null;
        this.fallbackAudio.onerror = null;
      } catch {
        // ignore
      }
      this.fallbackAudio = null;
    }
    if (this.objectUrl) {
      URL.revokeObjectURL(this.objectUrl);
      this.objectUrl = null;
    }
  }
}
