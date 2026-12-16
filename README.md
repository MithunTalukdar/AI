<div align="center">
  <img src="frontend/public/icons/icon-192.png" alt="J.A.R.V.I.S Logo" width="88" height="88" />

  <h1>J.A.R.V.I.S</h1>
  <p><strong>A voice-first Windows desktop overlay and personal AI assistant.</strong></p>

  <p>
    <a href="https://github.com/MithunTalukdar/AI/releases/latest">
      <img src="https://img.shields.io/github/v/release/MithunTalukdar/AI?style=for-the-badge&color=06b6d4&label=Latest%20Release" alt="Latest Release" />
    </a>
    <img src="https://img.shields.io/badge/Platform-Windows%2010%20%2F%2011-0f172a?style=for-the-badge&logo=windows" alt="Windows 10 and 11" />
    <img src="https://img.shields.io/badge/Voice-English%20%26%20Bengali-0f172a?style=for-the-badge" alt="English and Bengali Voice" />
  </p>

  <p>
    <a href="https://landing-page-pi-seven-22.vercel.app"><strong>Download Website</strong></a> •
    <a href="https://github.com/MithunTalukdar/AI/releases/latest"><strong>GitHub Releases (.exe)</strong></a> •
    <a href="#installation"><strong>Installation</strong></a> •
    <a href="#features"><strong>Features</strong></a>
  </p>
</div>

<br />

<p align="center">
  <img src="docs/jarvis-preview.jpg" alt="J.A.R.V.I.S Windows Desktop Overlay Preview" width="100%" />
</p>

---

## Overview

**J.A.R.V.I.S** lives cleanly on top of your Windows desktop as a frameless, frosted-glass assistant. Summon it anytime with a global keyboard shortcut, speak naturally in **English or Bengali**, launch apps, control Chrome tabs and system settings, manage Gmail and Calendar, or collapse it into a compact floating bubble in the corner of your screen.

---

<h2 id="features">Features</h2>

| Capability | What it delivers |
| :--- | :--- |
| **Desktop Overlay & Floating Bubble** | Frameless, always-on-top frosted HUD with click-through transparency, draggable Floating Bubble mode, and multi-monitor positioning. |
| **Hands-Free Bilingual Voice** | Always-listening mode and instant voice capture for English, Bengali, and mixed Benglish with smooth voice replies. |
| **Windows 11 System Control** | Open installed apps, manage active windows, adjust volume or screen brightness, control media playback, and search files by voice. |
| **Smart Browser Control** | Open sites, search Google or YouTube in new tabs, switch tabs, and highlight information directly inside Chrome. |
| **Gmail, Calendar & Memory** | Check your inbox, view events, save personal preferences for long-term recall, and confirm sensitive actions before execution. |
| **System Tray & Auto-Updates** | Quiet background tray residency, optional Windows startup launch, single-instance protection, and seamless GitHub Release updates. |

---

<h2 id="installation">Installation (Windows 10 &amp; 11)</h2>

No Node.js, Python, or developer setup is required to run the desktop installer.

1. Download the installer from the **[Download Website](https://landing-page-pi-seven-22.vercel.app)** or **[GitHub Releases](https://github.com/MithunTalukdar/AI/releases/latest)**:
   - `Jarvis-Setup-<version>-x64.exe` — Standard 64-bit Windows PCs *(recommended)*
   - `Jarvis-Setup-<version>-arm64.exe` — Windows ARM64 devices
2. Run the `.exe` setup wizard to install **Jarvis AI Assistant** and create Start Menu / Desktop shortcuts.
   > **Note:** Unsigned builds may show Windows Defender SmartScreen on first launch. Click **More info** → **Run anyway**.
3. Open **Jarvis AI Assistant** and connect your personal Jarvis backend server (defaults to `http://localhost:8000/api/v1` when running locally).

### Desktop Controls

- **`Ctrl + Shift + Space`** — Show or hide the overlay anywhere on Windows *(configurable in Settings)*.
- **Floating Bubble Toggle** — Collapse the HUD into a compact orb you can drag anywhere on screen.
- **System Tray Menu** — Right-click the tray icon for **Open Jarvis**, **Hide Jarvis**, **Launch at startup**, **Check for updates**, or **Quit application**.

---

<details>
<summary><strong>Developer &amp; Self-Hosting Guide</strong> (Repository structure, local run &amp; build commands)</summary>

<br />

### Repository Structure

```text
.
├── frontend/         # Next.js HUD + Electron desktop wrapper & NSIS installer config
├── backend/          # FastAPI API server, tool orchestration, memory & voice engine
├── windows_bridge/   # Local Windows 11 companion agent (apps, browser, media, files)
├── landing-page/     # Standalone Next.js download site (Vercel-ready)
└── .github/          # Automated Windows NSIS CI/CD release workflow
```

### Quick Local Run (Windows PowerShell)

1. **Start Backend API:**
   ```powershell
   cd backend
   uv sync --extra dev
   Copy-Item .env.example .env   # Fill in your API keys & MongoDB URI
   .\.venv\Scripts\uvicorn.exe app.main:app --reload --host 0.0.0.0 --port 8000
   ```
2. **Start Windows 11 Bridge *(optional, for local PC voice control)*:**
   ```powershell
   cd windows_bridge
   uv sync --extra dev
   Copy-Item .env.example .env   # Match BRIDGE_SECRET with backend/.env
   .\start_jarvis_bridge.ps1
   ```
3. **Run Desktop Overlay in Dev Mode or Build `.exe` Installers:**
   ```powershell
   cd frontend
   npm install
   npm run desktop:dev           # Launch dev Electron overlay
   npm run desktop:dist          # Build NSIS installers into frontend/release/
   ```
4. **Run Landing Page (`landing-page/`):**
   ```powershell
   cd landing-page
   npm install
   npm run dev
   ```
   Deploy directly on Vercel with **Root Directory** set to `landing-page`.

For full Windows Bridge & Chrome CDP setup details, see [windows_bridge/README.md](windows_bridge/README.md).

</details>

---

<div align="center">
  <sub>Built for Windows 10 &amp; 11 • Automatic updates powered by GitHub Releases</sub>
</div>
