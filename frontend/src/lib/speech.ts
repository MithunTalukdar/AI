interface SpeechRecognitionAlternativeLike {
  transcript: string;
  confidence: number;
}

interface SpeechRecognitionResultLike {
  isFinal: boolean;
  length: number;
  [index: number]: SpeechRecognitionAlternativeLike | undefined;
}

interface SpeechRecognitionEventLike extends Event {
  resultIndex: number;
  results: {
    length: number;
    [index: number]: SpeechRecognitionResultLike | undefined;
  };
}

interface SpeechRecognitionErrorEventLike extends Event {
  error: string;
}

interface SpeechRecognitionInstanceLike extends EventTarget {
  continuous: boolean;
  interimResults: boolean;
  lang: string;
  maxAlternatives: number;
  onresult: ((event: SpeechRecognitionEventLike) => void) | null;
  onerror: ((event: SpeechRecognitionErrorEventLike) => void) | null;
  onend: (() => void) | null;
  start(): void;
  stop(): void;
  abort(): void;
}

type SpeechRecognitionCtor = new () => SpeechRecognitionInstanceLike;

function getSpeechRecognitionCtor(): SpeechRecognitionCtor | null {
  if (typeof window === "undefined") {
    return null;
  }
  const win = window as Window & {
    SpeechRecognition?: SpeechRecognitionCtor;
    webkitSpeechRecognition?: SpeechRecognitionCtor;
  };
  return win.SpeechRecognition ?? win.webkitSpeechRecognition ?? null;
}

export function isWebSpeechSupported(): boolean {
  return getSpeechRecognitionCtor() !== null;
}

const WAKE_WORD_RE = /\b(?:hey\s+jarvis|hi\s+jarvis|ok\s+jarvis|jarvis)\b[,.:!?]*/i;

export function extractWakeWordAndCommand(transcript: string): {
  matched: boolean;
  trailingCommand: string;
} {
  const match = WAKE_WORD_RE.exec(transcript);
  if (!match) {
    return { matched: false, trailingCommand: "" };
  }
  const after = transcript.slice(match.index + match[0].length).trim();
  return { matched: true, trailingCommand: after };
}

const APPROVE_RE = /\b(approve|approved|yes|confirm|confirmed|proceed|go ahead|allow|do it)\b/i;
const REJECT_RE = /\b(cancel|reject|rejected|no|deny|denied|abort|stop|don't)\b/i;

export function parseVoiceApprovalIntent(transcript: string): "approve" | "reject" | null {
  const cleaned = transcript.trim();
  if (!cleaned) return null;
  if (REJECT_RE.test(cleaned)) return "reject";
  if (APPROVE_RE.test(cleaned)) return "approve";
  return null;
}

const BARGE_IN_RE = /^(?:hey\s+)?(?:jarvis\s+)?(?:stop|cancel|quiet|be quiet|silence)\b[.!?]*$/i;

export function isBargeInCommand(transcript: string, activeJarvisSpeech: string): boolean {
  const cleaned = transcript.trim().toLowerCase();
  if (!cleaned || cleaned.length > 28) {
    return false;
  }
  if (!BARGE_IN_RE.test(cleaned)) {
    return false;
  }
  // Ignore if the short phrase matches words Jarvis is actively speaking
  const spokenLower = activeJarvisSpeech.toLowerCase();
  if (spokenLower && cleaned.split(/\s+/).length === 1 && spokenLower.includes(cleaned)) {
    return false;
  }
  return true;
}

export interface SpeechSessionOptions {
  lang?: string;
  onTranscript: (transcript: string, isFinal: boolean) => void;
  onFatalError?: (reason: string) => void;
}

export class SpeechListenerSession {
  private recognition: SpeechRecognitionInstanceLike | null = null;
  private shouldRun = false;
  private restartTimer: ReturnType<typeof setTimeout> | null = null;

  public start(options: SpeechSessionOptions): boolean {
    const Ctor = getSpeechRecognitionCtor();
    if (!Ctor) {
      return false;
    }

    this.stop();
    this.shouldRun = true;
    this.spawn(Ctor, options);
    return true;
  }

  public stop(): void {
    this.shouldRun = false;
    if (this.restartTimer) {
      clearTimeout(this.restartTimer);
      this.restartTimer = null;
    }
    if (this.recognition) {
      const rec = this.recognition;
      this.recognition = null;
      rec.onresult = null;
      rec.onerror = null;
      rec.onend = null;
      try {
        rec.abort();
      } catch {
        try {
          rec.stop();
        } catch {
          // ignore
        }
      }
    }
  }

  private spawn(Ctor: SpeechRecognitionCtor, options: SpeechSessionOptions): void {
    if (!this.shouldRun) return;
    const rec = new Ctor();
    rec.continuous = true;
    rec.interimResults = true;
    rec.maxAlternatives = 1;
    rec.lang = options.lang ?? "en-US";

    rec.onresult = (event) => {
      if (!this.shouldRun) return;
      for (let i = event.resultIndex; i < event.results.length; i += 1) {
        const result = event.results[i];
        const alt = result?.[0];
        if (result && alt?.transcript) {
          options.onTranscript(alt.transcript.trim(), result.isFinal);
        }
      }
    };

    rec.onerror = (event) => {
      if (!this.shouldRun) return;
      if (
        event.error === "not-allowed" ||
        event.error === "service-not-allowed" ||
        event.error === "network" ||
        event.error === "language-not-supported"
      ) {
        this.shouldRun = false;
        options.onFatalError?.(`Speech recognition unavailable (${event.error}).`);
      }
    };

    rec.onend = () => {
      if (!this.shouldRun) return;
      this.restartTimer = setTimeout(() => {
        if (this.shouldRun) {
          this.spawn(Ctor, options);
        }
      }, 220);
    };

    this.recognition = rec;
    try {
      rec.start();
    } catch {
      // Handle rapid restart edge cases gracefully
      this.restartTimer = setTimeout(() => {
        if (this.shouldRun) {
          this.spawn(Ctor, options);
        }
      }, 450);
    }
  }
}
