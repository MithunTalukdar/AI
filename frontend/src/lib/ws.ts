import { z } from "zod";
import { getWsUrl } from "./api";
import { AgentActivitySchema, ChatMessageSchema, type AgentActivity, type ChatMessage } from "./schemas";

const WsIncomingSchema = z.discriminatedUnion("type", [
  z.object({ type: z.literal("connected"), user_id: z.string() }),
  z.object({ type: z.literal("pong") }),
  z.object({ type: z.literal("agent_activity"), data: AgentActivitySchema }),
  z.object({
    type: z.literal("device_status"),
    data: z.object({ device_id: z.string(), status: z.enum(["online", "offline"]) }),
  }),
  z.object({
    type: z.literal("bridge_status"),
    data: z.object({ bridge_id: z.string(), status: z.enum(["online", "offline"]) }),
  }),
  z.object({
    type: z.literal("device_action_ack"),
    data: z.record(z.string(), z.unknown()),
  }),
]);

export interface WsHandlers {
  onStatusChange?: (connected: boolean) => void;
  onBridgeStatus?: (data: { bridge_id: string; status: "online" | "offline" }) => void;
  onActivity?: (activity: AgentActivity) => void;
  onAssistantPush?: (message: ChatMessage) => void;
}

export class JarvisSocketClient {
  private ws: WebSocket | null = null;
  private reconnectTimer: ReturnType<typeof setTimeout> | null = null;
  private pingTimer: ReturnType<typeof setInterval> | null = null;
  private closedByClient = false;
  private attempt = 0;

  constructor(
    private readonly token: string,
    private readonly handlers: WsHandlers
  ) {}

  public connect(): void {
    this.closedByClient = false;
    this.openSocket();
  }

  public disconnect(): void {
    this.closedByClient = true;
    this.clearTimers();
    if (this.ws) {
      this.ws.close(1000, "Client disconnect");
      this.ws = null;
    }
    this.handlers.onStatusChange?.(false);
  }

  private openSocket(): void {
    const ws = new WebSocket(getWsUrl());
    this.ws = ws;

    ws.onopen = () => {
      this.attempt = 0;
      ws.send(JSON.stringify({ type: "auth", token: this.token }));
      this.startPing();
    };

    ws.onmessage = (event) => {
      try {
        const raw: unknown = JSON.parse(String(event.data));
        const parsed = WsIncomingSchema.safeParse(raw);
        if (!parsed.success) {
          return;
        }
        const msg = parsed.data;
        if (msg.type === "connected") {
          this.handlers.onStatusChange?.(true);
          return;
        }
        if (msg.type === "bridge_status") {
          this.handlers.onBridgeStatus?.(msg.data);
          return;
        }
        if (msg.type === "agent_activity") {
          this.handlers.onActivity?.(msg.data);
          if (msg.data.event_type === "assistant_message" && msg.data.detail.message) {
            const parsedMsg = ChatMessageSchema.safeParse(msg.data.detail.message);
            if (parsedMsg.success) {
              this.handlers.onAssistantPush?.(parsedMsg.data);
            }
          }
        }
      } catch {
        // Ignore malformed frame safely
      }
    };

    ws.onclose = () => {
      this.clearTimers();
      this.handlers.onStatusChange?.(false);
      if (!this.closedByClient) {
        const delayMs = Math.min(1000 * 2 ** this.attempt, 15000);
        this.attempt += 1;
        this.reconnectTimer = setTimeout(() => this.openSocket(), delayMs);
      }
    };

    ws.onerror = () => {
      ws.close();
    };
  }

  private startPing(): void {
    this.clearPing();
    this.pingTimer = setInterval(() => {
      if (this.ws && this.ws.readyState === WebSocket.OPEN) {
        this.ws.send(JSON.stringify({ type: "ping" }));
      }
    }, 25000);
  }

  private clearPing(): void {
    if (this.pingTimer) {
      clearInterval(this.pingTimer);
      this.pingTimer = null;
    }
  }

  private clearTimers(): void {
    this.clearPing();
    if (this.reconnectTimer) {
      clearTimeout(this.reconnectTimer);
      this.reconnectTimer = null;
    }
  }
}
