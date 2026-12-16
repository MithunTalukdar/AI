import { ImageResponse } from "next/og";

export const size = {
  width: 1200,
  height: 630,
};

export const contentType = "image/png";
export const alt = "Jarvis AI Assistant for Windows — Voice-First Desktop AI App";

export default function OpenGraphImage() {
  return new ImageResponse(
    (
      <div
        style={{
          width: "100%",
          height: "100%",
          display: "flex",
          flexDirection: "column",
          justifyContent: "space-between",
          padding: "56px 64px",
          background:
            "radial-gradient(circle at 82% 45%, rgba(34, 211, 238, 0.22), transparent 48%), linear-gradient(135deg, #050911 0%, #091325 55%, #06101f 100%)",
          color: "#f8fafc",
          fontFamily: "system-ui, -apple-system, Segoe UI, sans-serif",
          border: "1px solid rgba(34, 211, 238, 0.25)",
        }}
      >
        {/* Top bar */}
        <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between" }}>
          <div style={{ display: "flex", alignItems: "center", gap: "14px" }}>
            <div
              style={{
                width: "20px",
                height: "20px",
                borderRadius: "9999px",
                backgroundColor: "#22d3ee",
                boxShadow: "0 0 24px #22d3ee",
              }}
            />
            <span
              style={{
                fontSize: "24px",
                fontWeight: 700,
                letterSpacing: "0.24em",
                color: "#e2e8f0",
              }}
            >
              J.A.R.V.I.S
            </span>
          </div>
          <div
            style={{
              display: "flex",
              padding: "8px 18px",
              borderRadius: "9999px",
              border: "1px solid rgba(34, 211, 238, 0.45)",
              backgroundColor: "rgba(34, 211, 238, 0.12)",
              fontSize: "18px",
              color: "#67e8f9",
            }}
          >
            Windows 10 &amp; 11 • Free Desktop Download
          </div>
        </div>

        {/* Center hero row */}
        <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", gap: "48px" }}>
          <div style={{ display: "flex", flexDirection: "column", maxWidth: "740px" }}>
            <div style={{ fontSize: "58px", fontWeight: 700, lineHeight: 1.12, color: "#ffffff" }}>
              Jarvis AI Assistant for Windows
            </div>
            <div
              style={{
                marginTop: "22px",
                fontSize: "26px",
                lineHeight: 1.4,
                color: "#94a3b8",
              }}
            >
              Frameless Gemini-powered desktop overlay with hands-free voice control, Chrome &amp;
              Gmail automation, and System Tray auto-updates.
            </div>
          </div>

          {/* Stylized Orb */}
          <div
            style={{
              width: "240px",
              height: "240px",
              borderRadius: "9999px",
              border: "2px solid rgba(34, 211, 238, 0.55)",
              background:
                "radial-gradient(circle, rgba(34, 211, 238, 0.35) 0%, rgba(14, 165, 233, 0.12) 55%, transparent 72%)",
              display: "flex",
              alignItems: "center",
              justifyContent: "center",
              boxShadow: "0 0 60px rgba(34, 211, 238, 0.25)",
            }}
          >
            <div
              style={{
                width: "136px",
                height: "136px",
                borderRadius: "9999px",
                border: "2px solid rgba(103, 232, 249, 0.75)",
                display: "flex",
                alignItems: "center",
                justifyContent: "center",
              }}
            >
              <div
                style={{
                  width: "52px",
                  height: "52px",
                  borderRadius: "9999px",
                  backgroundColor: "#67e8f9",
                  boxShadow: "0 0 32px #22d3ee",
                }}
              />
            </div>
          </div>
        </div>

        {/* Bottom capability pills */}
        <div style={{ display: "flex", gap: "16px", fontSize: "18px", color: "#cbd5e1" }}>
          <div
            style={{
              padding: "10px 18px",
              borderRadius: "10px",
              border: "1px solid #1e293b",
              backgroundColor: "#0a1220",
            }}
          >
            Ctrl+Shift+Space Hotkey
          </div>
          <div
            style={{
              padding: "10px 18px",
              borderRadius: "10px",
              border: "1px solid #1e293b",
              backgroundColor: "#0a1220",
            }}
          >
            English &amp; Bengali Voice
          </div>
          <div
            style={{
              padding: "10px 18px",
              borderRadius: "10px",
              border: "1px solid #1e293b",
              backgroundColor: "#0a1220",
            }}
          >
            Windows x64 &amp; ARM64 (.exe)
          </div>
        </div>
      </div>
    ),
    { ...size }
  );
}
