"use client";

import {
  Code2,
  Cpu,
  Layers,
  Mail,
  MessageCircle,
  Sparkles,
} from "lucide-react";
import type { AgentActivity } from "@/lib/schemas";

interface ConnectedModulesCardProps {
  bridgeOnlineCount: number;
  googleConnected?: boolean;
  toolsCount: number;
  pendingApprovalsCount: number;
  uptimeLabel: string;
  voiceEngineLabel: string;
  apiOptimal: boolean;
  wsConnected: boolean;
  latencyMs: number | null;
  activities: AgentActivity[];
  onOpenSettings: () => void;
  onVerifyGoogle?: () => void;
  onOpenActivity: () => void;
  onPrefillCommand: (draft: string) => void;
}

function formatLogTime(iso: string): string {
  try {
    const d = new Date(iso);
    return d.toLocaleTimeString([], {
      hour12: false,
      hour: "2-digit",
      minute: "2-digit",
      second: "2-digit",
    });
  } catch {
    return "--:--:--";
  }
}

export function ConnectedModulesCard({
  bridgeOnlineCount,
  googleConnected = false,
  toolsCount,
  pendingApprovalsCount,
  uptimeLabel,
  voiceEngineLabel,
  apiOptimal,
  wsConnected,
  latencyMs,
  activities,
  onOpenSettings,
  onVerifyGoogle,
  onOpenActivity,
  onPrefillCommand,
}: ConnectedModulesCardProps) {
  const syncPct = apiOptimal ? "98.4%" : wsConnected ? "76.0%" : "0.0%";
  const latencyLabel = latencyMs !== null ? `${latencyMs}ms` : "--";

  const secondaryModules = [
    {
      id: "gmail",
      label: "Gmail Orchestrator",
      status: googleConnected ? "Connected" : "Verify Google",
      live: googleConnected,
      icon: Mail,
      iconColor: "text-sky-300",
      onClick: () =>
        googleConnected
          ? onPrefillCommand("Check my unread emails and upcoming calendar events")
          : onVerifyGoogle
            ? onVerifyGoogle()
            : onOpenSettings(),
    },
    {
      id: "whatsapp",
      label: "WhatsApp Bridge",
      status: "Standby",
      live: false,
      icon: MessageCircle,
      iconColor: "text-emerald-400",
      onClick: () => onPrefillCommand("Check recent WhatsApp messages"),
    },
    {
      id: "system",
      label: "System Control",
      status:
        pendingApprovalsCount > 0
          ? `${pendingApprovalsCount} Pending`
          : `Ready (${toolsCount})`,
      live: true,
      icon: Cpu,
      iconColor: "text-cyan-300",
      onClick: onOpenActivity,
    },
  ];

  const recentLogs = activities.slice(-3).map((a) => ({
    id: a.event_id,
    time: formatLogTime(a.created_at),
    text: /gemini|hydrogen/i.test(a.title) ? "Neural core processing turn" : a.title,
  }));

  const logEntries =
    recentLogs.length > 0
      ? recentLogs
      : [
          {
            id: "boot-1",
            time: "ONLINE",
            text: `Neural core link engaged (${syncPct})`,
          },
          {
            id: "boot-2",
            time: wsConnected ? "SYNC" : "WAIT",
            text: `System tools armed: ${toolsCount} active modules`,
          },
          {
            id: "boot-3",
            time: "LOCAL",
            text: `Antigravity PWA: Live telemetry (${latencyLabel})`,
          },
        ];

  return (
    <aside className="hud-glass-panel hud-side-glow flex h-full max-h-[800px] w-full flex-col justify-between gap-2.5 overflow-y-auto rounded-2xl p-4 text-xs">
      {/* Header Row */}
      <div className="flex items-center justify-between gap-2 border-b border-cyan-500/20 pb-2.5">
        <h2 className="truncate font-mono text-[11px] font-semibold uppercase tracking-[0.16em] text-cyan-100">
          Connected Modules &amp; Hub
        </h2>
        <span className="shrink-0 rounded-full border border-cyan-400/35 bg-cyan-500/10 px-2.5 py-0.5 font-mono text-[10px] uppercase text-cyan-200">
          {bridgeOnlineCount > 0 ? "Bridge Linked" : "Core Ready"}
        </span>
      </div>

      {/* VS Code Agent */}
      <button
        type="button"
        onClick={() =>
          bridgeOnlineCount > 0
            ? onPrefillCommand("Delegate a coding task to my VS Code workspace: ")
            : onOpenSettings()
        }
        className="hud-glass-item group flex w-full items-center justify-between gap-2 rounded-xl px-3.5 py-2.5 text-left transition hover:border-cyan-400/50 hover:bg-cyan-500/10"
      >
        <span className="flex min-w-0 items-center gap-2.5">
          <Code2 className="h-4 w-4 shrink-0 text-sky-400" />
          <span className="truncate text-[13px] font-medium text-slate-100">VS Code Agent</span>
        </span>
        <span
          className={`shrink-0 rounded-md border px-2 py-0.5 font-mono text-[9.5px] uppercase tracking-wide ${
            bridgeOnlineCount > 0
              ? "border-emerald-400/45 bg-emerald-500/15 text-emerald-300"
              : "border-cyan-500/25 bg-slate-900/80 text-cyan-200/80"
          }`}
        >
          {bridgeOnlineCount > 0 ? "Online • Synced" : "Standby • Ready"}
        </span>
      </button>

      {/* Highlighted Hero Card: Antigravity PWA */}
      <div
        role="button"
        tabIndex={0}
        onClick={() => onPrefillCommand("Summarize active workspace status and tasks.")}
        onKeyDown={(e) => {
          if (e.key === "Enter" || e.key === " ") {
            e.preventDefault();
            onPrefillCommand("Summarize active workspace status and tasks.");
          }
        }}
        className="cursor-pointer rounded-xl border border-cyan-400/45 bg-gradient-to-br from-cyan-500/12 to-sky-950/50 p-3 shadow-[0_0_24px_rgba(34,211,238,0.1)] transition hover:border-cyan-300/70"
      >
        <div className="flex items-start justify-between gap-2">
          <div className="flex items-center gap-2.5">
            <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg border border-cyan-400/40 bg-cyan-500/15 text-cyan-300">
              <Sparkles className="h-4 w-4" />
            </div>
            <div>
              <p className="text-[13px] font-semibold text-slate-100">Antigravity PWA</p>
              <p className="font-mono text-[9.5px] uppercase tracking-wider text-cyan-300/85">
                Active • Neural Field Engaged • {syncPct}
              </p>
            </div>
          </div>
          <span className="shrink-0 rounded-md border border-emerald-400/45 bg-emerald-500/15 px-2 py-0.5 font-mono text-[9.5px] font-semibold uppercase text-emerald-300">
            Active
          </span>
        </div>

        <div className="mt-2.5 flex items-center justify-between gap-2 rounded-lg border border-cyan-500/20 bg-slate-950/60 px-3 py-2">
          <div className="flex min-w-0 items-center gap-2">
            <Layers className="h-4 w-4 shrink-0 text-cyan-400" />
            <div className="min-w-0">
              <p className="truncate font-mono text-[10.5px] text-slate-200">
                Holographic Vector HUD Grid
              </p>
              <p className="truncate font-mono text-[9.5px] text-slate-400">
                Live telemetry ping: {latencyLabel}
              </p>
            </div>
          </div>
          <span className="shrink-0 font-mono text-sm font-semibold tabular-nums text-cyan-200">
            {syncPct}
          </span>
        </div>
      </div>

      {/* Remaining Interactive Module Rows */}
      <div className="space-y-2">
        {secondaryModules.map((mod) => {
          const Icon = mod.icon;
          return (
            <button
              key={mod.id}
              type="button"
              onClick={mod.onClick}
              className="hud-glass-item group flex w-full items-center justify-between gap-2 rounded-xl px-3.5 py-2.5 text-left transition hover:border-cyan-400/50 hover:bg-cyan-500/10"
            >
              <span className="flex min-w-0 items-center gap-2.5">
                <Icon className={`h-4 w-4 shrink-0 ${mod.iconColor}`} />
                <span className="truncate text-[13px] font-medium text-slate-100 group-hover:text-cyan-100">
                  {mod.label}
                </span>
              </span>
              <span
                className={`shrink-0 rounded-md border px-2 py-0.5 font-mono text-[9.5px] uppercase ${
                  mod.live
                    ? "border-emerald-400/40 bg-emerald-500/10 text-emerald-300"
                    : "border-cyan-500/20 bg-slate-900/75 text-slate-400"
                }`}
              >
                {mod.status}
              </span>
            </button>
          );
        })}
      </div>

      {/* Live Hub Log / Status Terminal */}
      <div className="hud-sub-panel rounded-xl px-3 py-2.5">
        <p className="mb-1.5 font-mono text-[9.5px] uppercase tracking-wider text-slate-400">
          System Hub Log / Status
        </p>
        <div className="space-y-1 font-mono text-[10px] leading-snug">
          {logEntries.map((entry) => (
            <p key={entry.id} className="truncate text-slate-300">
              <span className="text-cyan-400/90">[{entry.time}]</span>{" "}
              <span className="text-slate-300">{entry.text}</span>
            </p>
          ))}
        </div>
      </div>

      {/* Footer Line */}
      <div className="flex flex-wrap items-center justify-between gap-1 border-t border-cyan-500/15 pt-2 font-mono text-[10px] text-slate-400">
        <span>
          Uptime: <span className="text-slate-200">{uptimeLabel}</span>
        </span>
        <span>
          Voice: <span className="text-cyan-300">{voiceEngineLabel}</span>
        </span>
        <span>
          API:{" "}
          <span className={apiOptimal ? "text-emerald-300" : "text-amber-300"}>
            {apiOptimal ? "Optimal" : "Sync"}
          </span>
        </span>
      </div>
    </aside>
  );
}
