import { z } from "zod";

export const TTSProviderSchema = z.enum(["auto", "elevenlabs", "edge_tts"]);
export type TTSProvider = z.infer<typeof TTSProviderSchema>;

export const VoiceLanguageSchema = z.enum(["auto", "en", "bn"]);
export type VoiceLanguage = z.infer<typeof VoiceLanguageSchema>;

export const VoiceInputModeSchema = z.enum(["gemini_direct", "web_speech"]);
export type VoiceInputMode = z.infer<typeof VoiceInputModeSchema>;

export const UserPreferencesSchema = z.object({
  tts_provider: TTSProviderSchema,
  language: VoiceLanguageSchema,
  auto_speak: z.boolean(),
  voice_input_mode: VoiceInputModeSchema.default("gemini_direct"),
});
export type UserPreferences = z.infer<typeof UserPreferencesSchema>;

export const UserProfileSchema = z.object({
  user_id: z.string(),
  username: z.string(),
  has_pin: z.boolean(),
  preferences: UserPreferencesSchema,
  created_at: z.string(),
});
export type UserProfile = z.infer<typeof UserProfileSchema>;

export const AuthStatusSchema = z.object({
  initialized: z.boolean(),
});

export const TokenResponseSchema = z.object({
  access_token: z.string(),
  token_type: z.literal("bearer"),
  expires_at: z.string(),
  user: UserProfileSchema,
});
export type TokenResponse = z.infer<typeof TokenResponseSchema>;

export const SetupFormSchema = z.object({
  username: z
    .string()
    .trim()
    .min(3, "Username must be at least 3 characters")
    .max(40)
    .regex(/^[a-zA-Z0-9 _-]+$/, "Use letters, numbers, spaces, '_' or '-' only"),
  password: z.string().min(8, "Password must be at least 8 characters").max(128),
  pin: z
    .string()
    .trim()
    .regex(/^(\d{4,8})?$/, "PIN must be 4-8 digits (or leave blank)")
    .optional(),
});

export const LoginFormSchema = z
  .object({
    username: z.string().trim().min(3, "Enter your username").max(40),
    password: z.string().optional(),
    pin: z.string().optional(),
  })
  .refine((v) => Boolean(v.password?.trim() || v.pin?.trim()), {
    message: "Enter your password or quick PIN",
  });

export const SessionSummarySchema = z.object({
  session_id: z.string(),
  title: z.string(),
  last_message_preview: z.string(),
  created_at: z.string(),
  updated_at: z.string(),
});
export type SessionSummary = z.infer<typeof SessionSummarySchema>;

export const ChatMessageSchema = z.object({
  message_id: z.string(),
  session_id: z.string(),
  role: z.enum(["user", "assistant", "tool", "system"]),
  content: z.string(),
  tool_name: z.string().nullable().optional(),
  approval_id: z.string().nullable().optional(),
  metadata: z.record(z.string(), z.unknown()).default({}),
  created_at: z.string(),
});
export type ChatMessage = z.infer<typeof ChatMessageSchema>;

export const ApprovalRequestSchema = z.object({
  approval_id: z.string(),
  session_id: z.string(),
  tool_name: z.string(),
  tool_args: z.record(z.string(), z.unknown()),
  description: z.string(),
  risk_level: z.enum(["low", "medium", "high"]),
  status: z.enum(["pending", "approved", "rejected"]),
  decision_note: z.string().nullable().optional(),
  created_at: z.string(),
  resolved_at: z.string().nullable().optional(),
});
export type ApprovalRequest = z.infer<typeof ApprovalRequestSchema>;

export const AgentActivitySchema = z.object({
  event_id: z.string(),
  session_id: z.string(),
  event_type: z.enum([
    "thinking",
    "tool_started",
    "tool_completed",
    "approval_required",
    "approval_resolved",
    "assistant_message",
    "device_status",
    "error",
  ]),
  title: z.string(),
  detail: z.record(z.string(), z.unknown()).default({}),
  status: z.enum(["info", "running", "awaiting_approval", "success", "rejected", "error"]),
  created_at: z.string(),
});
export type AgentActivity = z.infer<typeof AgentActivitySchema>;

export const ChatTurnResponseSchema = z.object({
  session_id: z.string(),
  status: z.enum(["completed", "awaiting_approval"]),
  assistant_message: ChatMessageSchema.nullable().optional(),
  pending_approvals: z.array(ApprovalRequestSchema),
  activities: z.array(AgentActivitySchema),
});
export type ChatTurnResponse = z.infer<typeof ChatTurnResponseSchema>;

export const ApprovalDecisionResponseSchema = z.object({
  approval: ApprovalRequestSchema,
  turn_result: ChatTurnResponseSchema,
});
export type ApprovalDecisionResponse = z.infer<typeof ApprovalDecisionResponseSchema>;

export const MemoryCategorySchema = z.enum([
  "preference",
  "personal",
  "work",
  "health",
  "project",
  "general",
]);
export type MemoryCategory = z.infer<typeof MemoryCategorySchema>;

export const MemoryItemSchema = z.object({
  memory_id: z.string(),
  fact: z.string(),
  category: MemoryCategorySchema,
  score: z.number().nullable().optional(),
  created_at: z.string(),
});
export type MemoryItem = z.infer<typeof MemoryItemSchema>;

export const MemorySearchResponseSchema = z.object({
  items: z.array(MemoryItemSchema),
  search_mode: z.enum(["atlas_vector_search", "local_cosine_fallback"]),
});
export type MemorySearchResponse = z.infer<typeof MemorySearchResponseSchema>;

export const TranscriptionResponseSchema = z.object({
  text: z.string(),
  detected_language: z.string(),
  model_used: z.string(),
  provider: z.literal("gemini"),
});
export type TranscriptionResponse = z.infer<typeof TranscriptionResponseSchema>;

export const VoiceTurnResponseSchema = z.object({
  transcript: z.string(),
  detected_language: z.string(),
  model_used: z.string(),
  turn_result: ChatTurnResponseSchema.nullable().optional(),
  audio_base64: z.string().nullable().optional(),
  audio_content_type: z.string().nullable().optional(),
  tts_provider_used: z.string().nullable().optional(),
});
export type VoiceTurnResponse = z.infer<typeof VoiceTurnResponseSchema>;

export const DeviceSchema = z.object({
  device_id: z.string(),
  name: z.string(),
  platform: z.enum(["android", "windows", "web", "macrodroid"]),
  capabilities: z.array(z.string()),
  webhook_url: z.string().nullable().optional(),
  status: z.enum(["online", "offline"]),
  last_seen_at: z.string().nullable().optional(),
  created_at: z.string(),
});
export type DeviceItem = z.infer<typeof DeviceSchema>;

export const DeviceRegisterResponseSchema = z.object({
  device: DeviceSchema,
  device_token: z.string(),
  websocket_path: z.string(),
});
export type DeviceRegisterResponse = z.infer<typeof DeviceRegisterResponseSchema>;

export const BridgeSchema = z.object({
  bridge_id: z.string(),
  name: z.string(),
  hostname: z.string().nullable().optional(),
  capabilities: z.array(z.string()),
  status: z.enum(["online", "offline"]),
  last_seen_at: z.string().nullable().optional(),
  created_at: z.string(),
});
export type BridgeItem = z.infer<typeof BridgeSchema>;

export const BridgeRegisterResponseSchema = z.object({
  bridge: BridgeSchema,
  bridge_token: z.string(),
  websocket_path: z.string(),
});
export type BridgeRegisterResponse = z.infer<typeof BridgeRegisterResponseSchema>;

export const HealthResponseSchema = z.object({
  status: z.string(),
  model: z.string(),
  embedding_model: z.string(),
  db_connected: z.boolean(),
  tools_registered: z.number(),
});
export type HealthResponse = z.infer<typeof HealthResponseSchema>;

export const GoogleStatusSchema = z.object({
  configured: z.boolean(),
  connected: z.boolean(),
  email: z.string().nullable().optional(),
  name: z.string().nullable().optional(),
  project_id: z.string().nullable().optional(),
  scopes: z.array(z.string()).default([]),
  expires_at: z.string().nullable().optional(),
  has_refresh_token: z.boolean().default(false),
});
export type GoogleStatus = z.infer<typeof GoogleStatusSchema>;

export const GoogleAuthUrlResponseSchema = z.object({
  auth_url: z.string(),
  redirect_uri: z.string(),
});
export type GoogleAuthUrlResponse = z.infer<typeof GoogleAuthUrlResponseSchema>;
