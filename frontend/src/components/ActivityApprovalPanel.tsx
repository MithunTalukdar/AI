"use client";

import { useState } from "react";
import {
  Activity,
  AlertTriangle,
  CheckCircle2,
  Cpu,
  ShieldAlert,
  Wrench,
  XCircle,
} from "lucide-react";
import type { AgentActivity, ApprovalRequest } from "@/lib/schemas";

interface ActivityApprovalPanelProps {
  pendingApprovals: ApprovalRequest[];
  activities: AgentActivity[];
  resolvingId: string | null;
  onDecision: (approvalId: string, decision: "approve" | "reject", reason?: string) => Promise<void>;
}

const RISK_BADGE_STYLES: Record<ApprovalRequest["risk_level"], string> = {
  low: "border-emerald-500/40 bg-emerald-500/10 text-emerald-300",
  medium: "border-amber-500/40 bg-amber-500/10 text-amber-300",
  high: "border-rose-500/40 bg-rose-500/10 text-rose-300",
};

export function ActivityApprovalPanel({
  pendingApprovals,
  activities,
  resolvingId,
  onDecision,
}: ActivityApprovalPanelProps) {
  const [reasons, setReasons] = useState<Record<string, string>>({});

  return (
    <aside className="flex h-full flex-col overflow-hidden rounded-2xl border border-slate-800/90 bg-slate-950/75 backdrop-blur-xl">
      <div className="flex items-center justify-between border-b border-slate-800/80 px-4 py-3">
        <div className="flex items-center gap-2">
          <Activity className="h-4 w-4 text-cyan-400" />
          <h2 className="font-mono text-xs font-semibold uppercase tracking-wider text-slate-200">
            Agent Activity & Approvals
          </h2>
        </div>
        {pendingApprovals.length > 0 && (
          <span className="inline-flex items-center gap-1 rounded-full border border-amber-400/50 bg-amber-500/15 px-2 py-0.5 font-mono text-[11px] font-medium text-amber-300">
            <ShieldAlert className="h-3 w-3" />
            {pendingApprovals.length} pending
          </span>
        )}
      </div>

      <div className="flex-1 space-y-4 overflow-y-auto p-4">
        {/* Human-in-the-Loop Pending Approvals */}
        {pendingApprovals.length > 0 && (
          <section className="space-y-3">
            <p className="font-mono text-[11px] uppercase tracking-widest text-amber-300">
              Action Approval Required
            </p>
            {pendingApprovals.map((approval) => {
              const busy = resolvingId === approval.approval_id;
              const note = reasons[approval.approval_id] ?? "";
              return (
                <div
                  key={approval.approval_id}
                  className="rounded-xl border border-amber-500/40 bg-slate-900/95 p-3.5 shadow-lg shadow-amber-950/20"
                >
                  <div className="flex items-start justify-between gap-2">
                    <div>
                      <p className="font-mono text-xs font-semibold text-cyan-300">
                        {approval.tool_name}
                      </p>
                      <p className="mt-1 text-xs text-slate-300">{approval.description}</p>
                    </div>
                    <span
                      className={`shrink-0 rounded-md border px-1.5 py-0.5 font-mono text-[10px] uppercase ${
                        RISK_BADGE_STYLES[approval.risk_level]
                      }`}
                    >
                      {approval.risk_level} risk
                    </span>
                  </div>

                  <pre className="mt-2.5 max-h-36 overflow-auto rounded-lg border border-slate-800 bg-slate-950 p-2.5 font-mono text-[11px] text-cyan-200/90">
                    {JSON.stringify(approval.tool_args, null, 2)}
                  </pre>

                  <input
                    type="text"
                    placeholder="Optional note / reason if rejecting..."
                    value={note}
                    disabled={busy}
                    onChange={(e) =>
                      setReasons((prev) => ({
                        ...prev,
                        [approval.approval_id]: e.target.value,
                      }))
                    }
                    className="mt-2.5 w-full rounded-lg border border-slate-700/80 bg-slate-950/90 px-2.5 py-1.5 text-xs text-slate-200 placeholder-slate-500 outline-none focus:border-cyan-400"
                  />

                  <div className="mt-3 grid grid-cols-2 gap-2">
                    <button
                      type="button"
                      disabled={busy}
                      onClick={() => onDecision(approval.approval_id, "approve")}
                      className="flex items-center justify-center gap-1.5 rounded-lg bg-emerald-500 px-3 py-2 text-xs font-semibold text-slate-950 transition hover:bg-emerald-400 disabled:opacity-50"
                    >
                      <CheckCircle2 className="h-3.5 w-3.5" />
                      {busy ? "Working..." : "Approve"}
                    </button>
                    <button
                      type="button"
                      disabled={busy}
                      onClick={() =>
                        onDecision(approval.approval_id, "reject", note.trim() || undefined)
                      }
                      className="flex items-center justify-center gap-1.5 rounded-lg border border-rose-500/50 bg-rose-500/15 px-3 py-2 text-xs font-semibold text-rose-200 transition hover:bg-rose-500/25 disabled:opacity-50"
                    >
                      <XCircle className="h-3.5 w-3.5" />
                      Reject
                    </button>
                  </div>
                </div>
              );
            })}
          </section>
        )}

        {/* Live Telemetry Timeline */}
        <section className="space-y-2">
          <p className="font-mono text-[11px] uppercase tracking-widest text-slate-400">
            Execution Telemetry
          </p>

          {activities.length === 0 ? (
            <div className="rounded-xl border border-dashed border-slate-800 p-5 text-center text-xs text-slate-500">
              Send a message or voice command to observe Gemini 4 Hydrogen reasoning and tool
              calls live.
            </div>
          ) : (
            <div className="space-y-2">
              {[...activities].reverse().slice(0, 35).map((evt) => (
                <div
                  key={evt.event_id}
                  className="rounded-xl border border-slate-800/80 bg-slate-900/60 px-3 py-2.5 text-xs"
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="flex items-center gap-1.5 font-medium text-slate-200">
                      <EventIcon status={evt.status} eventType={evt.event_type} />
                      {evt.title}
                    </span>
                    <span className="shrink-0 font-mono text-[10px] text-slate-500">
                      {new Date(evt.created_at).toLocaleTimeString([], {
                        hour: "2-digit",
                        minute: "2-digit",
                        second: "2-digit",
                      })}
                    </span>
                  </div>
                  {Object.keys(evt.detail).length > 0 && evt.event_type !== "assistant_message" && (
                    <details className="mt-1.5">
                      <summary className="cursor-pointer font-mono text-[10px] text-cyan-400/80 hover:text-cyan-300">
                        Inspect payload
                      </summary>
                      <pre className="mt-1 max-h-28 overflow-auto rounded bg-slate-950 p-2 font-mono text-[10px] text-slate-300">
                        {JSON.stringify(evt.detail, null, 2)}
                      </pre>
                    </details>
                  )}
                </div>
              ))}
            </div>
          )}
        </section>
      </div>
    </aside>
  );
}

function EventIcon({
  status,
  eventType,
}: {
  status: AgentActivity["status"];
  eventType: AgentActivity["event_type"];
}) {
  if (status === "awaiting_approval") {
    return <AlertTriangle className="h-3.5 w-3.5 text-amber-400" />;
  }
  if (status === "rejected" || status === "error") {
    return <XCircle className="h-3.5 w-3.5 text-rose-400" />;
  }
  if (status === "success") {
    return <CheckCircle2 className="h-3.5 w-3.5 text-emerald-400" />;
  }
  if (eventType === "thinking") {
    return <Cpu className="h-3.5 w-3.5 animate-pulse text-cyan-400" />;
  }
  return <Wrench className="h-3.5 w-3.5 text-sky-400" />;
}
