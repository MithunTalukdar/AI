"use client";

import {
  Code2,
  Cpu,
  Mail,
  MessageCircle,
  Sparkles,
} from "lucide-react";

interface ConnectedModulesCardProps {
  bridgeOnlineCount: number;
  toolsCount: number;
  pendingApprovalsCount: number;
  uptimeLabel: string;
  voiceEngineLabel: string;
  apiOptimal: boolean;
  onOpenSettings: () => void;
  onOpenActivity: () => void;
  onPrefillCommand: (draft: string) => void;
}

export function ConnectedModulesCard({
  bridgeOnlineCount,
  toolsCount,
  pendingApprovalsCount,
  uptimeLabel,
  voiceEngineLabel,
  apiOptimal,
  onOpenSettings,
  onOpenActivity,
  onPrefillCommand,
}: ConnectedModulesCardProps) {
  const modules = [
    {
      id: "vscode",
      label: "VS Code Agent",
      status: bridgeOnlineCount > 0 ? "Online" : "Standby",
      live: bridgeOnlineCount > 0,
      icon: Code2,
      iconColor: "text-sky-400",
      onClick: () =>
        bridgeOnlineCount > 0
          ? onPrefillCommand("Delegate a coding task to my local Antigravity workspace: ")
          : onOpenSettings(),
    },
    {
      id: "pwa",
      label: "Antigravity PWA",
      status: "Active",
      live: true,
      icon: Sparkles,
      iconColor: "text-cyan-300",
      onClick: () => onPrefillCommand("Summarize what tools and modules are currently active."),
    },
    {
      id: "gmail",
      label: "Gmail Orchestrator",
      status: "Standby",
      live: false,
      icon: Mail,
      iconColor: "text-sky-300",
      onClick: () => onPrefillCommand("Gmail connector status check (Visual HUD module)"),
    },
    {
      id: "whatsapp",
      label: "WhatsApp Bridge",
      status: "Standby",
      live: false,
      icon: MessageCircle,
      iconColor: "text-emerald-400",
      onClick: () => onPrefillCommand("WhatsApp bridge status check (Visual HUD module)"),
    },
    {
      id: "system",
      label: "System Control",
      status: pendingApprovalsCount > 0 ? `${pendingApprovalsCount} Pending` : `${toolsCount} Tools`,
      live: true,
      icon: Cpu,
      iconColor: "text-cyan-400",
      onClick: onOpenActivity,
    },
  ];

  return (
    <aside className="hud-glass-panel hud-side-glow flex w-full flex-col gap-3 rounded-2xl p-4 text-xs">
      <div className="flex items-center justify-between border-b border-cyan-500/20 pb-2.5">
        <h2 className="font-mono text-[11px] font-semibold uppercase tracking-[0.18em] text-cyan-200">
          Connected Modules
        </h2>
        <span className="font-mono text-[10px] text-cyan-300/80">
          {bridgeOnlineCount > 0 ? "BRIDGE LINKED" : "CORE READY"}
        </span>
      </div>

      <div className="space-y-2">
        {modules.map((mod) => {
          const Icon = mod.icon;
          return (
            <button
              key={mod.id}
              type="button"
              onClick={mod.onClick}
              className="hud-glass-item group flex w-full items-center justify-between gap-2 rounded-xl px-3 py-2 text-left transition hover:border-cyan-400/55 hover:bg-cyan-500/10"
            >
              <span className="flex min-w-0 items-center gap-2.5">
                <Icon className={`h-4 w-4 shrink-0 ${mod.iconColor}`} />
                <span className="truncate text-xs font-medium text-slate-100 group-hover:text-cyan-100">
                  {mod.label}
                </span>
              </span>
              <span
                className={`shrink-0 rounded-full border px-2 py-0.5 font-mono text-[9px] uppercase tracking-wide ${
                  mod.live
                    ? "border-emerald-400/40 bg-emerald-500/10 text-emerald-300"
                    : "border-cyan-500/20 bg-slate-900/70 text-slate-400"
                }`}
              >
                {mod.status}
              </span>
            </button>
          );
        })}
      </div>

      <div className="mt-1 space-y-1.5 border-t border-cyan-500/15 pt-3 font-mono text-[11px]">
        <div className="flex items-center justify-between">
          <span className="text-slate-400">Uptime:</span>
          <span className="font-semibold text-cyan-100">{uptimeLabel}</span>
        </div>
        <div className="flex items-center justify-between">
          <span className="text-slate-400">Voice Engine:</span>
          <span className="font-semibold text-cyan-300">{voiceEngineLabel}</span>
        </div>
        <div className="flex items-center justify-between">
          <span className="text-slate-400">API Status:</span>
          <span className={`font-semibold ${apiOptimal ? "text-emerald-300" : "text-amber-300"}`}>
            {apiOptimal ? "Optimal" : "Reconnecting"}
          </span>
        </div>
      </div>
    </aside>
  );
}
