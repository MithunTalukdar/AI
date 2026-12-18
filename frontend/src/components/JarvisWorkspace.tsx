"use client";

import { useCallback, useEffect, useRef, useState, type FormEvent } from "react";
import {
  Activity,
  AlertTriangle,
  Brain,
  History,
  Keyboard,
  Laptop,
  Lock,
  MessageSquare,
  MessageSquarePlus,
  Mic,
  MicOff,
  Minimize2,
  Settings2,
  Trash2,
  User,
  X,
} from "lucide-react";
import { ApiClientError, jarvisApi } from "@/lib/api";
import {
  AudioPlaybackController,
  playSciFiChime,
  unlockAudioContext,
  VadVoiceRecorder,
} from "@/lib/audio";
import {
  getDesktopBridge,
  type DesktopConfig,
  type DesktopUpdateState,
} from "@/lib/desktop";
import {
  ApprovalRequestSchema,
  type AgentActivity,
  type ApprovalRequest,
  type ChatMessage,
  type ChatTurnResponse,
  type GoogleStatus,
  type MemoryItem,
  type SessionSummary,
  type UserProfile,
} from "@/lib/schemas";
import {
  extractWakeWordAndCommand,
  isBargeInCommand,
  isWebSpeechSupported,
  parseVoiceApprovalIntent,
  SpeechListenerSession,
} from "@/lib/speech";
import { JarvisSocketClient } from "@/lib/ws";
import { ActivityApprovalPanel } from "./ActivityApprovalPanel";
import { ApprovalOverlayCard } from "./ApprovalOverlayCard";
import { ConnectedModulesCard } from "./ConnectedModulesCard";
import { JarvisOrb, type OrbState } from "./JarvisOrb";
import { MemoryDrawer } from "./MemoryDrawer";
import { NeuralTranscriptPopup } from "./NeuralTranscriptPopup";
import { SettingsModal } from "./SettingsModal";
import { SystemTelemetryCard } from "./SystemTelemetryCard";

interface JarvisWorkspaceProps {
  token: string;
  initialUser: UserProfile;
  autoStartHandsFree?: boolean;
  onLogout: () => void;
}

const ALWAYS_LISTENING_KEY = "jarvis_always_listening";
const CONTINUOUS_KEY = "jarvis_continuous_mode";
const WAKEWORD_ONLY_KEY = "jarvis_wakeword_only";
const BARGE_IN_KEY = "jarvis_voice_barge_in";
const LAST_SESSION_KEY = "jarvis_last_session_id";

function base64ToBlob(base64: string, contentType: string): Blob {
  const binary = atob(base64);
  const bytes = new Uint8Array(binary.length);
  for (let i = 0; i < binary.length; i += 1) {
    bytes[i] = binary.charCodeAt(i);
  }
  return new Blob([bytes], { type: contentType });
}

function formatUptime(totalSeconds: number): string {
  const hrs = Math.floor(totalSeconds / 3600);
  const mins = Math.floor((totalSeconds % 3600) / 60);
  const secs = totalSeconds % 60;
  if (hrs > 0) return `${hrs}h ${String(mins).padStart(2, "0")}m`;
  if (mins > 0) return `${mins}m ${String(secs).padStart(2, "0")}s`;
  return `${secs}s`;
}

export function JarvisWorkspace({
  token,
  initialUser,
  autoStartHandsFree = false,
  onLogout,
}: JarvisWorkspaceProps) {
  const [user, setUser] = useState<UserProfile>(initialUser);
  const [sessions, setSessions] = useState<SessionSummary[]>([]);
  const [activeSessionId, setActiveSessionId] = useState<string | null>(null);
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [pendingApprovals, setPendingApprovals] = useState<ApprovalRequest[]>([]);
  const [activities, setActivities] = useState<AgentActivity[]>([]);
  const [memories, setMemories] = useState<MemoryItem[]>([]);

  // Voice-First Orb & Audio State
  const [orbState, setOrbState] = useState<OrbState>("standby");
  const [handsFreeActive, setHandsFreeActive] = useState(false);
  const [continuousMode, setContinuousMode] = useState(true);
  const [wakeWordOnly, setWakeWordOnly] = useState(false);
  const [voiceBargeIn, setVoiceBargeIn] = useState(false);
  const [activeAnalyser, setActiveAnalyser] = useState<AnalyserNode | null>(null);
  const [hudActivityText, setHudActivityText] = useState("STANDBY • TAP ORB TO SPEAK");
  const [jarvisCaption, setJarvisCaption] = useState<string>("");
  const [speakingMessageId, setSpeakingMessageId] = useState<string | null>(null);
  const [approvalVoiceListening, setApprovalVoiceListening] = useState(false);

  // HUD Telemetry & Module State
  const [latencyMs, setLatencyMs] = useState<number | null>(null);
  const [dbConnected, setDbConnected] = useState(true);
  const [toolsCount, setToolsCount] = useState(22);
  const [bridgeOnlineCount, setBridgeOnlineCount] = useState(0);
  const [googleStatus, setGoogleStatus] = useState<GoogleStatus | null>(null);
  const [uptimeSeconds, setUptimeSeconds] = useState(0);
  const [networkLabel, setNetworkLabel] = useState("SECURE • LOCALHOST:3001");

  // Drawers, Popups & Modals
  const [showSessionsDrawer, setShowSessionsDrawer] = useState(false);
  const [showActivityDrawer, setShowActivityDrawer] = useState(false);
  const [showTranscriptPopup, setShowTranscriptPopup] = useState(false);
  const [focusTranscriptInputKey, setFocusTranscriptInputKey] = useState(0);
  const [hasUnreadTranscript, setHasUnreadTranscript] = useState(false);
  const [showMemories, setShowMemories] = useState(false);
  const [showSettings, setShowSettings] = useState(false);

  const [inputText, setInputText] = useState("");
  const [resolvingId, setResolvingId] = useState<string | null>(null);
  const [wsConnected, setWsConnected] = useState(false);
  const [desktopConfig, setDesktopConfig] = useState<DesktopConfig | null>(() =>
    getDesktopBridge()?.getConfigSync() ?? null
  );
  const [bubbleMode, setBubbleMode] = useState<boolean>(
    () => getDesktopBridge()?.getConfigSync()?.bubbleMode ?? false
  );
  const [updateState, setUpdateState] = useState<DesktopUpdateState>({ status: "idle" });
  const bubbleDragRef = useRef<{ x: number; y: number; dragged: boolean } | null>(null);
  const [errorBanner, setErrorBanner] = useState<string | null>(null);
  const [insecureHttpOrigin, setInsecureHttpOrigin] = useState<string | null>(null);
  const [insecurePort, setInsecurePort] = useState("3001");
  const [dismissInsecureBanner, setDismissInsecureBanner] = useState(false);

  // Refs to prevent stale closures inside async mic/playback callbacks
  const orbStateRef = useRef<OrbState>("standby");
  const handsFreeRef = useRef(false);
  const continuousRef = useRef(true);
  const wakeWordOnlyRef = useRef(false);
  const voiceBargeInRef = useRef(false);
  const showTranscriptPopupRef = useRef(false);
  const activeSessionRef = useRef<string | null>(null);
  const pendingApprovalsRef = useRef<ApprovalRequest[]>([]);
  const jarvisCaptionRef = useRef("");
  const wakeCooldownRef = useRef(0);
  const destroyedRef = useRef(false);

  const speechSessionRef = useRef<SpeechListenerSession | null>(null);
  const vadRecorderRef = useRef<VadVoiceRecorder | null>(null);
  const playerRef = useRef<AudioPlaybackController | null>(null);
  const resumeTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null);
  const submitApprovalRef = useRef<
    (approvalId: string, decision: "approve" | "reject", reason?: string) => Promise<void>
  >(async () => {});

  useEffect(() => {
    orbStateRef.current = orbState;
  }, [orbState]);

  useEffect(() => {
    handsFreeRef.current = handsFreeActive;
  }, [handsFreeActive]);

  useEffect(() => {
    continuousRef.current = continuousMode;
    if (typeof window !== "undefined") {
      window.localStorage.setItem(CONTINUOUS_KEY, continuousMode ? "true" : "false");
    }
  }, [continuousMode]);

  useEffect(() => {
    wakeWordOnlyRef.current = wakeWordOnly;
    if (typeof window !== "undefined") {
      window.localStorage.setItem(WAKEWORD_ONLY_KEY, wakeWordOnly ? "true" : "false");
    }
  }, [wakeWordOnly]);

  useEffect(() => {
    voiceBargeInRef.current = voiceBargeIn;
    if (typeof window !== "undefined") {
      window.localStorage.setItem(BARGE_IN_KEY, voiceBargeIn ? "true" : "false");
    }
  }, [voiceBargeIn]);

  useEffect(() => {
    showTranscriptPopupRef.current = showTranscriptPopup;
    if (showTranscriptPopup) {
      setHasUnreadTranscript(false);
    }
  }, [showTranscriptPopup]);

  useEffect(() => {
    activeSessionRef.current = activeSessionId;
    if (typeof window !== "undefined" && activeSessionId) {
      window.localStorage.setItem(LAST_SESSION_KEY, activeSessionId);
    }
  }, [activeSessionId]);

  useEffect(() => {
    pendingApprovalsRef.current = pendingApprovals;
  }, [pendingApprovals]);

  useEffect(() => {
    jarvisCaptionRef.current = jarvisCaption;
  }, [jarvisCaption]);

  useEffect(() => {
    if (typeof window === "undefined") return;
    setContinuousMode(window.localStorage.getItem(CONTINUOUS_KEY) !== "false");
    setWakeWordOnly(window.localStorage.getItem(WAKEWORD_ONLY_KEY) === "true");
    setVoiceBargeIn(window.localStorage.getItem(BARGE_IN_KEY) === "true");

    const hostLabel = window.location.host.toUpperCase() || "LOCALHOST:3001";
    setNetworkLabel(`${window.isSecureContext ? "SECURE" : "HTTP"} • ${hostLabel}`);

    if (!window.isSecureContext) {
      setInsecureHttpOrigin(window.location.origin);
      setInsecurePort(window.location.port || "3001");
    }
    const resumeAudioOnInteraction = () => {
      void unlockAudioContext();
    };
    window.addEventListener("pointerdown", resumeAudioOnInteraction, { once: true });
    window.addEventListener("keydown", resumeAudioOnInteraction, { once: true });

    const onOAuthMessage = (event: MessageEvent) => {
      const data = event.data as { type?: string; email?: string; message?: string } | null;
      if (!data?.type) return;
      if (data.type === "jarvis_google_connected") {
        setHudActivityText(
          data.email ? `GOOGLE VERIFIED • ${data.email.toUpperCase()}` : "GOOGLE VERIFIED"
        );
        jarvisApi.getGoogleStatus(token).then(setGoogleStatus).catch(() => {});
      } else if (data.type === "jarvis_google_error") {
        setErrorBanner(data.message || "Google verification cancelled or blocked.");
      }
    };
    window.addEventListener("message", onOAuthMessage);

    const desktop = getDesktopBridge();
    let unsubOverlay: (() => void) | undefined;
    let unsubUpdate: (() => void) | undefined;
    let unsubShortcut: (() => void) | undefined;
    let onPointerMove: ((e: PointerEvent) => void) | undefined;

    if (desktop) {
      unsubOverlay = desktop.onOverlayModeChanged((collapsed) => {
        setBubbleMode(collapsed);
        setDesktopConfig(desktop.getConfigSync());
      });
      unsubUpdate = desktop.onUpdateState(setUpdateState);
      unsubShortcut = desktop.onTriggerVoiceShortcut(() => {
        void handleOrbClickRef.current();
      });

      let lastIgnore: boolean | null = null;
      onPointerMove = (e: PointerEvent) => {
        if (e.buttons !== 0) {
          if (lastIgnore !== false) {
            lastIgnore = false;
            desktop.setIgnoreMouseEvents(false);
          }
          return;
        }
        const el = document.elementFromPoint(e.clientX, e.clientY);
        const interactive = Boolean(el?.closest("[data-jarvis-interactive]"));
        const shouldIgnore = !interactive;
        if (lastIgnore !== shouldIgnore) {
          lastIgnore = shouldIgnore;
          desktop.setIgnoreMouseEvents(shouldIgnore);
        }
      };
      window.addEventListener("pointermove", onPointerMove);
    }

    return () => {
      window.removeEventListener("pointerdown", resumeAudioOnInteraction);
      window.removeEventListener("keydown", resumeAudioOnInteraction);
      window.removeEventListener("message", onOAuthMessage);
      unsubOverlay?.();
      unsubUpdate?.();
      unsubShortcut?.();
      if (onPointerMove) {
        window.removeEventListener("pointermove", onPointerMove);
        desktop?.setIgnoreMouseEvents(false);
      }
    };
  }, [token]);

  // Uptime ticker & live health latency probe
  useEffect(() => {
    const uptimeTimer = setInterval(() => {
      setUptimeSeconds((s) => s + 1);
    }, 1000);

    const probeTelemetry = async () => {
      try {
        const t0 = performance.now();
        const [health, bridgeList, gStatus] = await Promise.all([
          jarvisApi.getHealth(),
          jarvisApi.listBridges(token).catch(() => []),
          jarvisApi.getGoogleStatus(token).catch(() => null),
        ]);
        const ping = Math.max(1, Math.round(performance.now() - t0));
        setLatencyMs(ping);
        setDbConnected(health.db_connected);
        setToolsCount(health.tools_registered);
        setBridgeOnlineCount(bridgeList.filter((b) => b.status === "online").length);
        if (gStatus) {
          setGoogleStatus(gStatus);
        }
      } catch {
        setLatencyMs(null);
      }
    };

    void probeTelemetry();
    const healthTimer = setInterval(() => {
      void probeTelemetry();
    }, 25000);

    return () => {
      clearInterval(uptimeTimer);
      clearInterval(healthTimer);
    };
  }, [token]);

  const clearResumeTimer = useCallback(() => {
    if (resumeTimerRef.current) {
      clearTimeout(resumeTimerRef.current);
      resumeTimerRef.current = null;
    }
  }, []);

  const stopAllMicCapture = useCallback((releaseMic = false) => {
    speechSessionRef.current?.stop();
    vadRecorderRef.current?.abort(releaseMic);
    setApprovalVoiceListening(false);
    setActiveAnalyser((curr) => (orbStateRef.current === "speaking" ? curr : null));
  }, []);

  const startApprovalVoiceListener = useCallback(() => {
    if (!handsFreeRef.current || destroyedRef.current) return;
    const topApproval = pendingApprovalsRef.current[0];
    if (!topApproval) {
      setApprovalVoiceListening(false);
      return;
    }

    stopAllMicCapture();
    setApprovalVoiceListening(true);
    setHudActivityText("SAY 'APPROVE' OR 'CANCEL'");

    if (wakeWordOnlyRef.current && isWebSpeechSupported()) {
      if (!speechSessionRef.current) {
        speechSessionRef.current = new SpeechListenerSession();
      }
      speechSessionRef.current.start({
        lang: user.preferences.language === "bn" ? "bn-IN" : "en-US",
        onTranscript: (transcript) => {
          const intent = parseVoiceApprovalIntent(transcript);
          if (!intent) return;
          const activeApproval = pendingApprovalsRef.current[0];
          if (!activeApproval) return;
          stopAllMicCapture();
          playSciFiChime(intent === "approve" ? "approve" : "ready").catch(() => {});
          submitApprovalRef
            .current(
              activeApproval.approval_id,
              intent,
              intent === "reject" ? "Cancelled by voice command." : undefined
            )
            .catch(() => {});
        },
        onFatalError: () => {
          setApprovalVoiceListening(false);
        },
      });
      return;
    }

    // Universal VAD voice approval (works in Microsoft Edge, Chrome, and Android)
    if (!vadRecorderRef.current) {
      vadRecorderRef.current = new VadVoiceRecorder();
    }
    void vadRecorderRef.current
      .start({
        continuousStandby: true,
        onSpeechStart: () => {
          setOrbState("listening");
          setActiveAnalyser(vadRecorderRef.current?.getAnalyser() ?? null);
        },
        onSpeechCaptured: async (blob, filename) => {
          setActiveAnalyser(null);
          const activeApproval = pendingApprovalsRef.current[0];
          if (!activeApproval) {
            startStandbyWakeListenerRef.current();
            return;
          }
          try {
            setOrbState("thinking");
            const res = await jarvisApi.transcribeAudio(token, blob, filename ?? "approval.wav");
            const intent = parseVoiceApprovalIntent(res.text);
            if (intent) {
              await playSciFiChime(intent === "approve" ? "approve" : "ready");
              await submitApprovalRef.current(
                activeApproval.approval_id,
                intent,
                intent === "reject" ? "Cancelled by voice command." : undefined
              );
              return;
            }
          } catch {
            // Re-prompt cleanly
          }
          if (pendingApprovalsRef.current.length > 0 && handsFreeRef.current) {
            startApprovalVoiceListener();
          }
        },
        onNoSpeech: () => {
          if (pendingApprovalsRef.current.length > 0 && handsFreeRef.current) {
            startApprovalVoiceListener();
          }
        },
        onError: () => {
          setApprovalVoiceListening(false);
        },
      })
      .catch(() => {
        setApprovalVoiceListening(false);
      });
  }, [stopAllMicCapture, token, user.preferences.language]);

  const startEdgeVadStandby = useCallback(() => {
    stopAllMicCapture();
    if (!vadRecorderRef.current) {
      vadRecorderRef.current = new VadVoiceRecorder();
    }
    setHudActivityText("STANDBY • TAP ORB TO SPEAK");
    void vadRecorderRef.current
      .start({
        continuousStandby: true,
        onSpeechStart: () => {
          setOrbState("listening");
          setHudActivityText("LISTENING • SPEAK NOW");
          setActiveAnalyser(vadRecorderRef.current?.getAnalyser() ?? null);
        },
        onSpeechCaptured: (blob, filename) => {
          setActiveAnalyser(null);
          void submitVoiceAudioRef.current(blob, filename);
        },
        onNoSpeech: () => {
          setActiveAnalyser(null);
          startStandbyWakeListenerRef.current();
        },
        onError: (msg) => {
          setActiveAnalyser(null);
          setErrorBanner(msg);
          setHandsFreeActive(false);
        },
      })
      .catch((err) => {
        setErrorBanner(err instanceof Error ? err.message : "Microphone unavailable.");
        setHandsFreeActive(false);
      });
  }, [stopAllMicCapture]);

  const startStandbyWakeListener = useCallback(() => {
    clearResumeTimer();
    if (destroyedRef.current) return;
    setOrbState("standby");
    setActiveAnalyser(null);

    if (!handsFreeRef.current) {
      stopAllMicCapture();
      setHudActivityText("STANDBY • TAP ORB OR ACTIVATE VOICE");
      return;
    }

    if (pendingApprovalsRef.current.length > 0) {
      startApprovalVoiceListener();
      return;
    }

    const useWebSpeechDirect =
      user.preferences.voice_input_mode === "web_speech" && isWebSpeechSupported();

    // Default Always-Listening mode uses VAD WebM/Opus -> Direct Gemini Audio across Edge, Chrome, and Android
    if (!useWebSpeechDirect && (!wakeWordOnlyRef.current || !isWebSpeechSupported())) {
      startEdgeVadStandby();
      return;
    }

    stopAllMicCapture();
    if (!speechSessionRef.current) {
      speechSessionRef.current = new SpeechListenerSession();
    }
    setHudActivityText(useWebSpeechDirect ? "WEB SPEECH • LISTENING" : "STANDBY • SAY 'JARVIS'");

    speechSessionRef.current.start({
      lang: user.preferences.language === "bn" ? "bn-IN" : "en-US",
      onTranscript: (transcript, isFinal) => {
        if (!handsFreeRef.current || orbStateRef.current !== "standby") return;
        const now = performance.now();

        if (useWebSpeechDirect && !wakeWordOnlyRef.current) {
          const cleaned = transcript.trim();
          if (cleaned.length >= 2 && isFinal) {
            wakeCooldownRef.current = now;
            stopAllMicCapture();
            playSciFiChime("wake").catch(() => {});
            void submitTextTurnRef.current(cleaned, "low");
          }
          return;
        }

        if (now - wakeCooldownRef.current < 1400) return;

        const { matched, trailingCommand } = extractWakeWordAndCommand(transcript);
        if (!matched) return;

        const wordCount = trailingCommand.split(/\s+/).filter(Boolean).length;
        if (wordCount >= 2 && isFinal) {
          wakeCooldownRef.current = now;
          stopAllMicCapture();
          playSciFiChime("wake").catch(() => {});
          void submitTextTurnRef.current(trailingCommand, "low");
          return;
        }

        if (wordCount === 0) {
          wakeCooldownRef.current = now;
          stopAllMicCapture();
          void beginListeningSequenceRef.current();
        }
      },
      onFatalError: () => {
        startEdgeVadStandby();
      },
    });
  }, [
    clearResumeTimer,
    startApprovalVoiceListener,
    startEdgeVadStandby,
    stopAllMicCapture,
    user.preferences.language,
    user.preferences.voice_input_mode,
  ]);

  const playAudioBlob = useCallback(
    async (blob: Blob, messageId?: string) => {
      if (destroyedRef.current) return;
      stopAllMicCapture();
      clearResumeTimer();

      if (!playerRef.current) {
        playerRef.current = new AudioPlaybackController();
      }
      if (messageId) {
        setSpeakingMessageId(messageId);
      }

      try {
        setOrbState("speaking");
        setHudActivityText("SPEAKING • TAP ORB TO INTERRUPT");

        let bargeListener: SpeechListenerSession | null = null;
        if (handsFreeRef.current && voiceBargeInRef.current && isWebSpeechSupported()) {
          bargeListener = new SpeechListenerSession();
          bargeListener.start({
            lang: "en-US",
            onTranscript: (t) => {
              if (orbStateRef.current !== "speaking") return;
              if (isBargeInCommand(t, jarvisCaptionRef.current)) {
                bargeListener?.stop();
                playerRef.current?.stop();
                setSpeakingMessageId(null);
                void beginListeningSequenceRef.current();
              }
            },
          });
        }

        await playerRef.current.playBlob(blob, () => {
          bargeListener?.stop();
          setActiveAnalyser(null);
          setSpeakingMessageId(null);
          if (destroyedRef.current) return;

          resumeTimerRef.current = setTimeout(() => {
            if (destroyedRef.current) return;
            if (pendingApprovalsRef.current.length > 0 && handsFreeRef.current) {
              startApprovalVoiceListener();
            } else if (handsFreeRef.current && continuousRef.current && wakeWordOnlyRef.current) {
              void beginListeningSequenceRef.current("ready");
            } else {
              startStandbyWakeListener();
            }
          }, 260);
        });
        setActiveAnalyser(playerRef.current.getAnalyser());
      } catch {
        setActiveAnalyser(null);
        setSpeakingMessageId(null);
        if (pendingApprovalsRef.current.length > 0 && handsFreeRef.current) {
          startApprovalVoiceListener();
        } else {
          startStandbyWakeListener();
        }
      }
    },
    [
      clearResumeTimer,
      startApprovalVoiceListener,
      startStandbyWakeListener,
      stopAllMicCapture,
    ]
  );

  const speakResponse = useCallback(
    async (text: string, messageId?: string) => {
      if (destroyedRef.current) return;
      stopAllMicCapture();
      clearResumeTimer();
      if (messageId) {
        setSpeakingMessageId(messageId);
      }

      try {
        const res = await jarvisApi.synthesizeSpeech(token, {
          text,
          provider: user.preferences.tts_provider,
          language: user.preferences.language,
        });
        await playAudioBlob(res.blob, messageId);
      } catch {
        setActiveAnalyser(null);
        setSpeakingMessageId(null);
        if (pendingApprovalsRef.current.length > 0 && handsFreeRef.current) {
          startApprovalVoiceListener();
        } else {
          startStandbyWakeListener();
        }
      }
    },
    [
      clearResumeTimer,
      playAudioBlob,
      startApprovalVoiceListener,
      startStandbyWakeListener,
      stopAllMicCapture,
      token,
      user.preferences.language,
      user.preferences.tts_provider,
    ]
  );

  const handleTurnCompletion = useCallback(
    async (turn: ChatTurnResponse, preSynthesizedAudio?: Blob | null) => {
      if (!activeSessionRef.current || activeSessionRef.current !== turn.session_id) {
        setActiveSessionId(turn.session_id);
      }
      if (!showTranscriptPopupRef.current) {
        setHasUnreadTranscript(true);
      }

      // Immediately surface assistant message without blocking on secondary list sync
      const assistantMsg = turn.assistant_message;
      if (assistantMsg) {
        setMessages((prev) => {
          const withoutOptimistic = prev.filter((m) => !m.message_id.startsWith("opt_"));
          return withoutOptimistic.some((m) => m.message_id === assistantMsg.message_id)
            ? withoutOptimistic
            : [...withoutOptimistic, assistantMsg];
        });
      }

      // Sync persisted session metadata quietly in the background
      jarvisApi.listSessions(token).then(setSessions).catch(() => {});
      jarvisApi
        .getSessionMessages(token, turn.session_id)
        .then(setMessages)
        .catch(() => {});

      if (turn.pending_approvals.length > 0) {
        setPendingApprovals((prev) => {
          const ids = new Set(prev.map((p) => p.approval_id));
          const additions = turn.pending_approvals.filter((p) => !ids.has(p.approval_id));
          return [...additions, ...prev];
        });
        const firstTool = turn.pending_approvals[0]?.tool_name ?? "action";
        const promptText = `Authorization required for ${firstTool.replaceAll("_", " ")}. Say Approve or Cancel.`;
        setJarvisCaption(promptText);
        if (preSynthesizedAudio) {
          await playAudioBlob(preSynthesizedAudio);
        } else if (user.preferences.auto_speak || handsFreeRef.current) {
          await speakResponse(promptText);
        } else {
          setOrbState("standby");
          setHudActivityText("AWAITING APPROVAL");
        }
        return;
      }

      if (assistantMsg) {
        const reply = assistantMsg.content;
        setJarvisCaption(reply);
        if (preSynthesizedAudio) {
          await playAudioBlob(preSynthesizedAudio, assistantMsg.message_id);
        } else if (user.preferences.auto_speak || handsFreeRef.current) {
          await speakResponse(reply, assistantMsg.message_id);
        } else {
          startStandbyWakeListener();
        }
      } else {
        startStandbyWakeListener();
      }
    },
    [playAudioBlob, speakResponse, startStandbyWakeListener, token, user.preferences.auto_speak]
  );

  const submitTextTurn = useCallback(
    async (text: string, thinkingLevel: "minimal" | "low" | "medium" | "high" = "minimal") => {
      const trimmed = text.trim();
      if (!trimmed) return;

      const optimisticId = `opt_${Date.now()}`;
      const optimisticUserMsg: ChatMessage = {
        message_id: optimisticId,
        session_id: activeSessionRef.current ?? "pending",
        role: "user",
        content: trimmed,
        metadata: {},
        created_at: new Date().toISOString(),
      };
      setMessages((prev) => [...prev, optimisticUserMsg]);

      setErrorBanner(null);
      setOrbState("thinking");
      setActiveAnalyser(null);
      setHudActivityText("THINKING • PROCESSING");

      try {
        const res = await jarvisApi.sendMessage(token, {
          session_id: activeSessionRef.current,
          message: trimmed,
          thinking_level: thinkingLevel,
        });
        await handleTurnCompletion(res);
      } catch (err) {
        setMessages((prev) => prev.filter((m) => m.message_id !== optimisticId));
        if (err instanceof ApiClientError && err.status === 401) {
          onLogout();
          return;
        }
        setErrorBanner(
          err instanceof ApiClientError ? err.message : "Failed to reach Jarvis backend."
        );
        startStandbyWakeListener();
      }
    },
    [handleTurnCompletion, onLogout, startStandbyWakeListener, token]
  );

  const submitVoiceAudio = useCallback(
    async (audioBlob: Blob, filename?: string) => {
      setErrorBanner(null);
      setOrbState("thinking");
      setActiveAnalyser(null);
      setHudActivityText("THINKING • PROCESSING VOICE");

      try {
        const wantsAudio = user.preferences.auto_speak || handsFreeRef.current;
        const res = await jarvisApi.sendDirectAudioTurn(token, audioBlob, {
          sessionId: activeSessionRef.current,
          thinkingLevel: "low",
          includeAudio: wantsAudio,
          filename,
        });

        if (!res.transcript.trim() || !res.turn_result) {
          startStandbyWakeListener();
          return;
        }

        const inlineAudio =
          res.audio_base64 && res.audio_content_type
            ? base64ToBlob(res.audio_base64, res.audio_content_type)
            : null;
        await handleTurnCompletion(res.turn_result, inlineAudio);
      } catch (err) {
        if (err instanceof ApiClientError && err.status === 401) {
          onLogout();
          return;
        }
        setErrorBanner(
          err instanceof ApiClientError ? err.message : "Voice turn processing failed."
        );
        startStandbyWakeListener();
      }
    },
    [handleTurnCompletion, onLogout, startStandbyWakeListener, token, user.preferences.auto_speak]
  );

  const beginListeningSequence = useCallback(
    async (chimeVariant: "wake" | "ready" = "wake") => {
      clearResumeTimer();
      stopAllMicCapture();
      playerRef.current?.stop();
      setSpeakingMessageId(null);

      if (typeof window !== "undefined" && !window.isSecureContext) {
        setErrorBanner(
          `Microphone disabled over insecure HTTP (${window.location.origin}). Use http://localhost:${window.location.port || "3001"} or HTTPS.`
        );
        setHandsFreeActive(false);
        setOrbState("standby");
        return;
      }

      await unlockAudioContext();
      await playSciFiChime(chimeVariant);
      await new Promise((r) => setTimeout(r, 170));
      if (destroyedRef.current) return;

      if (!vadRecorderRef.current) {
        vadRecorderRef.current = new VadVoiceRecorder();
      }

      setOrbState("listening");
      setHudActivityText("LISTENING • SPEAK NOW");

      try {
        await vadRecorderRef.current.start({
          onSpeechCaptured: (blob, filename) => {
            setActiveAnalyser(null);
            void submitVoiceAudio(blob, filename);
          },
          onNoSpeech: () => {
            setActiveAnalyser(null);
            startStandbyWakeListener();
          },
          onError: (msg) => {
            setActiveAnalyser(null);
            setErrorBanner(msg);
            startStandbyWakeListener();
          },
        });
        setActiveAnalyser(vadRecorderRef.current.getAnalyser());
      } catch (err) {
        setErrorBanner(err instanceof Error ? err.message : "Unable to open microphone.");
        setHandsFreeActive(false);
        setOrbState("standby");
        setHudActivityText("MICROPHONE UNAVAILABLE");
      }
    },
    [clearResumeTimer, startStandbyWakeListener, stopAllMicCapture, submitVoiceAudio]
  );

  const submitTextTurnRef = useRef(submitTextTurn);
  const submitVoiceAudioRef = useRef(submitVoiceAudio);
  const startStandbyWakeListenerRef = useRef(startStandbyWakeListener);
  const beginListeningSequenceRef = useRef(beginListeningSequence);
  useEffect(() => {
    submitTextTurnRef.current = submitTextTurn;
    submitVoiceAudioRef.current = submitVoiceAudio;
    startStandbyWakeListenerRef.current = startStandbyWakeListener;
    beginListeningSequenceRef.current = beginListeningSequence;
  }, [
    beginListeningSequence,
    startStandbyWakeListener,
    submitTextTurn,
    submitVoiceAudio,
  ]);

  const handleApprovalDecision = useCallback(
    async (approvalId: string, decision: "approve" | "reject", reason?: string) => {
      setResolvingId(approvalId);
      setErrorBanner(null);
      stopAllMicCapture();
      setOrbState("thinking");
      setHudActivityText(decision === "approve" ? "EXECUTING TOOL..." : "CANCELLING...");

      try {
        const res = await jarvisApi.decideApproval(token, approvalId, { decision, reason });
        setPendingApprovals((prev) => {
          const filtered = prev.filter((p) => p.approval_id !== approvalId);
          const ids = new Set(filtered.map((p) => p.approval_id));
          const additions = res.turn_result.pending_approvals.filter((p) => !ids.has(p.approval_id));
          return [...additions, ...filtered];
        });
        await handleTurnCompletion(res.turn_result);
      } catch (err) {
        setErrorBanner(
          err instanceof ApiClientError ? err.message : "Failed to submit approval decision."
        );
        startStandbyWakeListener();
      } finally {
        setResolvingId(null);
      }
    },
    [handleTurnCompletion, startStandbyWakeListener, stopAllMicCapture, token]
  );

  useEffect(() => {
    submitApprovalRef.current = handleApprovalDecision;
  }, [handleApprovalDecision]);

  const loadMemories = useCallback(async () => {
    try {
      const list = await jarvisApi.listMemories(token);
      setMemories(list);
    } catch {
      // non-fatal
    }
  }, [token]);

  const loadSessionData = useCallback(
    async (sessionId: string) => {
      const [msgs, acts] = await Promise.all([
        jarvisApi.getSessionMessages(token, sessionId),
        jarvisApi.listActivities(token, sessionId),
      ]);
      setMessages(msgs);
      setActivities(acts);
      const lastJarvis = [...msgs].reverse().find((m) => m.role === "assistant");
      setJarvisCaption(lastJarvis?.content ?? "");
    },
    [token]
  );

  const activateHandsFreeSession = useCallback(
    async (playReadyChime: boolean) => {
      if (typeof window === "undefined" || !window.isSecureContext) {
        return;
      }
      await unlockAudioContext();
      if (!vadRecorderRef.current?.hasLiveStream()) {
        const probeStream = await navigator.mediaDevices.getUserMedia({ audio: true });
        for (const track of probeStream.getTracks()) {
          track.stop();
        }
      }
      if (playReadyChime) {
        await playSciFiChime("ready");
      }
      window.localStorage.setItem(ALWAYS_LISTENING_KEY, "true");
      setErrorBanner(null);
      setHandsFreeActive(true);
      handsFreeRef.current = true;
      startStandbyWakeListener();
    },
    [startStandbyWakeListener]
  );

  // Initial workspace hydration + auto-enter Always-Listening mode when permitted
  useEffect(() => {
    destroyedRef.current = false;
    let cancelled = false;

    async function hydrate() {
      try {
        const cachedSessionId =
          typeof window !== "undefined" ? window.localStorage.getItem(LAST_SESSION_KEY) : null;

        const [sessionList, approvalList] = await Promise.all([
          jarvisApi.listSessions(token),
          jarvisApi.listApprovals(token, "pending"),
          cachedSessionId ? loadSessionData(cachedSessionId).catch(() => {}) : Promise.resolve(),
        ]);
        if (cancelled) return;
        setSessions(sessionList);
        setPendingApprovals(approvalList);

        const targetSession =
          sessionList.find((s) => s.session_id === cachedSessionId) ?? sessionList[0];
        if (targetSession) {
          setActiveSessionId(targetSession.session_id);
          if (targetSession.session_id !== cachedSessionId) {
            void loadSessionData(targetSession.session_id).catch(() => {});
          }
        }

        if (typeof window !== "undefined" && window.isSecureContext) {
          const prefEnabled = window.localStorage.getItem(ALWAYS_LISTENING_KEY) !== "false";
          let micGranted = false;
          try {
            if (navigator.permissions?.query) {
              const perm = await navigator.permissions.query({
                name: "microphone" as PermissionName,
              });
              micGranted = perm.state === "granted";
            }
          } catch {
            // permissions.query unavailable
          }
          if ((autoStartHandsFree && prefEnabled) || (prefEnabled && micGranted)) {
            await activateHandsFreeSession(autoStartHandsFree).catch(() => {});
          }
        }
      } catch (err) {
        if (err instanceof ApiClientError && err.status === 401) {
          onLogout();
          return;
        }
        setErrorBanner("Failed to load workspace telemetry.");
      }
    }

    hydrate();
    return () => {
      cancelled = true;
      destroyedRef.current = true;
      clearResumeTimer();
      stopAllMicCapture(true);
      playerRef.current?.stop();
    };
  }, [
    activateHandsFreeSession,
    autoStartHandsFree,
    clearResumeTimer,
    loadSessionData,
    onLogout,
    stopAllMicCapture,
    token,
  ]);

  // Live WebSocket subscription
  useEffect(() => {
    const client = new JarvisSocketClient(token, {
      onStatusChange: setWsConnected,
      onBridgeStatus: (data) => {
        setBridgeOnlineCount((prev) =>
          data.status === "online" ? Math.max(1, prev) : Math.max(0, prev - 1)
        );
        jarvisApi
          .listBridges(token)
          .then((list) => setBridgeOnlineCount(list.filter((b) => b.status === "online").length))
          .catch(() => {});
      },
      onActivity: (activity) => {
        setActivities((prev) =>
          prev.some((a) => a.event_id === activity.event_id) ? prev : [...prev, activity]
        );
        if (orbStateRef.current === "thinking") {
          const safeTitle = /gemini|hydrogen/i.test(activity.title)
            ? "Processing command..."
            : activity.title;
          setHudActivityText(`THINKING • ${safeTitle.toUpperCase()}`);
        }
        if (activity.event_type === "approval_required" && activity.detail.approval) {
          const parsed = ApprovalRequestSchema.safeParse(activity.detail.approval);
          if (parsed.success) {
            setPendingApprovals((prev) =>
              prev.some((p) => p.approval_id === parsed.data.approval_id)
                ? prev
                : [parsed.data, ...prev]
            );
          }
        }
        if (
          activity.event_type === "approval_resolved" &&
          typeof activity.detail.approval_id === "string"
        ) {
          const resolvedId = activity.detail.approval_id;
          setPendingApprovals((prev) => prev.filter((p) => p.approval_id !== resolvedId));
        }
      },
      onAssistantPush: (pushedMessage) => {
        if (pushedMessage.session_id === activeSessionRef.current) {
          setMessages((prev) =>
            prev.some((m) => m.message_id === pushedMessage.message_id)
              ? prev
              : [...prev, pushedMessage]
          );
          if (!showTranscriptPopupRef.current) {
            setHasUnreadTranscript(true);
          }
        }
      },
    });

    client.connect();
    return () => {
      client.disconnect();
    };
  }, [token]);

  async function handleToggleHandsFree() {
    if (handsFreeActive) {
      if (typeof window !== "undefined") {
        window.localStorage.setItem(ALWAYS_LISTENING_KEY, "false");
      }
      setHandsFreeActive(false);
      handsFreeRef.current = false;
      clearResumeTimer();
      stopAllMicCapture(true);
      playerRef.current?.stop();
      setSpeakingMessageId(null);
      setOrbState("standby");
      setHudActivityText("STANDBY • TAP ORB OR ACTIVATE VOICE");
      return;
    }

    if (typeof window !== "undefined" && !window.isSecureContext) {
      setErrorBanner(
        `Browser blocks microphone on ${window.location.origin}. Open http://localhost:${insecurePort} on PC or HTTPS via Cloudflare Tunnel on Android.`
      );
      return;
    }

    try {
      await activateHandsFreeSession(true);
    } catch (err) {
      setErrorBanner(
        err instanceof Error
          ? err.message
          : "Microphone permission is required for Always-Listening Jarvis."
      );
    }
  }

  const handleOrbClick = useCallback(async () => {
    if (orbState === "speaking") {
      playerRef.current?.stop();
      setActiveAnalyser(null);
      setSpeakingMessageId(null);
      await beginListeningSequence("wake");
      return;
    }

    if (orbState === "listening") {
      const blob = await vadRecorderRef.current?.stopEarly();
      setActiveAnalyser(null);
      if (blob) {
        await submitVoiceAudio(blob);
      } else {
        startStandbyWakeListener();
      }
      return;
    }

    if (orbState === "thinking") {
      return;
    }

    await beginListeningSequence("wake");
  }, [beginListeningSequence, orbState, startStandbyWakeListener, submitVoiceAudio]);

  async function handleTextSubmit(e: FormEvent) {
    e.preventDefault();
    const text = inputText.trim();
    if (!text || orbState === "thinking") return;
    setInputText("");
    await unlockAudioContext();
    await submitTextTurn(text, "minimal");
  }

  function handleOpenTypePopup(prefill?: string) {
    if (typeof prefill === "string") {
      setInputText(prefill);
    }
    setShowTranscriptPopup(true);
    setHasUnreadTranscript(false);
    setFocusTranscriptInputKey((k) => k + 1);
  }

  async function handleNewSession() {
    const created = await jarvisApi.createSession(token, "New Conversation");
    setSessions((prev) => [created, ...prev]);
    setActiveSessionId(created.session_id);
    setMessages([]);
    setActivities([]);
    setJarvisCaption("");
    setShowSessionsDrawer(false);
  }

  async function selectSession(sessionId: string) {
    setActiveSessionId(sessionId);
    setShowSessionsDrawer(false);
    await loadSessionData(sessionId);
  }

  async function handleDeleteSession(sessionId: string) {
    await jarvisApi.deleteSession(token, sessionId);
    setSessions((prev) => {
      const remaining = prev.filter((s) => s.session_id !== sessionId);
      if (activeSessionId === sessionId) {
        const next = remaining[0];
        if (next) {
          setActiveSessionId(next.session_id);
          loadSessionData(next.session_id).catch(() => {});
        } else {
          setActiveSessionId(null);
          setMessages([]);
          setActivities([]);
          setJarvisCaption("");
        }
      }
      return remaining;
    });
  }

  const activeApproval = pendingApprovals[0] ?? null;
  const activeVoiceEngine =
    user.preferences.auto_speak || handsFreeActive ? "Active" : "Standby";
  const desktopBridge = getDesktopBridge();
  const handleOrbClickRef = useRef(handleOrbClick);
  useEffect(() => {
    handleOrbClickRef.current = handleOrbClick;
  }, [handleOrbClick]);

  if (desktopBridge && bubbleMode) {
    return (
      <div className="flex h-screen w-screen items-center justify-center bg-transparent select-none">
        <div
          data-jarvis-interactive="true"
          title="Drag to reposition • Click to expand Jarvis"
          onPointerDown={(e) => {
            if (e.button !== 0) return;
            bubbleDragRef.current = { x: e.screenX, y: e.screenY, dragged: false };
            desktopBridge.startWindowDrag();
          }}
          onPointerMove={(e) => {
            const d = bubbleDragRef.current;
            if (!d) return;
            if (Math.hypot(e.screenX - d.x, e.screenY - d.y) > 5) {
              d.dragged = true;
            }
          }}
          onPointerUp={() => {
            desktopBridge.stopWindowDrag();
            const d = bubbleDragRef.current;
            bubbleDragRef.current = null;
            if (d && !d.dragged) {
              void desktopBridge.toggleBubbleMode(false);
            }
          }}
          onPointerCancel={() => {
            desktopBridge.stopWindowDrag();
            bubbleDragRef.current = null;
          }}
          className="cursor-pointer rounded-full p-1"
        >
          <JarvisOrb
            compact
            state={orbState}
            handsFreeActive={handsFreeActive}
            analyser={activeAnalyser}
            statusLabel={hudActivityText}
            onClick={() => {}}
          />
        </div>
      </div>
    );
  }

  return (
    <div
      className={`${
        desktopBridge ? "jarvis-overlay-shell m-1.5 rounded-2xl" : "jarvis-hud-bg h-dvh"
      } relative flex h-[calc(100dvh-0px)] flex-col overflow-hidden`}
      style={desktopBridge ? { height: "calc(100dvh - 12px)" } : undefined}
    >
      {/* Top Floating Glass HUD Bar */}
      <header
        data-jarvis-interactive="true"
        className={`${desktopBridge ? "electron-drag" : ""} z-20 flex shrink-0 flex-wrap items-center justify-between gap-2.5 px-3 pt-3 sm:px-5 sm:pt-4`}
      >
        {/* Top-Left Brand + Admin Identity Pill */}
        <div className="hud-glass-panel electron-no-drag flex items-center gap-3 rounded-2xl px-3.5 py-2">
          <div className="flex items-center gap-2.5">
            <div className="flex h-8 w-8 items-center justify-center rounded-full border border-cyan-400/60 bg-cyan-500/15 shadow-[0_0_16px_rgba(34,211,238,0.35)]">
              <span className="h-3 w-3 rounded-full bg-cyan-300 shadow-[0_0_10px_#67e8f9]" />
            </div>
            <div>
              <h1 className="font-mono text-sm font-bold tracking-[0.16em] text-slate-100">
                J.A.R.V.I.S.
              </h1>
              <p className="font-mono text-[9.5px] uppercase tracking-[0.14em] text-slate-400">
                NEURAL HUD // CORE V4.2 //{" "}
                <span className={wsConnected ? "text-cyan-300" : "text-amber-300"}>
                  {wsConnected ? "ONLINE" : "SYNCING"}
                </span>
              </p>
            </div>
          </div>

          <div className="hidden h-7 w-px bg-cyan-500/20 sm:block" />

          <div className="hidden items-center gap-2 sm:flex">
            <div className="flex h-7 w-7 items-center justify-center rounded-full border border-cyan-400/35 bg-slate-900/75 text-cyan-300">
              <User className="h-3.5 w-3.5" />
            </div>
            <div className="leading-tight">
              <p className="font-mono text-[11px] font-semibold uppercase tracking-wide text-slate-100">
                {user.username} • ADMIN
              </p>
              <p className="font-mono text-[9.5px] uppercase tracking-wider text-slate-400">
                SYS_OP:{" "}
                <span className={handsFreeActive ? "text-emerald-300" : "text-cyan-300"}>
                  {handsFreeActive ? "ACTIVE" : "READY"}
                </span>
              </p>
            </div>
          </div>

          <div className="hidden h-7 w-px bg-cyan-500/20 md:block" />

          <div
            title="Windows 11 Local Bridge Connection"
            className={`hidden items-center gap-1.5 rounded-full border px-2.5 py-1 font-mono text-[10px] uppercase tracking-wider md:flex ${
              bridgeOnlineCount > 0
                ? "border-emerald-400/45 bg-emerald-500/12 text-emerald-300 shadow-[0_0_12px_rgba(16,185,129,0.22)]"
                : "border-slate-700/80 bg-slate-900/75 text-slate-400"
            }`}
          >
            <Laptop className="h-3 w-3" />
            <span>PC Bridge: {bridgeOnlineCount > 0 ? "Online" : "Offline"}</span>
          </div>
        </div>

        {/* Top-Right Glass Pill Action Bar */}
        <nav
          data-jarvis-interactive="true"
          className="hud-glass-panel electron-no-drag flex items-center gap-1 rounded-2xl p-1"
        >
          <button
            type="button"
            onClick={() => setShowSessionsDrawer(true)}
            className="inline-flex items-center gap-1.5 rounded-xl px-2.5 py-1.5 text-xs text-slate-200 transition hover:bg-cyan-500/15 hover:text-cyan-200"
          >
            <History className="h-3.5 w-3.5 text-cyan-400" />
            <span className="hidden md:inline">Sessions</span>
          </button>

          <button
            type="button"
            onClick={() => setShowActivityDrawer(true)}
            className="relative inline-flex items-center gap-1.5 rounded-xl px-2.5 py-1.5 text-xs text-slate-200 transition hover:bg-cyan-500/15 hover:text-cyan-200"
          >
            <Activity className="h-3.5 w-3.5 text-cyan-400" />
            <span className="hidden md:inline">Activity</span>
            {pendingApprovals.length > 0 && (
              <span className="rounded-full bg-amber-400 px-1.5 font-mono text-[10px] font-bold text-slate-950">
                {pendingApprovals.length}
              </span>
            )}
          </button>

          <button
            type="button"
            onClick={() => {
              void loadMemories();
              setShowMemories(true);
            }}
            className="inline-flex items-center gap-1.5 rounded-xl px-2.5 py-1.5 text-xs text-slate-200 transition hover:bg-cyan-500/15 hover:text-cyan-200"
          >
            <Brain className="h-3.5 w-3.5 text-cyan-400" />
            <span className="hidden lg:inline">Memory</span>
          </button>

          <button
            type="button"
            onClick={() => setShowSettings(true)}
            className="inline-flex items-center gap-1.5 rounded-xl px-2.5 py-1.5 text-xs text-slate-200 transition hover:bg-cyan-500/15 hover:text-cyan-200"
          >
            <Settings2 className="h-3.5 w-3.5 text-cyan-400" />
            <span className="hidden lg:inline">Settings</span>
          </button>

          <button
            type="button"
            onClick={onLogout}
            title="Lock System"
            className="inline-flex items-center gap-1.5 rounded-xl px-2.5 py-1.5 text-xs text-slate-200 transition hover:bg-rose-500/15 hover:text-rose-300"
          >
            <Lock className="h-3.5 w-3.5 text-cyan-400" />
            <span className="hidden sm:inline">Lock System</span>
          </button>

          {desktopBridge && (
            <>
              <div className="mx-0.5 h-4 w-px bg-cyan-500/20" />
              <button
                type="button"
                onClick={() => void desktopBridge.toggleBubbleMode(true)}
                title="Minimize to Floating Bubble"
                className="inline-flex items-center rounded-xl p-1.5 text-slate-300 transition hover:bg-cyan-500/15 hover:text-cyan-200"
              >
                <Minimize2 className="h-3.5 w-3.5" />
              </button>
              <button
                type="button"
                onClick={() => void desktopBridge.hideToTray()}
                title="Hide to System Tray"
                className="inline-flex items-center rounded-xl p-1.5 text-slate-300 transition hover:bg-rose-500/20 hover:text-rose-300"
              >
                <X className="h-3.5 w-3.5" />
              </button>
            </>
          )}
        </nav>
      </header>

      {/* Desktop First-Run Startup Disclosure & Auto-Update Notice */}
      {desktopBridge && desktopConfig && !desktopConfig.onboardingDismissed && (
        <div
          data-jarvis-interactive="true"
          className="z-20 mx-auto mt-2 flex w-[calc(100%-1.5rem)] max-w-4xl flex-wrap items-center justify-between gap-2 rounded-xl border border-cyan-500/35 bg-slate-950/85 px-3.5 py-2 text-[11px] text-slate-200 backdrop-blur"
        >
          <span>
            <strong className="text-cyan-300">Desktop Mode Active:</strong> Jarvis starts at
            Windows login (toggleable in Settings or System Tray), stays in Tray when closed, and
            toggles with <code className="text-cyan-200">{desktopConfig.globalShortcut}</code>.
          </span>
          <div className="flex items-center gap-2">
            <button
              type="button"
              onClick={() => setShowSettings(true)}
              className="rounded-lg border border-cyan-500/30 px-2 py-1 text-cyan-200 hover:bg-cyan-500/15"
            >
              Configure
            </button>
            <button
              type="button"
              onClick={() => {
                void desktopBridge
                  .updateConfig({ onboardingDismissed: true })
                  .then(setDesktopConfig);
              }}
              className="rounded-lg bg-cyan-500 px-2.5 py-1 font-semibold text-slate-950 hover:bg-cyan-400"
            >
              Got it
            </button>
          </div>
        </div>
      )}

      {desktopBridge && updateState.status === "downloaded" && (
        <div
          data-jarvis-interactive="true"
          className="z-20 mx-auto mt-2 flex w-[calc(100%-1.5rem)] max-w-md items-center justify-between gap-3 rounded-xl border border-emerald-400/45 bg-emerald-950/80 px-3.5 py-2 text-xs text-emerald-100 backdrop-blur"
        >
          <span>Jarvis v{updateState.version} update is ready to install.</span>
          <button
            type="button"
            onClick={() => void desktopBridge.installUpdate()}
            className="rounded-lg bg-emerald-400 px-2.5 py-1 font-semibold text-slate-950 hover:bg-emerald-300"
          >
            Restart &amp; Update
          </button>
        </div>
      )}

      {/* Insecure HTTP Warning Banner (192.168.x.x etc.) */}
      {insecureHttpOrigin && !dismissInsecureBanner && (
        <div className="z-20 mx-auto mt-2 flex w-[calc(100%-1.5rem)] max-w-3xl items-center justify-between gap-3 rounded-xl border border-amber-500/45 bg-amber-950/65 px-3.5 py-2 text-xs text-amber-200 backdrop-blur">
          <div className="flex items-center gap-2">
            <AlertTriangle className="h-4 w-4 shrink-0 text-amber-400" />
            <span>
              Opened over insecure HTTP (<code className="text-amber-100">{insecureHttpOrigin}</code>
              ). Browsers disable microphone here — open{" "}
              <a
                href={`http://localhost:${insecurePort}`}
                className="font-semibold text-cyan-300 underline"
              >
                http://localhost:{insecurePort}
              </a>{" "}
              on PC, or use HTTPS (Cloudflare Tunnel) on Android.
            </span>
          </div>
          <button
            type="button"
            onClick={() => setDismissInsecureBanner(true)}
            className="shrink-0 rounded p-1 text-amber-300 hover:bg-amber-500/20"
          >
            <X className="h-3.5 w-3.5" />
          </button>
        </div>
      )}

      {/* Main 3-Column Holographic HUD Stage */}
      <main className="relative flex min-h-0 flex-1 flex-col justify-between px-3 pb-3 pt-2 sm:px-5 sm:pb-4">
        <div className="flex min-h-0 flex-1 items-center justify-center gap-4 lg:justify-between">
          {/* Left Floating Glass Telemetry & Cognition Card */}
          <div
            data-jarvis-interactive="true"
            className="hidden h-full w-[310px] shrink-0 items-center py-1 lg:flex xl:w-[390px] 2xl:w-[440px]"
          >
            <SystemTelemetryCard
              orbState={orbState}
              analyser={activeAnalyser}
              wsConnected={wsConnected}
              dbConnected={dbConnected}
              latencyMs={latencyMs}
              networkLabel={networkLabel}
              voiceActive={handsFreeActive || user.preferences.auto_speak}
            />
          </div>

          {/* Centered 3D Holographic Core & Approval Overlay */}
          <div className="flex min-w-0 flex-1 flex-col items-center justify-center gap-3">
            <JarvisOrb
              state={orbState}
              handsFreeActive={handsFreeActive}
              analyser={activeAnalyser}
              statusLabel={hudActivityText}
              onClick={() => {
                void handleOrbClick();
              }}
            />

            {activeApproval && (
              <div data-jarvis-interactive="true">
                <ApprovalOverlayCard
                  approval={activeApproval}
                  resolving={resolvingId === activeApproval.approval_id}
                  voiceListening={approvalVoiceListening}
                  onDecision={(id, dec, reason) => {
                    void handleApprovalDecision(id, dec, reason);
                  }}
                />
              </div>
            )}

            {errorBanner && (
              <div className="flex max-h-20 w-full max-w-md items-start justify-between gap-2 overflow-y-auto rounded-xl border border-rose-500/45 bg-rose-950/75 px-3 py-2 text-[11px] text-rose-200 backdrop-blur-md sm:text-xs">
                <span className="break-words">{errorBanner}</span>
                <button
                  type="button"
                  onClick={() => setErrorBanner(null)}
                  className="shrink-0 font-mono text-[11px] underline"
                >
                  Dismiss
                </button>
              </div>
            )}
          </div>

          {/* Right Floating Glass Connected Modules & Hub Card */}
          <div
            data-jarvis-interactive="true"
            className="hidden h-full w-[310px] shrink-0 items-center py-1 lg:flex xl:w-[390px] 2xl:w-[440px]"
          >
            <ConnectedModulesCard
              bridgeOnlineCount={bridgeOnlineCount}
              googleConnected={Boolean(googleStatus?.connected)}
              toolsCount={toolsCount}
              pendingApprovalsCount={pendingApprovals.length}
              uptimeLabel={formatUptime(uptimeSeconds)}
              voiceEngineLabel={activeVoiceEngine}
              apiOptimal={wsConnected && dbConnected}
              wsConnected={wsConnected}
              latencyMs={latencyMs}
              activities={activities}
              onOpenSettings={() => setShowSettings(true)}
              onVerifyGoogle={() => {
                void jarvisApi
                  .getGoogleAuthUrl(token)
                  .then(({ auth_url }) => {
                    const popup = window.open(
                      auth_url,
                      "jarvisGoogleOAuth",
                      "width=520,height=700,noopener=no"
                    );
                    if (!popup) window.location.href = auth_url;
                  })
                  .catch((err) => {
                    setErrorBanner(
                      err instanceof Error ? err.message : "Could not start Google verification."
                    );
                  });
              }}
              onOpenActivity={() => setShowActivityDrawer(true)}
              onPrefillCommand={(draft) => handleOpenTypePopup(draft)}
            />
          </div>
        </div>

        {/* Bottom-Center Floating Glass 3-Slot Control Dock */}
        <div className="z-40 flex shrink-0 justify-center pt-2">
          <div
            data-jarvis-interactive="true"
            className="hud-glass-panel flex max-w-full items-center gap-1 rounded-2xl p-1 sm:gap-2 sm:p-1.5"
          >
            {/* Slot 1: Compact Type button on mobile / Inline command input on desktop */}
            <button
              type="button"
              onClick={() => handleOpenTypePopup()}
              className="inline-flex shrink-0 items-center gap-1.5 whitespace-nowrap rounded-xl px-2.5 py-2 text-[11px] font-medium text-slate-200 transition hover:bg-cyan-500/15 hover:text-cyan-100 sm:hidden"
            >
              <Keyboard className="h-3.5 w-3.5 text-cyan-300" />
              <span>Type</span>
            </button>

            <form
              onSubmit={(e) => {
                void handleTextSubmit(e);
              }}
              className="hidden items-center gap-2 rounded-xl border border-cyan-500/20 bg-slate-950/55 px-2.5 py-1.5 transition focus-within:border-cyan-400/55 sm:flex"
            >
              <button
                type="button"
                onClick={() => handleOpenTypePopup()}
                title="Expand Neural Transcript"
                className="text-slate-400 transition hover:text-cyan-300"
              >
                <Keyboard className="h-3.5 w-3.5" />
              </button>
              <input
                type="text"
                value={inputText}
                disabled={orbState === "thinking"}
                onChange={(e) => setInputText(e.target.value)}
                placeholder="Type Command..."
                className="w-40 bg-transparent text-xs text-slate-100 placeholder-slate-500 outline-none md:w-52"
              />
            </form>

            {/* Slot 2: Always-Listening Master Toggle */}
            <button
              type="button"
              onClick={() => {
                void handleToggleHandsFree();
              }}
              className={`inline-flex shrink-0 items-center gap-1.5 whitespace-nowrap rounded-xl px-3 py-2 text-[11px] font-semibold tracking-wide transition sm:gap-2 sm:px-4 sm:text-xs ${
                handsFreeActive
                  ? "bg-gradient-to-r from-cyan-400 to-sky-400 text-slate-950 shadow-[0_0_22px_rgba(34,211,238,0.48)] hover:from-cyan-300 hover:to-sky-300"
                  : "border border-cyan-500/25 bg-slate-900/75 text-cyan-200 hover:border-cyan-400/50 hover:bg-cyan-500/15"
              }`}
            >
              {handsFreeActive ? (
                <Mic className="h-3.5 w-3.5 animate-pulse sm:h-4 sm:w-4" />
              ) : (
                <MicOff className="h-3.5 w-3.5 sm:h-4 sm:w-4" />
              )}
              <span className="sm:hidden">Always-Listening</span>
              <span className="hidden sm:inline">
                {handsFreeActive ? "Always-Listening (Active)" : "Always-Listening"}
              </span>
            </button>

            {/* Slot 3: Chat History Popup Toggle */}
            <button
              type="button"
              onClick={() => {
                setShowTranscriptPopup((prev) => !prev);
              }}
              className={`relative inline-flex shrink-0 items-center gap-1.5 whitespace-nowrap rounded-xl border px-2.5 py-2 text-[11px] font-medium transition sm:gap-2 sm:px-4 sm:text-xs ${
                showTranscriptPopup
                  ? "border-cyan-300/60 bg-gradient-to-r from-cyan-400 to-sky-400 font-semibold text-slate-950 shadow-[0_0_20px_rgba(34,211,238,0.45)]"
                  : "border-cyan-500/20 bg-slate-950/55 text-slate-200 hover:border-cyan-400/50 hover:bg-cyan-500/15 hover:text-cyan-100"
              }`}
            >
              <MessageSquare className="h-3.5 w-3.5 sm:h-4 sm:w-4" />
              <span>Chat History</span>
              {hasUnreadTranscript && !showTranscriptPopup && (
                <span
                  aria-label="Unread messages"
                  className="absolute right-1.5 top-1.5 h-2 w-2 rounded-full bg-cyan-300 shadow-[0_0_8px_#67e8f9]"
                />
              )}
            </button>
          </div>
        </div>
      </main>

      {/* On-Demand Floating Neural Transcript Popup */}
      <div data-jarvis-interactive="true">
        <NeuralTranscriptPopup
          isOpen={showTranscriptPopup}
          messages={messages}
          username={user.username}
          wsConnected={wsConnected}
          isThinking={orbState === "thinking"}
          speakingMessageId={speakingMessageId}
          focusInputKey={focusTranscriptInputKey}
          inputText={inputText}
          onInputChange={setInputText}
          onSubmit={(e) => {
            void handleTextSubmit(e);
          }}
          onReplayAudio={(text, msgId) => {
            void unlockAudioContext().then(() => speakResponse(text, msgId));
          }}
          onClose={() => setShowTranscriptPopup(false)}
        />
      </div>

      {/* Left Slide-Out Sessions Drawer */}
      {showSessionsDrawer && (
        <div
          data-jarvis-interactive="true"
          className="fixed inset-0 z-50 flex bg-slate-950/70 backdrop-blur-sm"
        >
          <aside className="hud-glass-popup flex h-full w-full max-w-sm flex-col border-r border-cyan-500/25">
            <div className="flex items-center justify-between border-b border-cyan-500/20 px-4 py-3.5">
              <span className="font-mono text-xs font-semibold uppercase tracking-wider text-cyan-300">
                Conversation Sessions
              </span>
              <div className="flex items-center gap-2">
                <button
                  type="button"
                  onClick={() => {
                    void handleNewSession();
                  }}
                  className="inline-flex items-center gap-1 rounded-lg bg-cyan-500/15 px-2.5 py-1 text-xs font-medium text-cyan-300 hover:bg-cyan-500/25"
                >
                  <MessageSquarePlus className="h-3.5 w-3.5" />
                  New
                </button>
                <button
                  type="button"
                  onClick={() => setShowSessionsDrawer(false)}
                  className="rounded-lg p-1 text-slate-400 hover:bg-slate-800 hover:text-slate-100"
                >
                  <X className="h-4 w-4" />
                </button>
              </div>
            </div>

            <div className="flex-1 space-y-2 overflow-y-auto p-3">
              {sessions.length === 0 ? (
                <p className="p-4 text-center text-xs text-slate-500">
                  No conversations recorded yet.
                </p>
              ) : (
                sessions.map((s) => {
                  const active = s.session_id === activeSessionId;
                  return (
                    <div
                      key={s.session_id}
                      className={`group flex items-start justify-between gap-2 rounded-xl border p-3 transition ${
                        active
                          ? "border-cyan-500/50 bg-cyan-500/10"
                          : "border-slate-800 bg-slate-900/60 hover:border-slate-700"
                      }`}
                    >
                      <button
                        type="button"
                        onClick={() => {
                          void selectSession(s.session_id);
                        }}
                        className="min-w-0 flex-1 text-left"
                      >
                        <p className="truncate text-xs font-medium text-slate-100">{s.title}</p>
                        <p className="mt-0.5 truncate text-[11px] text-slate-400">
                          {s.last_message_preview || "Empty session"}
                        </p>
                      </button>
                      <button
                        type="button"
                        onClick={() => {
                          void handleDeleteSession(s.session_id);
                        }}
                        title="Delete session"
                        className="rounded p-1 text-slate-500 hover:bg-rose-500/15 hover:text-rose-300"
                      >
                        <Trash2 className="h-3.5 w-3.5" />
                      </button>
                    </div>
                  );
                })
              )}
            </div>
          </aside>
          <div className="flex-1" onClick={() => setShowSessionsDrawer(false)} />
        </div>
      )}

      {/* Right Slide-Out Agent Activity & Approvals Drawer */}
      {showActivityDrawer && (
        <div
          data-jarvis-interactive="true"
          className="fixed inset-0 z-50 flex justify-end bg-slate-950/70 backdrop-blur-sm"
        >
          <div className="flex-1" onClick={() => setShowActivityDrawer(false)} />
          <div className="relative flex h-full w-full max-w-md flex-col bg-slate-950/95 p-3 shadow-2xl">
            <button
              type="button"
              onClick={() => setShowActivityDrawer(false)}
              className="absolute right-5 top-5 z-10 rounded-lg p-1 text-slate-400 hover:bg-slate-800 hover:text-slate-100"
            >
              <X className="h-4 w-4" />
            </button>
            <ActivityApprovalPanel
              pendingApprovals={pendingApprovals}
              activities={activities}
              resolvingId={resolvingId}
              onDecision={(id, dec, reason) => handleApprovalDecision(id, dec, reason)}
            />
          </div>
        </div>
      )}

      {showMemories && (
        <div data-jarvis-interactive="true">
          <MemoryDrawer
            token={token}
            memories={memories}
            onClose={() => setShowMemories(false)}
            onRefresh={loadMemories}
          />
        </div>
      )}

      {showSettings && (
        <SettingsModal
          token={token}
          user={user}
          continuousMode={continuousMode}
          onContinuousModeChange={setContinuousMode}
          wakeWordOnly={wakeWordOnly}
          onWakeWordOnlyChange={(enabled) => {
            setWakeWordOnly(enabled);
            wakeWordOnlyRef.current = enabled;
            if (handsFreeRef.current && orbStateRef.current === "standby") {
              startStandbyWakeListener();
            }
          }}
          voiceBargeIn={voiceBargeIn}
          onVoiceBargeInChange={setVoiceBargeIn}
          googleStatus={googleStatus}
          onGoogleStatusChanged={setGoogleStatus}
          onUserUpdated={setUser}
          onClose={() => setShowSettings(false)}
        />
      )}
    </div>
  );
}
