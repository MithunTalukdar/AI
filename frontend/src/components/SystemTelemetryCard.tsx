"use client";

import { useEffect, useRef } from "react";
import type { OrbState } from "@/components/JarvisOrb";

interface SystemTelemetryCardProps {
  orbState: OrbState;
  analyser: AnalyserNode | null;
  wsConnected: boolean;
  dbConnected: boolean;
  latencyMs: number | null;
  networkLabel: string;
}

export function SystemTelemetryCard({
  orbState,
  analyser,
  wsConnected,
  dbConnected,
  latencyMs,
  networkLabel,
}: SystemTelemetryCardProps) {
  const waveCanvasRef = useRef<HTMLCanvasElement | null>(null);
  const analyserRef = useRef<AnalyserNode | null>(analyser);
  const stateRef = useRef<OrbState>(orbState);

  useEffect(() => {
    analyserRef.current = analyser;
  }, [analyser]);

  useEffect(() => {
    stateRef.current = orbState;
  }, [orbState]);

  useEffect(() => {
    const canvas = waveCanvasRef.current;
    if (!canvas) return;
    const ctx = canvas.getContext("2d");
    if (!ctx) return;

    let rafId = 0;
    let freqData = new Uint8Array(64);

    const draw = (ts: number) => {
      const dpr = Math.min(window.devicePixelRatio || 1, 2);
      const w = canvas.clientWidth || 220;
      const h = canvas.clientHeight || 44;
      const pw = Math.round(w * dpr);
      const ph = Math.round(h * dpr);
      if (canvas.width !== pw || canvas.height !== ph) {
        canvas.width = pw;
        canvas.height = ph;
      }

      ctx.save();
      ctx.scale(dpr, dpr);
      ctx.clearRect(0, 0, w, h);

      const curAnalyser = analyserRef.current;
      const curState = stateRef.current;
      if (curAnalyser && (curState === "listening" || curState === "speaking")) {
        if (freqData.length !== curAnalyser.frequencyBinCount) {
          freqData = new Uint8Array(curAnalyser.frequencyBinCount);
        }
        curAnalyser.getByteFrequencyData(freqData);
      }

      const bars = 34;
      const midY = h / 2;
      const step = w / bars;
      const barW = Math.max(1.5, step * 0.48);

      for (let i = 0; i < bars; i += 1) {
        const taper = 1 - Math.abs((i - (bars - 1) / 2) / (bars / 2));
        let level = 0;
        if (curAnalyser && (curState === "listening" || curState === "speaking")) {
          const bin = Math.floor((i / bars) * (freqData.length * 0.6));
          level = (freqData[bin] ?? 0) / 255;
        } else if (curState === "thinking") {
          level = 0.25 + 0.3 * Math.abs(Math.sin(ts * 0.006 + i * 0.42));
        } else {
          level = 0.14 + 0.18 * Math.abs(Math.sin(ts * 0.0028 + i * 0.36));
        }

        const amp = Math.max(2, (level * 0.85 + 0.06) * (h * 0.45) * (0.35 + taper * 0.78));
        const x = i * step + (step - barW) / 2;
        ctx.fillStyle = `rgba(56, 224, 255, ${0.34 + Math.min(0.65, level * 0.72 + taper * 0.2)})`;
        ctx.beginPath();
        ctx.roundRect(x, midY - amp, barW, amp * 2, barW / 2);
        ctx.fill();
      }

      ctx.restore();
      rafId = requestAnimationFrame(draw);
    };

    rafId = requestAnimationFrame(draw);
    return () => cancelAnimationFrame(rafId);
  }, []);

  const cpuPercent =
    orbState === "thinking" ? 36 : orbState === "listening" || orbState === "speaking" ? 26 : 18;
  const gpuPercent = orbState === "speaking" ? 34 : orbState === "thinking" ? 31 : 24;
  const latencyValue = latencyMs ?? null;
  const latencyBarPercent =
    latencyValue === null ? 8 : Math.min(92, Math.max(12, Math.round(latencyValue / 1.5)));
  const syncPercent = wsConnected && dbConnected ? "98.4%" : wsConnected ? "74.0%" : "0.0%";

  const equalizerBars = [42, 68, 52, 86, 64, 94, 58, 78, 90, 62, 82, 48, 72, 88];

  return (
    <aside className="hud-glass-panel hud-side-glow flex w-full flex-col gap-4 rounded-2xl p-4 text-xs">
      <div className="flex items-center justify-between border-b border-cyan-500/20 pb-2.5">
        <h2 className="font-mono text-[11px] font-semibold uppercase tracking-[0.18em] text-cyan-200">
          System Telemetry
        </h2>
        <span
          className={`h-2 w-2 rounded-full ${
            wsConnected
              ? "bg-cyan-400 shadow-[0_0_8px_#22d3ee]"
              : "bg-amber-400 shadow-[0_0_8px_#fbbf24]"
          }`}
        />
      </div>

      {/* Live Real-Time Audio */}
      <div>
        <div className="mb-1.5 flex items-center justify-between font-mono text-[10px] uppercase tracking-wider text-slate-400">
          <span>Live Real-Time Audio</span>
          <span className="text-cyan-300/80">{orbState.toUpperCase()}</span>
        </div>
        <div className="rounded-xl border border-cyan-500/15 bg-slate-950/55 px-2.5 py-2">
          <canvas ref={waveCanvasRef} className="h-11 w-full" />
        </div>
      </div>

      {/* System Load */}
      <div className="space-y-2">
        <div className="flex items-center justify-between font-mono text-[10px] uppercase tracking-wider text-slate-400">
          <span>System Load</span>
          <span className="rounded border border-cyan-500/20 bg-cyan-500/5 px-1.5 py-0.5 text-[9px] text-cyan-300/75">
            CPU/GPU VISUAL
          </span>
        </div>

        <div className="grid grid-cols-[62px_1fr_36px] items-center gap-2 font-mono text-[10px]">
          <span className="text-slate-400">CPU:</span>
          <div className="h-1.5 overflow-hidden rounded-full bg-slate-800/90">
            <div
              style={{ width: `${cpuPercent}%` }}
              className="h-full rounded-full bg-gradient-to-r from-cyan-500 to-sky-300 shadow-[0_0_8px_rgba(34,211,238,0.65)] transition-all duration-500"
            />
          </div>
          <span className="text-right text-cyan-200">{cpuPercent}%</span>

          <span className="text-slate-400">GPU:</span>
          <div className="h-1.5 overflow-hidden rounded-full bg-slate-800/90">
            <div
              style={{ width: `${gpuPercent}%` }}
              className="h-full rounded-full bg-gradient-to-r from-sky-500 to-cyan-300 shadow-[0_0_8px_rgba(56,189,248,0.65)] transition-all duration-500"
            />
          </div>
          <span className="text-right text-cyan-200">{gpuPercent}%</span>

          <span className="text-slate-400">LATENCY:</span>
          <div className="h-1.5 overflow-hidden rounded-full bg-slate-800/90">
            <div
              style={{ width: `${latencyBarPercent}%` }}
              className="h-full rounded-full bg-gradient-to-r from-emerald-400 to-cyan-300 shadow-[0_0_8px_rgba(52,211,153,0.6)] transition-all duration-500"
            />
          </div>
          <span className="text-right text-emerald-300">
            {latencyValue !== null ? `${latencyValue}ms` : "--"}
          </span>
        </div>
      </div>

      {/* Neural Sync */}
      <div className="flex items-end justify-between gap-3 border-t border-cyan-500/15 pt-3">
        <div>
          <p className="font-mono text-[10px] uppercase tracking-wider text-slate-400">
            Neural Sync:
          </p>
          <p className="mt-0.5 font-mono text-sm font-semibold text-cyan-200">{syncPercent}</p>
        </div>
        <div className="flex h-7 items-end gap-[3px]">
          {equalizerBars.map((heightPct, idx) => (
            <span
              key={idx}
              style={{
                height: wsConnected ? `${heightPct}%` : "20%",
              }}
              className="w-1 rounded-t-sm bg-gradient-to-t from-cyan-500/70 to-sky-300 transition-all duration-500"
            />
          ))}
        </div>
      </div>

      {/* Local Network */}
      <div className="border-t border-cyan-500/15 pt-2.5 font-mono text-[10px]">
        <p className="uppercase tracking-wider text-slate-400">Local Network:</p>
        <p className="mt-0.5 truncate font-semibold uppercase tracking-wide text-cyan-300">
          {networkLabel}
        </p>
      </div>
    </aside>
  );
}
