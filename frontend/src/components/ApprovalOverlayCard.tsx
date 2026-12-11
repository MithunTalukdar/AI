"use client";

import { CheckCircle2, Mic, ShieldAlert, XCircle } from "lucide-react";
import type { ApprovalRequest } from "@/lib/schemas";

interface ApprovalOverlayCardProps {
  approval: ApprovalRequest;
  resolving: boolean;
  voiceListening: boolean;
  onDecision: (approvalId: string, decision: "approve" | "reject", reason?: string) => void;
}

const RISK_CLASSES: Record<ApprovalRequest["risk_level"], string> = {
  low: "border-emerald-500/40 bg-emerald-500/10 text-emerald-300",
  medium: "border-amber-500/40 bg-amber-500/10 text-amber-300",
  high: "border-rose-500/40 bg-rose-500/10 text-rose-300",
};

export function ApprovalOverlayCard({
  approval,
  resolving,
  voiceListening,
  onDecision,
}: ApprovalOverlayCardProps) {
  return (
    <div className="w-full max-w-lg rounded-2xl border border-amber-400/45 bg-slate-950/85 p-4 shadow-[0_0_40px_rgba(245,158,11,0.18)] backdrop-blur-xl">
      <div className="flex items-start justify-between gap-3">
        <div className="flex items-start gap-2.5">
          <div className="mt-0.5 rounded-lg border border-amber-400/40 bg-amber-500/15 p-1.5 text-amber-300">
            <ShieldAlert className="h-4 w-4" />
          </div>
          <div>
            <p className="font-mono text-xs font-semibold uppercase tracking-wider text-amber-300">
              Authorization Required
            </p>
            <p className="mt-0.5 font-mono text-xs text-cyan-300">{approval.tool_name}</p>
          </div>
        </div>
        <span
          className={`shrink-0 rounded-md border px-2 py-0.5 font-mono text-[10px] uppercase ${
            RISK_CLASSES[approval.risk_level]
          }`}
        >
          {approval.risk_level} risk
        </span>
      </div>

      <p className="mt-2 text-xs text-slate-300">{approval.description}</p>

      <pre className="mt-2.5 max-h-24 overflow-auto rounded-xl border border-slate-800 bg-slate-900/90 p-2.5 font-mono text-[11px] text-cyan-200/90">
        {JSON.stringify(approval.tool_args, null, 2)}
      </pre>

      <div className="mt-3 flex flex-wrap items-center justify-between gap-2">
        <span className="inline-flex items-center gap-1.5 font-mono text-[11px] text-cyan-300/90">
          <Mic className={`h-3.5 w-3.5 ${voiceListening ? "animate-pulse text-emerald-300" : ""}`} />
          {voiceListening
            ? "Listening: say 'Approve' or 'Cancel'"
            : "Tap or say 'Approve' / 'Cancel'"}
        </span>

        <div className="flex items-center gap-2">
          <button
            type="button"
            disabled={resolving}
            onClick={() => onDecision(approval.approval_id, "reject", "Declined by owner.")}
            className="inline-flex items-center gap-1.5 rounded-xl border border-rose-500/50 bg-rose-500/15 px-3.5 py-2 text-xs font-semibold text-rose-200 transition hover:bg-rose-500/25 disabled:opacity-50"
          >
            <XCircle className="h-3.5 w-3.5" />
            Cancel
          </button>
          <button
            type="button"
            disabled={resolving}
            onClick={() => onDecision(approval.approval_id, "approve")}
            className="inline-flex items-center gap-1.5 rounded-xl bg-emerald-500 px-4 py-2 text-xs font-semibold text-slate-950 transition hover:bg-emerald-400 disabled:opacity-50"
          >
            <CheckCircle2 className="h-3.5 w-3.5" />
            {resolving ? "Running..." : "Approve"}
          </button>
        </div>
      </div>
    </div>
  );
}
