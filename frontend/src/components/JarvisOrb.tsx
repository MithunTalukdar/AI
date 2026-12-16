"use client";

import { useEffect, useRef } from "react";

export type OrbState = "standby" | "listening" | "thinking" | "speaking";

interface JarvisOrbProps {
  state: OrbState;
  handsFreeActive: boolean;
  analyser: AnalyserNode | null;
  statusLabel: string;
  compact?: boolean;
  onClick: () => void;
}

interface OrbParticle {
  theta: number;
  phi: number;
  radius: number;
  speed: number;
  size: number;
  alpha: number;
}

function createParticles(count: number): OrbParticle[] {
  const list: OrbParticle[] = [];
  for (let i = 0; i < count; i += 1) {
    list.push({
      theta: (i * 2.39996) % (Math.PI * 2),
      phi: ((i % 7) - 3) * 0.27,
      radius: 1.08 + (i % 5) * 0.14,
      speed: 0.0032 + (i % 4) * 0.0018,
      size: 0.9 + (i % 3) * 0.45,
      alpha: 0.35 + (i % 4) * 0.15,
    });
  }
  return list;
}

export function JarvisOrb({
  state,
  handsFreeActive,
  analyser,
  statusLabel,
  compact = false,
  onClick,
}: JarvisOrbProps) {
  const coreCanvasRef = useRef<HTMLCanvasElement | null>(null);
  const waveCanvasRef = useRef<HTMLCanvasElement | null>(null);
  const ring1Ref = useRef<HTMLDivElement | null>(null);
  const ring2Ref = useRef<HTMLDivElement | null>(null);
  const ring3Ref = useRef<HTMLDivElement | null>(null);

  const stateRef = useRef<OrbState>(state);
  const analyserRef = useRef<AnalyserNode | null>(analyser);
  const activeRef = useRef<boolean>(handsFreeActive);

  useEffect(() => {
    stateRef.current = state;
  }, [state]);

  useEffect(() => {
    analyserRef.current = analyser;
  }, [analyser]);

  useEffect(() => {
    activeRef.current = handsFreeActive;
  }, [handsFreeActive]);

  useEffect(() => {
    const coreCanvas = coreCanvasRef.current;
    if (!coreCanvas) return;
    const ctx = coreCanvas.getContext("2d");
    if (!ctx) return;

    const particles = createParticles(26);
    let rafId = 0;
    let freqData = new Uint8Array(64);
    let smoothedEnergy = 0.06;
    let smoothedSpeed = 0.55;
    let phaseOuter = 0;
    let phaseInner = 0;
    let spinA = 0;
    let spinB = 48;
    let spinC = 115;

    const renderFrame = (ts: number) => {
      if (document.hidden) {
        rafId = 0;
        return;
      }
      const dpr = Math.min(window.devicePixelRatio || 1, 2);
      const size = coreCanvas.clientWidth || 440;
      const px = Math.round(size * dpr);
      if (coreCanvas.width !== px || coreCanvas.height !== px) {
        coreCanvas.width = px;
        coreCanvas.height = px;
      }

      const currentState = stateRef.current;
      const currentAnalyser = analyserRef.current;

      let rawEnergy = 0;
      if (currentAnalyser && (currentState === "listening" || currentState === "speaking")) {
        if (freqData.length !== currentAnalyser.frequencyBinCount) {
          freqData = new Uint8Array(currentAnalyser.frequencyBinCount);
        }
        currentAnalyser.getByteFrequencyData(freqData);
        let sum = 0;
        for (let i = 0; i < freqData.length; i += 1) {
          sum += freqData[i] ?? 0;
        }
        rawEnergy = sum / (Math.max(1, freqData.length) * 255);
      } else if (currentState === "thinking") {
        rawEnergy = 0.25 + 0.08 * Math.sin(ts * 0.007);
      } else {
        rawEnergy = activeRef.current
          ? 0.08 + 0.03 * Math.sin(ts * 0.0022)
          : 0.045 + 0.02 * Math.sin(ts * 0.0016);
      }

      const targetSpeed =
        currentState === "thinking"
          ? 2.75
          : currentState === "speaking"
            ? 1.7 + rawEnergy * 1.15
            : currentState === "listening"
              ? 1.4 + rawEnergy * 1.2
              : 0.52;

      smoothedEnergy += (rawEnergy - smoothedEnergy) * 0.18;
      smoothedSpeed += (targetSpeed - smoothedSpeed) * 0.09;

      phaseOuter += 0.0065 * smoothedSpeed;
      phaseInner -= 0.0095 * smoothedSpeed;
      spinA = (spinA + 0.36 * smoothedSpeed) % 360;
      spinB = (spinB - 0.52 * smoothedSpeed) % 360;
      spinC = (spinC + 0.24 * smoothedSpeed) % 360;

      // GPU-accelerated 3D orbital gyroscope rings
      const tiltShift = Math.sin(ts * 0.001) * 3.0;
      if (ring1Ref.current) {
        ring1Ref.current.style.transform = `rotateX(${71 + tiltShift}deg) rotateY(-25deg) rotateZ(${spinA}deg)`;
      }
      if (ring2Ref.current) {
        ring2Ref.current.style.transform = `rotateX(${67 - tiltShift}deg) rotateY(26deg) rotateZ(${spinB}deg)`;
      }
      if (ring3Ref.current) {
        ring3Ref.current.style.transform = `rotateX(76deg) rotateY(4deg) rotateZ(${spinC}deg)`;
      }

      ctx.save();
      ctx.scale(dpr, dpr);
      ctx.clearRect(0, 0, size, size);

      const cx = size / 2;
      const cy = size / 2;
      const baseR = size * 0.255;
      const sphereR = baseR * (0.86 + smoothedEnergy * 0.14);

      const rgb =
        currentState === "listening"
          ? "56, 243, 255"
          : currentState === "speaking"
            ? "34, 211, 238"
            : currentState === "thinking"
              ? "96, 165, 250"
              : "34, 211, 238";

      // Wide diffused atmospheric outer haze (zero hard clip)
      const exosphereR = Math.min(size * 0.49, baseR * (1.82 + smoothedEnergy * 0.22));
      const exosphereGrad = ctx.createRadialGradient(cx, cy, sphereR * 0.45, cx, cy, exosphereR);
      exosphereGrad.addColorStop(0, `rgba(165, 243, 252, ${0.18 + smoothedEnergy * 0.2})`);
      exosphereGrad.addColorStop(0.32, `rgba(${rgb}, ${0.18 + smoothedEnergy * 0.18})`);
      exosphereGrad.addColorStop(0.62, `rgba(59, 130, 246, ${0.07 + smoothedEnergy * 0.08})`);
      exosphereGrad.addColorStop(1, "rgba(2, 8, 19, 0)");
      ctx.fillStyle = exosphereGrad;
      ctx.beginPath();
      ctx.arc(cx, cy, exosphereR, 0, Math.PI * 2);
      ctx.fill();

      // Restrained hairline radial HUD tick-dial
      const crownR = baseR * 1.21;
      const tickCount = 72;
      for (let i = 0; i < tickCount; i += 1) {
        const theta = (i / tickCount) * Math.PI * 2 + phaseOuter * 0.12;
        const bin =
          currentAnalyser && (currentState === "listening" || currentState === "speaking")
            ? (freqData[i % freqData.length] ?? 0) / 255
            : 0.1 + 0.08 * Math.sin(ts * 0.003 + i * 0.45);
        const major = i % 6 === 0;
        const len = (major ? 4.5 : 2) + bin * (currentState === "standby" ? 4.5 : 13);
        const x1 = cx + Math.cos(theta) * crownR;
        const y1 = cy + Math.sin(theta) * crownR;
        const x2 = cx + Math.cos(theta) * (crownR + len);
        const y2 = cy + Math.sin(theta) * (crownR + len);

        ctx.strokeStyle = `rgba(${rgb}, ${(major ? 0.34 : 0.18) + bin * 0.48})`;
        ctx.lineWidth = major ? 1.1 : 0.75;
        ctx.beginPath();
        ctx.moveTo(x1, y1);
        ctx.lineTo(x2, y2);
        ctx.stroke();
      }

      // Precision outer calibration arcs
      ctx.save();
      ctx.translate(cx, cy);
      ctx.rotate(phaseOuter);
      for (let s = 0; s < 4; s += 1) {
        const start = s * (Math.PI / 2) + 0.22;
        const end = (s + 1) * (Math.PI / 2) - 0.22;
        ctx.strokeStyle = `rgba(125, 211, 252, ${0.26 + smoothedEnergy * 0.35})`;
        ctx.lineWidth = 1.05;
        ctx.beginPath();
        ctx.arc(0, 0, baseR * 1.13, start, end);
        ctx.stroke();
      }
      ctx.restore();

      ctx.save();
      ctx.translate(cx, cy);
      ctx.rotate(phaseInner);
      ctx.setLineDash([6, 8, 2, 8]);
      ctx.strokeStyle = `rgba(${rgb}, ${0.22 + smoothedEnergy * 0.3})`;
      ctx.lineWidth = 0.85;
      ctx.beginPath();
      ctx.arc(0, 0, baseR * 1.02, 0, Math.PI * 2);
      ctx.stroke();
      ctx.setLineDash([]);
      ctx.restore();

      // Translucent Holographic Glass-Plasma Core Sphere
      ctx.save();
      ctx.beginPath();
      ctx.arc(cx, cy, sphereR, 0, Math.PI * 2);
      ctx.clip();

      const deepCore = ctx.createRadialGradient(
        cx - sphereR * 0.14,
        cy - sphereR * 0.16,
        sphereR * 0.05,
        cx,
        cy,
        sphereR
      );
      deepCore.addColorStop(0, `rgba(125, 224, 255, ${0.32 + smoothedEnergy * 0.25})`);
      deepCore.addColorStop(0.42, "rgba(15, 58, 102, 0.48)");
      deepCore.addColorStop(0.76, "rgba(30, 64, 145, 0.38)");
      deepCore.addColorStop(0.95, `rgba(56, 224, 255, ${0.46 + smoothedEnergy * 0.26})`);
      deepCore.addColorStop(1, "rgba(186, 245, 255, 0.18)");
      ctx.fillStyle = deepCore;
      ctx.fillRect(cx - sphereR, cy - sphereR, sphereR * 2, sphereR * 2);

      // Additive holographic nebula wisps + fine 3D wire-latitude ellipses
      ctx.globalCompositeOperation = "lighter";

      for (let w = 0; w < 4; w += 1) {
        const angle = phaseOuter * (w % 2 === 0 ? 0.5 : -0.4) + w * 1.55;
        const wx = cx + Math.cos(angle) * sphereR * 0.24;
        const wy = cy + Math.sin(angle * 0.9) * sphereR * 0.22;
        const wr = sphereR * (0.56 + 0.1 * Math.sin(ts * 0.0018 + w));
        const wisp = ctx.createRadialGradient(wx, wy, 1, wx, wy, wr);
        wisp.addColorStop(
          0,
          w % 2 === 0
            ? `rgba(56, 224, 255, ${0.18 + smoothedEnergy * 0.22})`
            : `rgba(99, 102, 241, ${0.15 + smoothedEnergy * 0.18})`
        );
        wisp.addColorStop(1, "rgba(8, 47, 73, 0)");
        ctx.fillStyle = wisp;
        ctx.beginPath();
        ctx.arc(wx, wy, wr, 0, Math.PI * 2);
        ctx.fill();
      }

      for (let r = 0; r < 6; r += 1) {
        const tilt = (r * Math.PI) / 6 + phaseOuter * (r % 2 === 0 ? 0.72 : -0.58);
        const rx = sphereR * 0.94;
        const ry = sphereR * (0.22 + 0.18 * Math.sin(ts * 0.0014 + r * 0.9));
        ctx.save();
        ctx.translate(cx, cy);
        ctx.rotate(tilt);
        ctx.strokeStyle =
          r < 2
            ? `rgba(186, 245, 255, ${0.26 + smoothedEnergy * 0.28})`
            : `rgba(103, 232, 249, ${0.14 + smoothedEnergy * 0.2})`;
        ctx.lineWidth = r < 2 ? 1.05 : 0.75;
        ctx.beginPath();
        ctx.ellipse(0, 0, rx, Math.max(6, Math.abs(ry)), 0, 0, Math.PI * 2);
        ctx.stroke();
        ctx.restore();
      }

      // Inner nested precision core nucleus ring + pinpoint star flare
      const nucleusR = sphereR * (0.34 + smoothedEnergy * 0.06);
      ctx.strokeStyle = `rgba(224, 249, 255, ${0.52 + smoothedEnergy * 0.35})`;
      ctx.lineWidth = 1.15;
      ctx.beginPath();
      ctx.arc(cx, cy, nucleusR, 0, Math.PI * 2);
      ctx.stroke();

      const flare = ctx.createRadialGradient(cx, cy, 0.5, cx, cy, sphereR * 0.32);
      flare.addColorStop(0, "rgba(255, 255, 255, 0.96)");
      flare.addColorStop(0.28, `rgba(186, 245, 255, ${0.65 + smoothedEnergy * 0.25})`);
      flare.addColorStop(0.65, `rgba(${rgb}, ${0.22 + smoothedEnergy * 0.2})`);
      flare.addColorStop(1, "rgba(34, 211, 238, 0)");
      ctx.fillStyle = flare;
      ctx.beginPath();
      ctx.arc(cx, cy, sphereR * 0.32, 0, Math.PI * 2);
      ctx.fill();

      ctx.globalCompositeOperation = "source-over";
      ctx.restore();

      // Atmospheric Fresnel rim mist (razor-thin edge highlight + soft fade)
      const limbHalo = ctx.createRadialGradient(
        cx,
        cy,
        sphereR * 0.88,
        cx,
        cy,
        sphereR * 1.14
      );
      limbHalo.addColorStop(0, "rgba(186, 245, 255, 0)");
      limbHalo.addColorStop(0.45, `rgba(165, 243, 252, ${0.38 + smoothedEnergy * 0.28})`);
      limbHalo.addColorStop(0.7, `rgba(${rgb}, ${0.18 + smoothedEnergy * 0.16})`);
      limbHalo.addColorStop(1, "rgba(34, 211, 238, 0)");
      ctx.fillStyle = limbHalo;
      ctx.beginPath();
      ctx.arc(cx, cy, sphereR * 1.14, 0, Math.PI * 2);
      ctx.fill();

      // Pinpoint holographic dust motes
      for (let i = 0; i < particles.length; i += 1) {
        const p = particles[i];
        if (!p) continue;
        p.theta += p.speed * (0.6 + smoothedSpeed * 0.55);
        const orbitR = baseR * p.radius * (1 + smoothedEnergy * 0.16);
        const pxPos = cx + Math.cos(p.theta) * orbitR;
        const pyPos = cy + Math.sin(p.theta) * orbitR * Math.cos(p.phi);
        const twinkle = 0.45 + 0.55 * Math.sin(ts * 0.0045 + i);

        ctx.fillStyle = `rgba(103, 232, 249, ${p.alpha * 0.25 * twinkle})`;
        ctx.beginPath();
        ctx.arc(pxPos, pyPos, p.size * 2.2, 0, Math.PI * 2);
        ctx.fill();

        ctx.fillStyle = `rgba(224, 249, 255, ${p.alpha * twinkle})`;
        ctx.beginPath();
        ctx.arc(pxPos, pyPos, p.size * 0.78, 0, Math.PI * 2);
        ctx.fill();
      }

      ctx.restore();

      // Crisp hairline mirrored audio spectrum below readout
      const waveCanvas = waveCanvasRef.current;
      if (waveCanvas) {
        const wCtx = waveCanvas.getContext("2d");
        if (wCtx) {
          const wWidth = waveCanvas.clientWidth || 280;
          const wHeight = waveCanvas.clientHeight || 36;
          const targetW = Math.round(wWidth * dpr);
          const targetH = Math.round(wHeight * dpr);
          if (waveCanvas.width !== targetW || waveCanvas.height !== targetH) {
            waveCanvas.width = targetW;
            waveCanvas.height = targetH;
          }

          wCtx.save();
          wCtx.scale(dpr, dpr);
          wCtx.clearRect(0, 0, wWidth, wHeight);

          const bars = 48;
          const midY = wHeight / 2;
          const step = wWidth / bars;
          const barW = Math.max(1.4, step * 0.42);

          for (let b = 0; b < bars; b += 1) {
            const centerFalloff = 1 - Math.abs((b - (bars - 1) / 2) / (bars / 2));
            let val = 0;
            if (currentAnalyser && (currentState === "listening" || currentState === "speaking")) {
              const binIdx = Math.floor((b / bars) * (freqData.length * 0.65));
              val = (freqData[binIdx] ?? 0) / 255;
            } else if (currentState === "thinking") {
              val = 0.24 + 0.24 * Math.abs(Math.sin(ts * 0.007 + b * 0.38));
            } else {
              val = 0.1 + 0.14 * Math.abs(Math.sin(ts * 0.0026 + b * 0.34));
            }

            const amp = Math.max(
              1.6,
              (val * 0.86 + 0.06) * (wHeight * 0.45) * (0.3 + centerFalloff * 0.9)
            );
            const x = b * step + (step - barW) / 2;
            const alpha = 0.28 + Math.min(0.7, val * 0.72 + centerFalloff * 0.22);

            wCtx.fillStyle = `rgba(${rgb}, ${alpha})`;
            wCtx.beginPath();
            wCtx.roundRect(x, midY - amp, barW, amp * 2, barW / 2);
            wCtx.fill();
          }
          wCtx.restore();
        }
      }

      rafId = requestAnimationFrame(renderFrame);
    };

    const onVisibilityChange = () => {
      if (!document.hidden && rafId === 0) {
        rafId = requestAnimationFrame(renderFrame);
      }
    };
    document.addEventListener("visibilitychange", onVisibilityChange);
    rafId = requestAnimationFrame(renderFrame);
    return () => {
      document.removeEventListener("visibilitychange", onVisibilityChange);
      if (rafId) cancelAnimationFrame(rafId);
    };
  }, []);

  const pillDotClass =
    state === "listening"
      ? "animate-ping bg-cyan-300"
      : state === "speaking"
        ? "animate-pulse bg-sky-300"
        : state === "thinking"
          ? "animate-spin bg-amber-300"
          : handsFreeActive
            ? "bg-emerald-400 shadow-[0_0_8px_#34d399]"
            : "bg-cyan-400/80";

  const coreTitle =
    state === "listening"
      ? "J.A.R.V.I.S. CORE • VOICE INPUT ACTIVE"
      : state === "thinking"
        ? "J.A.R.V.I.S. CORE • NEURAL COMPUTE"
        : state === "speaking"
          ? "J.A.R.V.I.S. CORE • AUDIO SYNTHESIS"
          : handsFreeActive
            ? "J.A.R.V.I.S. CORE • NEURAL FIELD ACTIVE"
            : "J.A.R.V.I.S. CORE • STANDBY FIELD";

  const subHint =
    state === "standby"
      ? handsFreeActive
        ? "STANDBY • TAP ORB OR SPEAK DIRECTLY"
        : "STANDBY • TAP ORB OR ACTIVATE VOICE"
      : statusLabel;

  return (
    <div className="flex flex-col items-center justify-center select-none">
      <button
        type="button"
        onClick={onClick}
        aria-label={`Jarvis 3D Core (${state})`}
        data-jarvis-interactive="true"
        style={{ perspective: "1000px" }}
        className={
          compact
            ? "group relative flex h-24 w-24 items-center justify-center rounded-full transition-transform duration-300 hover:scale-105 active:scale-95"
            : "group relative flex h-72 w-72 items-center justify-center rounded-full transition-transform duration-300 hover:scale-[1.015] active:scale-[0.985] sm:h-[360px] sm:w-[360px] lg:h-[min(430px,54dvh)] lg:w-[min(430px,54dvh)] xl:h-[min(470px,58dvh)] xl:w-[min(470px,58dvh)]"
        }
      >
        {/* GPU-Accelerated 3D Tilted Orbital Rings */}
        <div
          className="pointer-events-none absolute inset-0 flex items-center justify-center"
          style={{ transformStyle: "preserve-3d" }}
        >
          <div
            ref={ring1Ref}
            style={{ willChange: "transform" }}
            className="absolute h-[88%] w-[88%] rounded-full border border-cyan-300/32 shadow-[0_0_20px_rgba(34,211,238,0.16)]"
          >
            <span className="absolute -top-[3px] left-1/2 h-1.5 w-1.5 -translate-x-1/2 rounded-full bg-cyan-100 shadow-[0_0_10px_#67e8f9]" />
          </div>

          <div
            ref={ring2Ref}
            style={{ willChange: "transform" }}
            className="absolute h-[96%] w-[96%] rounded-full border border-sky-400/24 shadow-[0_0_18px_rgba(56,189,248,0.14)]"
          >
            <span className="absolute -bottom-[3px] left-1/2 h-1.5 w-1.5 -translate-x-1/2 rounded-full bg-sky-100 shadow-[0_0_10px_#7dd3fc]" />
          </div>

          <div
            ref={ring3Ref}
            style={{ willChange: "transform" }}
            className="absolute h-[78%] w-[78%] rounded-full border border-dashed border-cyan-300/24"
          />
        </div>

        <canvas ref={coreCanvasRef} className="relative z-10 h-full w-full" />
      </button>

      {/* Core Readout + Synced Mirrored Spectrum */}
      {!compact && (
        <div className="-mt-3 flex flex-col items-center gap-1.5 text-center">
          <button
            type="button"
            onClick={onClick}
            data-jarvis-interactive="true"
            className="hud-glass-panel inline-flex items-center gap-2 rounded-full px-4 py-1 font-mono text-[10px] font-semibold uppercase tracking-[0.18em] text-cyan-100 transition hover:border-cyan-400/55 sm:text-[11px]"
          >
            <span className={`h-1.5 w-1.5 rounded-full ${pillDotClass}`} />
            <span>{coreTitle}</span>
          </button>

          <p className="font-mono text-[10px] uppercase tracking-[0.22em] text-slate-400">
            {subHint}
          </p>

          <canvas
            ref={waveCanvasRef}
            aria-hidden="true"
            className="mt-0.5 h-8 w-64 sm:w-80"
          />
        </div>
      )}
    </div>
  );
}
