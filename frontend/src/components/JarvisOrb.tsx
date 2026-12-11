"use client";

import { useEffect, useRef } from "react";

export type OrbState = "standby" | "listening" | "thinking" | "speaking";

interface JarvisOrbProps {
  state: OrbState;
  handsFreeActive: boolean;
  analyser: AnalyserNode | null;
  statusLabel: string;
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
      phi: ((i % 7) - 3) * 0.28,
      radius: 1.06 + (i % 5) * 0.14,
      speed: 0.004 + (i % 4) * 0.0022,
      size: 1.2 + (i % 3) * 0.6,
      alpha: 0.35 + (i % 4) * 0.16,
    });
  }
  return list;
}

export function JarvisOrb({
  state,
  handsFreeActive,
  analyser,
  statusLabel,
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

    const particles = createParticles(24);
    let rafId = 0;
    let freqData = new Uint8Array(64);
    let smoothedEnergy = 0.08;
    let smoothedSpeed = 0.6;
    let phaseOuter = 0;
    let phaseInner = 0;
    let spinA = 0;
    let spinB = 45;
    let spinC = 110;

    const renderFrame = (ts: number) => {
      const dpr = Math.min(window.devicePixelRatio || 1, 2);
      const size = coreCanvas.clientWidth || 470;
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
        rawEnergy = 0.28 + 0.1 * Math.sin(ts * 0.007);
      } else {
        rawEnergy = activeRef.current
          ? 0.09 + 0.04 * Math.sin(ts * 0.0024)
          : 0.05 + 0.025 * Math.sin(ts * 0.0018);
      }

      const targetSpeed =
        currentState === "thinking"
          ? 2.85
          : currentState === "speaking"
            ? 1.75 + rawEnergy * 1.1
            : currentState === "listening"
              ? 1.45 + rawEnergy * 1.25
              : 0.55;

      smoothedEnergy += (rawEnergy - smoothedEnergy) * 0.2;
      smoothedSpeed += (targetSpeed - smoothedSpeed) * 0.1;

      phaseOuter += 0.0075 * smoothedSpeed;
      phaseInner -= 0.011 * smoothedSpeed;
      spinA = (spinA + 0.42 * smoothedSpeed) % 360;
      spinB = (spinB - 0.58 * smoothedSpeed) % 360;
      spinC = (spinC + 0.28 * smoothedSpeed) % 360;

      // GPU-accelerated CSS 3D transforms for tilted holographic orbital rings
      const tiltShift = Math.sin(ts * 0.0012) * 3.5;
      if (ring1Ref.current) {
        ring1Ref.current.style.transform = `rotateX(${70 + tiltShift}deg) rotateY(-24deg) rotateZ(${spinA}deg)`;
      }
      if (ring2Ref.current) {
        ring2Ref.current.style.transform = `rotateX(${66 - tiltShift}deg) rotateY(28deg) rotateZ(${spinB}deg)`;
      }
      if (ring3Ref.current) {
        ring3Ref.current.style.transform = `rotateX(77deg) rotateY(6deg) rotateZ(${spinC}deg)`;
      }

      ctx.save();
      ctx.scale(dpr, dpr);
      ctx.clearRect(0, 0, size, size);

      const cx = size / 2;
      const cy = size / 2;
      const baseR = size * 0.268;
      const sphereR = baseR * (0.9 + smoothedEnergy * 0.14);

      const rgb =
        currentState === "listening"
          ? "56, 243, 255"
          : currentState === "speaking"
            ? "34, 211, 238"
            : currentState === "thinking"
              ? "56, 189, 248"
              : "34, 211, 238";

      // Wide volumetric exosphere & atmospheric scattering bloom (zero hard edge)
      const exosphereR = Math.min(size * 0.49, baseR * (1.78 + smoothedEnergy * 0.24));
      const exosphereGrad = ctx.createRadialGradient(cx, cy, sphereR * 0.6, cx, cy, exosphereR);
      exosphereGrad.addColorStop(0, `rgba(186, 245, 255, ${0.24 + smoothedEnergy * 0.24})`);
      exosphereGrad.addColorStop(0.28, `rgba(${rgb}, ${0.24 + smoothedEnergy * 0.22})`);
      exosphereGrad.addColorStop(0.55, `rgba(14, 165, 233, ${0.11 + smoothedEnergy * 0.1})`);
      exosphereGrad.addColorStop(0.82, "rgba(6, 78, 117, 0.04)");
      exosphereGrad.addColorStop(1, "rgba(4, 9, 20, 0)");
      ctx.fillStyle = exosphereGrad;
      ctx.beginPath();
      ctx.arc(cx, cy, exosphereR, 0, Math.PI * 2);
      ctx.fill();

      // HUD precision tick-crown & radial arc segments
      const crownR = baseR * 1.24;
      const tickCount = 64;
      for (let i = 0; i < tickCount; i += 1) {
        const theta = (i / tickCount) * Math.PI * 2 + phaseOuter * 0.16;
        const audioBin =
          currentAnalyser && (currentState === "listening" || currentState === "speaking")
            ? (freqData[i % freqData.length] ?? 0) / 255
            : 0.14 + 0.12 * Math.sin(ts * 0.004 + i * 0.45);
        const majorTick = i % 4 === 0 ? 5 : 2;
        const len = majorTick + audioBin * (currentState === "standby" ? 7 : 15);
        const x1 = cx + Math.cos(theta) * crownR;
        const y1 = cy + Math.sin(theta) * crownR;
        const x2 = cx + Math.cos(theta) * (crownR + len);
        const y2 = cy + Math.sin(theta) * (crownR + len);

        ctx.strokeStyle = `rgba(${rgb}, ${0.2 + audioBin * 0.52})`;
        ctx.lineWidth = i % 4 === 0 ? 1.6 : 1;
        ctx.beginPath();
        ctx.moveTo(x1, y1);
        ctx.lineTo(x2, y2);
        ctx.stroke();
      }

      // Segmented outer HUD arc rings
      ctx.save();
      ctx.translate(cx, cy);
      ctx.rotate(phaseOuter);
      for (let s = 0; s < 4; s += 1) {
        const start = s * (Math.PI / 2) + 0.18;
        const end = (s + 1) * (Math.PI / 2) - 0.18;
        ctx.strokeStyle = `rgba(125, 211, 252, ${0.32 + smoothedEnergy * 0.36})`;
        ctx.lineWidth = 1.6;
        ctx.beginPath();
        ctx.arc(0, 0, baseR * 1.15, start, end);
        ctx.stroke();
      }
      ctx.restore();

      ctx.save();
      ctx.translate(cx, cy);
      ctx.rotate(phaseInner);
      ctx.setLineDash([10, 8, 3, 8]);
      ctx.strokeStyle = `rgba(${rgb}, ${0.28 + smoothedEnergy * 0.36})`;
      ctx.lineWidth = 1.2;
      ctx.beginPath();
      ctx.arc(0, 0, baseR * 1.03, 0, Math.PI * 2);
      ctx.stroke();
      ctx.setLineDash([]);
      ctx.restore();

      // Atmospheric Core Sphere (soft layered nebula + Rayleigh scattering limb)
      ctx.save();
      ctx.beginPath();
      ctx.arc(cx, cy, sphereR, 0, Math.PI * 2);
      ctx.clip();

      // Deep atmospheric base gradient with glowing limb towards edges
      const atmoBase = ctx.createRadialGradient(
        cx - sphereR * 0.18,
        cy - sphereR * 0.22,
        sphereR * 0.08,
        cx,
        cy,
        sphereR
      );
      atmoBase.addColorStop(0, `rgba(125, 236, 255, ${0.42 + smoothedEnergy * 0.28})`);
      atmoBase.addColorStop(0.45, "rgba(12, 74, 110, 0.72)");
      atmoBase.addColorStop(0.8, `rgba(14, 165, 233, ${0.52 + smoothedEnergy * 0.24})`);
      atmoBase.addColorStop(0.95, `rgba(186, 245, 255, ${0.72 + smoothedEnergy * 0.22})`);
      atmoBase.addColorStop(1, "rgba(56, 224, 255, 0.25)");
      ctx.fillStyle = atmoBase;
      ctx.fillRect(cx - sphereR, cy - sphereR, sphereR * 2, sphereR * 2);

      // Drifting volumetric cloud & aurora wisps inside the atmosphere
      for (let w = 0; w < 5; w += 1) {
        const angle = phaseOuter * (w % 2 === 0 ? 0.55 : -0.45) + w * 1.25;
        const wx = cx + Math.cos(angle) * sphereR * (0.28 + (w % 3) * 0.1);
        const wy = cy + Math.sin(angle * 0.85) * sphereR * 0.26;
        const wr = sphereR * (0.58 + 0.12 * Math.sin(ts * 0.0018 + w));
        const wispGrad = ctx.createRadialGradient(wx, wy, 2, wx, wy, wr);
        wispGrad.addColorStop(
          0,
          w % 2 === 0
            ? `rgba(165, 243, 252, ${0.28 + smoothedEnergy * 0.26})`
            : `rgba(56, 189, 248, ${0.24 + smoothedEnergy * 0.22})`
        );
        wispGrad.addColorStop(0.55, `rgba(${rgb}, ${0.12 + smoothedEnergy * 0.12})`);
        wispGrad.addColorStop(1, "rgba(8, 47, 73, 0)");
        ctx.fillStyle = wispGrad;
        ctx.beginPath();
        ctx.arc(wx, wy, wr, 0, Math.PI * 2);
        ctx.fill();
      }

      // Soft translucent atmospheric jet-stream currents (subtle aurora arcs)
      for (let r = 0; r < 3; r += 1) {
        const tilt = (r * Math.PI) / 3 + phaseOuter * (r % 2 === 0 ? 0.65 : -0.5);
        const rx = sphereR * 0.92;
        const ry = sphereR * (0.26 + 0.14 * Math.sin(ts * 0.0016 + r));
        ctx.save();
        ctx.translate(cx, cy);
        ctx.rotate(tilt);
        ctx.strokeStyle = `rgba(207, 250, 254, ${0.18 + smoothedEnergy * 0.22})`;
        ctx.lineWidth = 3.2;
        ctx.beginPath();
        ctx.ellipse(0, 0, rx, Math.max(6, Math.abs(ry)), 0, 0, Math.PI * 2);
        ctx.stroke();
        ctx.restore();
      }

      // Inner diffused sun/plasma glow inside cloud cover
      const innerBloom = ctx.createRadialGradient(
        cx - sphereR * 0.1,
        cy - sphereR * 0.1,
        1,
        cx,
        cy,
        sphereR * 0.72
      );
      innerBloom.addColorStop(0, `rgba(240, 253, 255, ${0.78 + smoothedEnergy * 0.2})`);
      innerBloom.addColorStop(0.4, `rgba(${rgb}, ${0.34 + smoothedEnergy * 0.3})`);
      innerBloom.addColorStop(1, "rgba(34, 211, 238, 0)");
      ctx.fillStyle = innerBloom;
      ctx.beginPath();
      ctx.arc(cx, cy, sphereR * 0.72, 0, Math.PI * 2);
      ctx.fill();
      ctx.restore();

      // Feathered atmospheric Fresnel horizon glow (soft haze instead of hard line)
      const limbHalo = ctx.createRadialGradient(
        cx,
        cy,
        sphereR * 0.84,
        cx,
        cy,
        sphereR * 1.18
      );
      limbHalo.addColorStop(0, "rgba(186, 245, 255, 0)");
      limbHalo.addColorStop(0.45, `rgba(165, 243, 252, ${0.46 + smoothedEnergy * 0.34})`);
      limbHalo.addColorStop(0.7, `rgba(${rgb}, ${0.24 + smoothedEnergy * 0.22})`);
      limbHalo.addColorStop(1, "rgba(34, 211, 238, 0)");
      ctx.fillStyle = limbHalo;
      ctx.beginPath();
      ctx.arc(cx, cy, sphereR * 1.18, 0, Math.PI * 2);
      ctx.fill();

      // Drifting ionized atmospheric particles with soft halos
      for (let i = 0; i < particles.length; i += 1) {
        const p = particles[i];
        if (!p) continue;
        p.theta += p.speed * (0.65 + smoothedSpeed * 0.55);
        const orbitR = baseR * p.radius * (1 + smoothedEnergy * 0.18);
        const pxPos = cx + Math.cos(p.theta) * orbitR;
        const pyPos = cy + Math.sin(p.theta) * orbitR * Math.cos(p.phi);
        const twinkle = 0.5 + 0.5 * Math.sin(ts * 0.004 + i);

        ctx.fillStyle = `rgba(103, 232, 249, ${p.alpha * 0.28 * twinkle})`;
        ctx.beginPath();
        ctx.arc(pxPos, pyPos, p.size * 2.4, 0, Math.PI * 2);
        ctx.fill();

        ctx.fillStyle = `rgba(224, 249, 255, ${p.alpha * twinkle})`;
        ctx.beginPath();
        ctx.arc(pxPos, pyPos, p.size * 0.9, 0, Math.PI * 2);
        ctx.fill();
      }

      ctx.restore();

      // Render mirrored audio waveform below status pill
      const waveCanvas = waveCanvasRef.current;
      if (waveCanvas) {
        const wCtx = waveCanvas.getContext("2d");
        if (wCtx) {
          const wWidth = waveCanvas.clientWidth || 260;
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

          const bars = 46;
          const midY = wHeight / 2;
          const step = wWidth / bars;
          const barW = Math.max(1.5, step * 0.45);

          for (let b = 0; b < bars; b += 1) {
            const centerFalloff = 1 - Math.abs((b - (bars - 1) / 2) / (bars / 2));
            let val = 0;
            if (currentAnalyser && (currentState === "listening" || currentState === "speaking")) {
              const binIdx = Math.floor((b / bars) * (freqData.length * 0.65));
              val = (freqData[binIdx] ?? 0) / 255;
            } else if (currentState === "thinking") {
              val = 0.25 + 0.25 * Math.abs(Math.sin(ts * 0.007 + b * 0.38));
            } else {
              val = 0.1 + 0.12 * Math.abs(Math.sin(ts * 0.0028 + b * 0.34));
            }

            const amp = Math.max(2, (val * 0.85 + 0.08) * (wHeight * 0.46) * (0.35 + centerFalloff * 0.85));
            const x = b * step + (step - barW) / 2;
            const alpha = 0.32 + Math.min(0.68, val * 0.7 + centerFalloff * 0.22);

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

    rafId = requestAnimationFrame(renderFrame);
    return () => cancelAnimationFrame(rafId);
  }, []);

  const pillDotClass =
    state === "listening"
      ? "animate-ping bg-cyan-300"
      : state === "speaking"
        ? "animate-pulse bg-sky-300"
        : state === "thinking"
          ? "animate-spin bg-amber-300"
          : handsFreeActive
            ? "bg-emerald-400"
            : "bg-cyan-400/75";

  const pillStatusText =
    state === "standby"
      ? handsFreeActive
        ? "STANDBY • TAP ORB TO SPEAK"
        : "STANDBY • TAP ORB OR ACTIVATE VOICE"
      : statusLabel;

  return (
    <div className="flex flex-col items-center justify-center select-none">
      <button
        type="button"
        onClick={onClick}
        aria-label={`Jarvis 3D Core (${state})`}
        style={{ perspective: "960px" }}
        className="group relative flex h-80 w-80 items-center justify-center rounded-full transition-transform duration-300 hover:scale-[1.02] active:scale-[0.98] sm:h-[400px] sm:w-[400px] lg:h-[min(470px,58dvh)] lg:w-[min(470px,58dvh)] xl:h-[min(520px,62dvh)] xl:w-[min(520px,62dvh)]"
      >
        {/* GPU-Accelerated 3D Tilted Orbital Rings */}
        <div
          className="pointer-events-none absolute inset-0 flex items-center justify-center"
          style={{ transformStyle: "preserve-3d" }}
        >
          <div
            ref={ring1Ref}
            style={{ willChange: "transform" }}
            className="absolute h-[88%] w-[88%] rounded-full border border-cyan-300/35 shadow-[0_0_28px_rgba(34,211,238,0.22),inset_0_0_18px_rgba(34,211,238,0.14)]"
          >
            <span className="absolute -top-1 left-1/2 h-2 w-2 -translate-x-1/2 rounded-full bg-cyan-100 shadow-[0_0_14px_#67e8f9]" />
          </div>

          <div
            ref={ring2Ref}
            style={{ willChange: "transform" }}
            className="absolute h-[96%] w-[96%] rounded-full border border-sky-400/28 shadow-[0_0_24px_rgba(56,189,248,0.18)]"
          >
            <span className="absolute -bottom-1 left-1/2 h-1.5 w-1.5 -translate-x-1/2 rounded-full bg-sky-100 shadow-[0_0_12px_#7dd3fc]" />
          </div>

          <div
            ref={ring3Ref}
            style={{ willChange: "transform" }}
            className="absolute h-[78%] w-[78%] rounded-full border border-dashed border-cyan-300/30"
          />
        </div>

        {/* High-DPI 2D Volumetric Core & Particle Canvas */}
        <canvas ref={coreCanvasRef} className="relative z-10 h-full w-full" />
      </button>

      {/* Glass Status Pill + Synced Audio Waveform */}
      <div className="-mt-4 flex flex-col items-center gap-2 text-center">
        <button
          type="button"
          onClick={onClick}
          className="hud-glass-panel inline-flex items-center gap-2.5 rounded-full px-4 py-1.5 font-mono text-[11px] font-semibold uppercase tracking-[0.2em] text-cyan-200 transition hover:border-cyan-400/60"
        >
          <span className={`h-2 w-2 rounded-full ${pillDotClass}`} />
          <span>{pillStatusText}</span>
        </button>

        <canvas
          ref={waveCanvasRef}
          aria-hidden="true"
          className="h-9 w-64 sm:w-80"
        />
      </div>
    </div>
  );
}
