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
  voiceActive: boolean;
}

const NN_LAYERS = [
  [12, 28, 44],
  [8, 22, 34, 48],
  [8, 22, 34, 48],
  [14, 28, 42],
];
const NN_X = [12, 38, 66, 92];

const SEGMENT_COLS = [6, 4, 7, 5, 3, 6, 5, 4];

export function SystemTelemetryCard({
  orbState,
  analyser,
  wsConnected,
  dbConnected,
  latencyMs,
  networkLabel,
  voiceActive,
}: SystemTelemetryCardProps) {
  const harmonicsWaveRef = useRef<HTMLCanvasElement | null>(null);
  const networkWaveRef = useRef<HTMLCanvasElement | null>(null);
  const quantumHistRef = useRef<HTMLCanvasElement | null>(null);

  const analyserRef = useRef<AnalyserNode | null>(analyser);
  const stateRef = useRef<OrbState>(orbState);

  useEffect(() => {
    analyserRef.current = analyser;
  }, [analyser]);

  useEffect(() => {
    stateRef.current = orbState;
  }, [orbState]);

  useEffect(() => {
    let rafId = 0;
    let freqData = new Uint8Array(64);

    const drawMirroredWave = (
      canvas: HTMLCanvasElement | null,
      dpr: number,
      ts: number,
      barCount: number,
      phaseShift: number
    ) => {
      if (!canvas) return;
      const ctx = canvas.getContext("2d");
      if (!ctx) return;
      const w = canvas.clientWidth || 120;
      const h = canvas.clientHeight || 36;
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
      const midY = h / 2;
      const step = w / barCount;
      const barW = Math.max(1.2, step * 0.44);

      for (let i = 0; i < barCount; i += 1) {
        const taper = 1 - Math.abs((i - (barCount - 1) / 2) / (barCount / 2));
        let level = 0;
        if (curAnalyser && (curState === "listening" || curState === "speaking")) {
          const bin = Math.floor((i / barCount) * (freqData.length * 0.6));
          level = (freqData[bin] ?? 0) / 255;
        } else if (curState === "thinking") {
          level = 0.28 + 0.34 * Math.abs(Math.sin(ts * 0.006 + i * 0.45 + phaseShift));
        } else {
          level = 0.14 + 0.22 * Math.abs(Math.sin(ts * 0.0026 + i * 0.36 + phaseShift));
        }

        const amp = Math.max(1.5, (level * 0.85 + 0.06) * (h * 0.44) * (0.28 + taper * 0.85));
        const x = i * step + (step - barW) / 2;
        ctx.fillStyle = `rgba(56, 224, 255, ${0.32 + Math.min(0.65, level * 0.7 + taper * 0.2)})`;
        ctx.beginPath();
        ctx.roundRect(x, midY - amp, barW, amp * 2, barW / 2);
        ctx.fill();
      }
      ctx.restore();
    };

    const drawHistogram = (canvas: HTMLCanvasElement | null, dpr: number, ts: number) => {
      if (!canvas) return;
      const ctx = canvas.getContext("2d");
      if (!ctx) return;
      const w = canvas.clientWidth || 120;
      const h = canvas.clientHeight || 32;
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
      const bars = 26;
      const step = w / bars;
      const barW = Math.max(1.4, step * 0.5);

      for (let i = 0; i < bars; i += 1) {
        let level = 0;
        if (curAnalyser && (curState === "listening" || curState === "speaking")) {
          const bin = Math.floor((i / bars) * (freqData.length * 0.55));
          level = (freqData[bin] ?? 0) / 255;
        } else if (curState === "thinking") {
          level = 0.3 + 0.52 * Math.abs(Math.sin(ts * 0.008 + i * 0.52));
        } else {
          level = 0.16 + 0.42 * Math.abs(Math.sin(ts * 0.003 + i * 0.48));
        }

        const barH = Math.max(2, level * (h - 2));
        const x = i * step + (step - barW) / 2;
        ctx.fillStyle = `rgba(56, 189, 248, ${0.35 + level * 0.6})`;
        ctx.fillRect(x, h - barH, barW, barH);
      }
      ctx.restore();
    };

    const renderLoop = (ts: number) => {
      const dpr = Math.min(window.devicePixelRatio || 1, 2);
      const curAnalyser = analyserRef.current;
      const curState = stateRef.current;
      if (curAnalyser && (curState === "listening" || curState === "speaking")) {
        if (freqData.length !== curAnalyser.frequencyBinCount) {
          freqData = new Uint8Array(curAnalyser.frequencyBinCount);
        }
        curAnalyser.getByteFrequencyData(freqData);
      }

      drawMirroredWave(harmonicsWaveRef.current, dpr, ts, 22, 0.2);
      drawMirroredWave(networkWaveRef.current, dpr, ts, 28, 1.4);
      drawHistogram(quantumHistRef.current, dpr, ts);

      rafId = requestAnimationFrame(renderLoop);
    };

    rafId = requestAnimationFrame(renderLoop);
    return () => cancelAnimationFrame(rafId);
  }, []);

  const cpuPct =
    orbState === "thinking" ? 38 : orbState === "speaking" || orbState === "listening" ? 29 : 24;
  const gpuPct = orbState === "speaking" ? 44 : orbState === "thinking" ? 41 : 38;
  const syncPct = wsConnected && dbConnected ? "98.4%" : wsConnected ? "76.0%" : "0.0%";
  const latencyDisplay = latencyMs !== null ? `${latencyMs}ms` : "--";
  const latencyDotPct =
    latencyMs === null ? 15 : Math.min(92, Math.max(14, Math.round((latencyMs / 180) * 100)));

  return (
    <aside className="hud-glass-panel hud-side-glow flex h-full max-h-[800px] w-full flex-col justify-between gap-2.5 overflow-y-auto rounded-2xl p-4 text-xs">
      {/* Title Row */}
      <div className="flex items-center justify-between gap-2 border-b border-cyan-500/20 pb-2.5">
        <h2 className="truncate font-mono text-[11px] font-semibold uppercase tracking-[0.16em] text-cyan-100">
          System Telemetry &amp; Cognition Matrix
        </h2>
        <span
          className={`inline-flex shrink-0 items-center gap-1.5 rounded-full border px-2.5 py-0.5 font-mono text-[10px] font-semibold uppercase ${
            wsConnected
              ? "border-emerald-400/40 bg-emerald-500/10 text-emerald-300"
              : "border-amber-400/40 bg-amber-500/10 text-amber-300"
          }`}
        >
          <span
            className={`h-1.5 w-1.5 rounded-full ${
              wsConnected ? "bg-emerald-400 shadow-[0_0_6px_#34d399]" : "bg-amber-400"
            }`}
          />
          {wsConnected ? "Online" : "Sync"}
        </span>
      </div>

      {/* Row 1: 3-Column Metrics */}
      <div className="grid grid-cols-3 gap-2">
        <div className="hud-sub-panel rounded-xl p-2.5">
          <p className="font-mono text-[10px] uppercase tracking-wider text-slate-400">CPU Load</p>
          <p className="mt-0.5 font-mono text-base font-semibold tabular-nums text-slate-100 xl:text-lg">
            {cpuPct}%
          </p>
          <svg viewBox="0 0 80 18" className="mt-1.5 h-5 w-full" aria-hidden="true">
            <path
              d="M0 14 L12 11 L24 13 L36 7 L48 10 L62 5 L80 9"
              fill="none"
              stroke="rgba(56, 189, 248, 0.85)"
              strokeWidth="1.35"
            />
          </svg>
        </div>

        <div className="hud-sub-panel rounded-xl p-2.5">
          <p className="font-mono text-[10px] uppercase tracking-wider text-slate-400">
            GPU Visual
          </p>
          <p className="mt-0.5 font-mono text-base font-semibold tabular-nums text-slate-100 xl:text-lg">
            {gpuPct}%
          </p>
          <svg viewBox="0 0 80 18" className="mt-1.5 h-5 w-full" aria-hidden="true">
            <path
              d="M0 13 L14 9 L28 11 L42 6 L56 8 L70 4 L80 6"
              fill="none"
              stroke="rgba(34, 211, 238, 0.8)"
              strokeWidth="1.3"
            />
            <line x1="0" y1="16" x2="54" y2="16" stroke="rgba(56, 189, 248, 0.7)" strokeWidth="2" />
          </svg>
        </div>

        <div className="hud-sub-panel rounded-xl p-2.5">
          <p className="font-mono text-[10px] uppercase tracking-wider text-slate-400">Latency</p>
          <p className="mt-0.5 font-mono text-base font-semibold tabular-nums text-cyan-200 xl:text-lg">
            {latencyDisplay}
          </p>
          <div className="relative mt-3.5 h-[2.5px] w-full rounded-full bg-slate-800">
            <div
              style={{ width: `${latencyDotPct}%` }}
              className="h-full rounded-full bg-cyan-400"
            />
            <span
              style={{ left: `${latencyDotPct}%` }}
              className="absolute -top-[3px] h-2 w-2 -translate-x-1/2 rounded-full bg-cyan-300 shadow-[0_0_8px_#22d3ee]"
            />
          </div>
        </div>
      </div>

      {/* Row 2: Neural Harmonics */}
      <div className="hud-sub-panel grid grid-cols-[1.15fr_1fr] items-center gap-2.5 rounded-xl px-3 py-2.5">
        <div>
          <div className="flex items-baseline justify-between gap-1">
            <span className="font-mono text-[10px] uppercase tracking-wider text-slate-400">
              Harmonic Sync:
            </span>
            <span className="font-mono text-sm font-semibold tabular-nums text-cyan-200">
              {syncPct}
            </span>
          </div>
          <svg viewBox="0 0 130 28" className="mt-1.5 h-9 w-full" aria-hidden="true">
            <defs>
              <linearGradient id="harmFill" x1="0" y1="0" x2="0" y2="1">
                <stop offset="0%" stopColor="rgba(34, 211, 238, 0.28)" />
                <stop offset="100%" stopColor="rgba(34, 211, 238, 0)" />
              </linearGradient>
            </defs>
            <path
              d="M0 20 Q 18 14, 34 18 T 68 12 T 102 15 T 130 7 L130 28 L0 28 Z"
              fill="url(#harmFill)"
            />
            <path
              d="M0 20 Q 18 14, 34 18 T 68 12 T 102 15 T 130 7"
              fill="none"
              stroke="rgba(103, 232, 249, 0.85)"
              strokeWidth="1.35"
            />
          </svg>
        </div>

        <canvas ref={harmonicsWaveRef} className="h-11 w-full" aria-hidden="true" />
      </div>

      {/* Row 3: Neural Network Sync Topology + Waveform */}
      <div className="hud-sub-panel rounded-xl px-3 py-2.5">
        <div className="mb-1.5 flex items-center justify-between font-mono text-[10px] uppercase tracking-wider">
          <span className="text-slate-300">Neural Network Sync</span>
          <span className={wsConnected ? "text-emerald-300" : "text-amber-300"}>
            • {wsConnected ? "Active" : "Sync"}
          </span>
        </div>

        <div className="grid grid-cols-[120px_1fr] items-center gap-2.5">
          <svg viewBox="0 0 104 56" className="h-14 w-full xl:h-16" aria-hidden="true">
            {NN_LAYERS.slice(0, -1).map((layer, lIdx) =>
              layer.map((y1, i) =>
                (NN_LAYERS[lIdx + 1] ?? []).map((y2, j) => (
                  <line
                    key={`${lIdx}-${i}-${j}`}
                    x1={NN_X[lIdx]}
                    y1={y1}
                    x2={NN_X[lIdx + 1]}
                    y2={y2}
                    stroke={
                      orbState === "thinking"
                        ? "rgba(56, 224, 255, 0.34)"
                        : "rgba(56, 189, 248, 0.2)"
                    }
                    strokeWidth="0.7"
                  />
                ))
              )
            )}
            {NN_LAYERS.map((layer, lIdx) =>
              layer.map((y, nIdx) => (
                <circle
                  key={`n-${lIdx}-${nIdx}`}
                  cx={NN_X[lIdx]}
                  cy={y}
                  r="2.4"
                  fill={orbState === "standby" ? "#67e8f9" : "#a5f3fc"}
                  fillOpacity={orbState === "thinking" ? 0.95 : 0.72}
                />
              ))
            )}
          </svg>

          <canvas ref={networkWaveRef} className="h-13 w-full xl:h-14" aria-hidden="true" />
        </div>
      </div>

      {/* Row 4: Quantum Core Processing */}
      <div className="hud-sub-panel rounded-xl px-3 py-2.5">
        <p className="mb-2 font-mono text-[10px] uppercase tracking-wider text-slate-300">
          Quantum Core Processing
        </p>
        <div className="grid grid-cols-2 items-end gap-2.5">
          <canvas ref={quantumHistRef} className="h-10 w-full xl:h-11" aria-hidden="true" />

          <div className="grid h-10 grid-cols-8 items-end gap-1 xl:h-11">
            {SEGMENT_COLS.map((litCount, colIdx) => {
              const boost = orbState === "thinking" ? 1 : orbState === "speaking" ? 1 : 0;
              const activeSegs = Math.min(7, litCount + ((colIdx % 2 === 0 ? boost : 0)));
              return (
                <div key={colIdx} className="flex flex-col-reverse gap-[2px]">
                  {Array.from({ length: 7 }).map((_, rowIdx) => (
                    <span
                      key={rowIdx}
                      className={`h-[3px] w-full rounded-[1px] ${
                        rowIdx < activeSegs
                          ? "bg-cyan-400/80 shadow-[0_0_4px_rgba(34,211,238,0.4)]"
                          : "bg-slate-800/75"
                      }`}
                    />
                  ))}
                </div>
              );
            })}
          </div>
        </div>
      </div>

      {/* Row 5: Memory Matrix & IO Stream */}
      <div className="grid grid-cols-2 gap-2">
        <div className="hud-sub-panel rounded-xl p-2.5">
          <p className="mb-2 truncate font-mono text-[9.5px] uppercase tracking-wider text-slate-300">
            Memory Matrix
          </p>
          <div className="space-y-2 font-mono text-[9px] text-slate-400">
            <div className="flex items-center gap-1.5">
              <span className="w-9">CACHE</span>
              <div className="h-1.5 flex-1 overflow-hidden rounded-full bg-slate-800">
                <div className="h-full w-[72%] bg-cyan-400/80" />
              </div>
            </div>
            <div className="flex items-center gap-1.5">
              <span className="w-9">HEAP</span>
              <div className="h-1.5 flex-1 overflow-hidden rounded-full bg-slate-800">
                <div className="h-full w-[48%] bg-sky-400/80" />
              </div>
            </div>
            <div className="flex items-center gap-1.5">
              <span className="w-9">INDEX</span>
              <div className="h-1.5 flex-1 overflow-hidden rounded-full bg-slate-800">
                <div className="h-full w-[64%] bg-emerald-400/75" />
              </div>
            </div>
          </div>
        </div>

        <div className="hud-sub-panel rounded-xl p-2.5">
          <p className="mb-1.5 truncate font-mono text-[9.5px] uppercase tracking-wider text-slate-300">
            IO Packet Flow
          </p>
          <svg viewBox="0 0 110 34" className="h-11 w-full" aria-hidden="true">
            <path
              d="M0 24 C 18 16, 30 28, 48 16 S 78 22, 110 10"
              fill="none"
              stroke="rgba(56, 224, 255, 0.85)"
              strokeWidth="1.35"
            />
            <path
              d="M0 28 C 20 26, 36 14, 58 22 S 86 12, 110 19"
              fill="none"
              stroke="rgba(56, 189, 248, 0.55)"
              strokeWidth="1.1"
            />
          </svg>
        </div>
      </div>

      {/* Footer Line */}
      <div className="flex flex-wrap items-center justify-between gap-1 border-t border-cyan-500/15 pt-2 font-mono text-[10px] text-slate-400">
        <span className="truncate text-cyan-300">{networkLabel}</span>
        <span>
          Voice: <span className="text-emerald-300">{voiceActive ? "Active" : "Standby"}</span>
        </span>
      </div>
    </aside>
  );
}
