import { z } from "zod";
import { BACKEND_URL_STORAGE_KEY, getDesktopBridge } from "./desktop";
import {
  AgentActivitySchema,
  ApprovalDecisionResponseSchema,
  ApprovalRequestSchema,
  AuthStatusSchema,
  BridgeRegisterResponseSchema,
  BridgeSchema,
  ChatMessageSchema,
  ChatTurnResponseSchema,
  DeviceRegisterResponseSchema,
  DeviceSchema,
  GoogleAuthUrlResponseSchema,
  GoogleStatusSchema,
  HealthResponseSchema,
  MemoryItemSchema,
  MemorySearchResponseSchema,
  SessionSummarySchema,
  TokenResponseSchema,
  TranscriptionResponseSchema,
  UserProfileSchema,
  type AgentActivity,
  type ApprovalDecisionResponse,
  type ApprovalRequest,
  type BridgeItem,
  type BridgeRegisterResponse,
  type ChatMessage,
  type ChatTurnResponse,
  type DeviceItem,
  type DeviceRegisterResponse,
  type GoogleAuthUrlResponse,
  type GoogleStatus,
  type HealthResponse,
  type MemoryCategory,
  type MemoryItem,
  type MemorySearchResponse,
  type SessionSummary,
  type TokenResponse,
  type TranscriptionResponse,
  type TTSProvider,
  type UserProfile,
  type VoiceInputMode,
  type VoiceLanguage,
  type VoiceTurnResponse,
  VoiceTurnResponseSchema,
} from "./schemas";

const DEFAULT_API_URL = "http://localhost:8000/api/v1";

function resolveBrowserReachableUrl(rawUrl: string): string {
  const trimmed = rawUrl.replace(/\/+$/, "");
  if (typeof window === "undefined") {
    return trimmed;
  }
  try {
    const parsed = new URL(trimmed);
    const pageHost = window.location.hostname;
    const isConfiguredLoopback =
      parsed.hostname === "localhost" || parsed.hostname === "127.0.0.1";
    const isPageNonLoopback =
      Boolean(pageHost) && pageHost !== "localhost" && pageHost !== "127.0.0.1";
    if (isConfiguredLoopback && isPageNonLoopback) {
      parsed.hostname = pageHost;
      return parsed.toString().replace(/\/+$/, "");
    }
  } catch {
    // Keep configured URL as-is
  }
  return trimmed;
}

export function getApiBaseUrl(): string {
  const desktopBridge = getDesktopBridge();
  if (desktopBridge) {
    try {
      const desktopUrl = desktopBridge.getConfigSync()?.backendUrl?.trim();
      if (desktopUrl) {
        return desktopUrl.replace(/\/+$/, "");
      }
    } catch {
      // Fallback safely
    }
  }
  if (typeof window !== "undefined") {
    const localOverride = window.localStorage.getItem(BACKEND_URL_STORAGE_KEY)?.trim();
    if (localOverride) {
      return resolveBrowserReachableUrl(localOverride);
    }
  }
  const configured = process.env.NEXT_PUBLIC_API_URL?.trim();
  return resolveBrowserReachableUrl(configured || DEFAULT_API_URL);
}

export function getWsUrl(): string {
  const desktopBridge = getDesktopBridge();
  const hasRuntimeOverride =
    Boolean(desktopBridge?.getConfigSync?.()?.backendUrl?.trim()) ||
    (typeof window !== "undefined" && Boolean(window.localStorage.getItem(BACKEND_URL_STORAGE_KEY)));

  const configured = !hasRuntimeOverride ? process.env.NEXT_PUBLIC_WS_URL?.trim() : undefined;
  if (configured) {
    return resolveBrowserReachableUrl(configured);
  }
  const api = getApiBaseUrl();
  if (api.startsWith("https://")) {
    return `${api.replace("https://", "wss://")}/ws`;
  }
  return `${api.replace("http://", "ws://")}/ws`;
}

export class ApiClientError extends Error {
  public readonly status: number;
  public readonly code: string;

  constructor(message: string, status: number, code = "api_error") {
    super(message);
    this.name = "ApiClientError";
    this.status = status;
    this.code = code;
  }
}

const ErrorEnvelopeSchema = z.object({
  error: z.object({
    code: z.string().optional(),
    message: z.string(),
  }),
});

async function requestJson<T>(
  path: string,
  schema: z.ZodType<T>,
  options: RequestInit = {},
  token?: string | null
): Promise<T> {
  const headers = new Headers(options.headers);
  if (!headers.has("Content-Type") && !(options.body instanceof FormData)) {
    headers.set("Content-Type", "application/json");
  }
  if (token) {
    headers.set("Authorization", `Bearer ${token}`);
  }

  const response = await fetch(`${getApiBaseUrl()}${path}`, {
    ...options,
    headers,
  });

  if (!response.ok) {
    let message = `Request failed (${response.status})`;
    let code = "http_error";
    try {
      const json: unknown = await response.json();
      const parsedErr = ErrorEnvelopeSchema.safeParse(json);
      if (parsedErr.success) {
        message = parsedErr.data.error.message;
        code = parsedErr.data.error.code || code;
      }
    } catch {
      // keep default status message
    }
    throw new ApiClientError(message, response.status, code);
  }

  if (response.status === 204) {
    return schema.parse(undefined);
  }

  const payload: unknown = await response.json();
  return schema.parse(payload);
}

export interface TTSSynthesisResult {
  blob: Blob;
  providerUsed: string;
  voiceUsed: string;
  fallbackTriggered: boolean;
  fallbackReason: string | null;
}

export const jarvisApi = {
  getHealth(): Promise<HealthResponse> {
    return requestJson("/health", HealthResponseSchema);
  },

  getAuthStatus(): Promise<{ initialized: boolean }> {
    return requestJson("/auth/status", AuthStatusSchema);
  },

  setupOwner(payload: {
    username: string;
    password: string;
    pin?: string;
  }): Promise<TokenResponse> {
    return requestJson("/auth/setup", TokenResponseSchema, {
      method: "POST",
      body: JSON.stringify(payload),
    });
  },

  login(payload: {
    username: string;
    password?: string;
    pin?: string;
  }): Promise<TokenResponse> {
    return requestJson("/auth/login", TokenResponseSchema, {
      method: "POST",
      body: JSON.stringify(payload),
    });
  },

  getMe(token: string): Promise<UserProfile> {
    return requestJson("/auth/me", UserProfileSchema, {}, token);
  },

  updatePreferences(
    token: string,
    payload: {
      tts_provider?: TTSProvider;
      language?: VoiceLanguage;
      auto_speak?: boolean;
      voice_input_mode?: VoiceInputMode;
      new_pin?: string;
    }
  ): Promise<UserProfile> {
    return requestJson(
      "/auth/preferences",
      UserProfileSchema,
      {
        method: "PATCH",
        body: JSON.stringify(payload),
      },
      token
    );
  },

  listSessions(token: string): Promise<SessionSummary[]> {
    return requestJson("/chat/sessions", z.array(SessionSummarySchema), {}, token);
  },

  createSession(token: string, title = "New Conversation"): Promise<SessionSummary> {
    return requestJson(
      "/chat/sessions",
      SessionSummarySchema,
      {
        method: "POST",
        body: JSON.stringify({ title }),
      },
      token
    );
  },

  async deleteSession(token: string, sessionId: string): Promise<void> {
    const response = await fetch(`${getApiBaseUrl()}/chat/sessions/${sessionId}`, {
      method: "DELETE",
      headers: { Authorization: `Bearer ${token}` },
    });
    if (!response.ok) {
      throw new ApiClientError("Failed to delete session", response.status);
    }
  },

  getSessionMessages(token: string, sessionId: string): Promise<ChatMessage[]> {
    return requestJson(
      `/chat/sessions/${sessionId}/messages`,
      z.array(ChatMessageSchema),
      {},
      token
    );
  },

  listActivities(token: string, sessionId?: string): Promise<AgentActivity[]> {
    const qs = sessionId ? `?session_id=${encodeURIComponent(sessionId)}` : "";
    return requestJson(
      `/chat/activities${qs}`,
      z.array(AgentActivitySchema),
      {},
      token
    );
  },

  sendMessage(
    token: string,
    payload: {
      session_id?: string | null;
      message: string;
      thinking_level?: "minimal" | "low" | "medium" | "high";
    }
  ): Promise<ChatTurnResponse> {
    return requestJson(
      "/chat/message",
      ChatTurnResponseSchema,
      {
        method: "POST",
        body: JSON.stringify(payload),
      },
      token
    );
  },

  listApprovals(
    token: string,
    status: "pending" | "approved" | "rejected" = "pending"
  ): Promise<ApprovalRequest[]> {
    return requestJson(
      `/approvals?status=${status}`,
      z.array(ApprovalRequestSchema),
      {},
      token
    );
  },

  decideApproval(
    token: string,
    approvalId: string,
    payload: { decision: "approve" | "reject"; reason?: string }
  ): Promise<ApprovalDecisionResponse> {
    return requestJson(
      `/approvals/${approvalId}/decision`,
      ApprovalDecisionResponseSchema,
      {
        method: "POST",
        body: JSON.stringify(payload),
      },
      token
    );
  },

  listMemories(token: string): Promise<MemoryItem[]> {
    return requestJson("/memories", z.array(MemoryItemSchema), {}, token);
  },

  createMemory(
    token: string,
    payload: { fact: string; category: MemoryCategory }
  ): Promise<MemoryItem> {
    return requestJson(
      "/memories",
      MemoryItemSchema,
      {
        method: "POST",
        body: JSON.stringify(payload),
      },
      token
    );
  },

  searchMemories(
    token: string,
    payload: { query: string; category?: MemoryCategory; limit?: number }
  ): Promise<MemorySearchResponse> {
    return requestJson(
      "/memories/search",
      MemorySearchResponseSchema,
      {
        method: "POST",
        body: JSON.stringify(payload),
      },
      token
    );
  },

  deleteMemory(token: string, memoryId: string): Promise<MemoryItem> {
    return requestJson(
      `/memories/${memoryId}`,
      MemoryItemSchema,
      { method: "DELETE" },
      token
    );
  },

  async synthesizeSpeech(
    token: string,
    payload: { text: string; provider?: TTSProvider; language?: VoiceLanguage }
  ): Promise<TTSSynthesisResult> {
    const response = await fetch(`${getApiBaseUrl()}/voice/tts`, {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        Authorization: `Bearer ${token}`,
      },
      body: JSON.stringify(payload),
    });

    if (!response.ok) {
      throw new ApiClientError("Speech synthesis failed", response.status);
    }

    const blob = await response.blob();
    return {
      blob,
      providerUsed: response.headers.get("X-TTS-Provider-Used") || "unknown",
      voiceUsed: response.headers.get("X-TTS-Voice") || "default",
      fallbackTriggered: response.headers.get("X-TTS-Fallback") === "true",
      fallbackReason: response.headers.get("X-TTS-Fallback-Reason"),
    };
  },

  transcribeAudio(
    token: string,
    audioBlob: Blob,
    filename = "recording.webm"
  ): Promise<TranscriptionResponse> {
    const form = new FormData();
    form.append("file", audioBlob, filename);
    return requestJson(
      "/voice/transcribe",
      TranscriptionResponseSchema,
      {
        method: "POST",
        body: form,
      },
      token
    );
  },

  sendVoiceTurn(
    token: string,
    audioBlob: Blob,
    options?: {
      sessionId?: string | null;
      thinkingLevel?: "minimal" | "low" | "medium" | "high";
      includeAudio?: boolean;
      filename?: string;
    }
  ): Promise<VoiceTurnResponse> {
    const inferredExt = audioBlob.type.includes("wav") ? "command.wav" : "command.webm";
    const form = new FormData();
    form.append("file", audioBlob, options?.filename ?? inferredExt);
    if (options?.sessionId) {
      form.append("session_id", options.sessionId);
    }
    if (options?.thinkingLevel) {
      form.append("thinking_level", options.thinkingLevel);
    }
    if (options?.includeAudio) {
      form.append("include_audio", "true");
    }
    return requestJson(
      "/voice/turn",
      VoiceTurnResponseSchema,
      {
        method: "POST",
        body: form,
      },
      token
    );
  },

  sendDirectAudioTurn(
    token: string,
    audioBlob: Blob,
    options?: {
      sessionId?: string | null;
      thinkingLevel?: "minimal" | "low" | "medium" | "high";
      includeAudio?: boolean;
      filename?: string;
    }
  ): Promise<VoiceTurnResponse> {
    const inferredExt = audioBlob.type.includes("wav")
      ? "command.wav"
      : audioBlob.type.includes("mp4")
        ? "command.m4a"
        : "command.webm";
    const form = new FormData();
    form.append("file", audioBlob, options?.filename ?? inferredExt);
    if (options?.sessionId) {
      form.append("session_id", options.sessionId);
    }
    form.append("thinking_level", options?.thinkingLevel ?? "low");
    form.append("include_audio", options?.includeAudio === false ? "false" : "true");
    return requestJson(
      "/voice/audio-turn",
      VoiceTurnResponseSchema,
      {
        method: "POST",
        body: form,
      },
      token
    );
  },

  listDevices(token: string): Promise<DeviceItem[]> {
    return requestJson("/devices", z.array(DeviceSchema), {}, token);
  },

  registerDevice(
    token: string,
    payload: {
      name: string;
      platform: "android" | "windows" | "web" | "macrodroid";
      capabilities: string[];
      webhook_url?: string;
    }
  ): Promise<DeviceRegisterResponse> {
    return requestJson(
      "/devices/register",
      DeviceRegisterResponseSchema,
      {
        method: "POST",
        body: JSON.stringify(payload),
      },
      token
    );
  },

  listBridges(token: string): Promise<BridgeItem[]> {
    return requestJson("/bridge", z.array(BridgeSchema), {}, token);
  },

  registerBridge(
    token: string,
    payload: { name: string; hostname?: string }
  ): Promise<BridgeRegisterResponse> {
    return requestJson(
      "/bridge/register",
      BridgeRegisterResponseSchema,
      {
        method: "POST",
        body: JSON.stringify(payload),
      },
      token
    );
  },

  async deleteBridge(token: string, bridgeId: string): Promise<void> {
    const response = await fetch(`${getApiBaseUrl()}/bridge/${bridgeId}`, {
      method: "DELETE",
      headers: { Authorization: `Bearer ${token}` },
    });
    if (!response.ok) {
      throw new ApiClientError("Failed to delete bridge", response.status);
    }
  },

  getGoogleStatus(token: string): Promise<GoogleStatus> {
    return requestJson("/google/status", GoogleStatusSchema, {}, token);
  },

  getGoogleAuthUrl(token: string): Promise<GoogleAuthUrlResponse> {
    return requestJson("/google/auth/url", GoogleAuthUrlResponseSchema, {}, token);
  },

  disconnectGoogle(token: string): Promise<GoogleStatus> {
    return requestJson("/google/disconnect", GoogleStatusSchema, { method: "POST" }, token);
  },
};
