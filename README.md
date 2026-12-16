# Jarvis Master App — Personal AI Assistant (Phase 1)

**Jarvis Master App** is a production-grade personal AI assistant built as a clean 3-folder monorepo for a **Windows 11 laptop** and **Android phone** (via installable Progressive Web App, a **Phase 2 Windows 11 Bridge**, and ready API contracts for an Android Companion App in Phase 4).

---

## Monorepo Architecture

```text
d:\jarves\
├── frontend/         # Next.js (App Router, TypeScript strict, Tailwind CSS, PWA)
├── backend/          # Python 3.11+ FastAPI + google-genai (gemini-4-hydrogen) + MongoDB Atlas
└── windows_bridge/   # Phase 2 Windows 11 Bridge (authenticated WSS, Antigravity CLI, PowerShell, openWakeWord)
```

### Key Capabilities (Phase 1)
1. **Gemini 4 Hydrogen Brain & Modular Tool Registry (`/backend/app/tools`):**
   - Uses official `google-genai` SDK with `gemini-4-hydrogen` (`thinking_level` + manual function-calling loop).
   - Preserves encrypted `thought_signature` parts across multi-turn and paused approval turns.
   - Pluggable `ToolRegistry` cleanly separates tool schemas, execution, and `requires_approval` gates.
2. **Human-in-the-Loop (HITL) Approval System:**
   - Any tool marked `requires_approval=True` (`delete_memory`, `dispatch_device_action`, `queue_windows_bridge_command`) pauses execution, persists state in MongoDB, and pushes a live **Approve / Reject** card to the PWA.
3. **Two-Tier Memory (MongoDB Atlas via `pymongo.AsyncMongoClient`):**
   - **Short-term:** `sessions` and `messages` collections indexed by `(session_id, created_at)`.
   - **Long-term:** `memories` collection storing user facts, categories, and 768-D embeddings (`gemini-embedding-001`).
   - Built-in `save_memory` and `search_memory` Gemini tools using **Atlas Vector Search (`$vectorSearch`)** with an **automatic local cosine-similarity fallback** if the Vector Search index is not yet created.
4. **Hybrid Voice Engine (ElevenLabs + Free Fallback):**
   - Synthesizes speech via **ElevenLabs API** (`AsyncElevenLabs`) and automatically falls back to free Microsoft Neural **`edge-tts`** (`en-GB-RyanNeural` for English, `bn-IN-BashkarNeural` for Bengali) whenever `ELEVENLABS_API_KEY` is blank or quota/API errors occur.
   - PWA microphone recording sends audio directly to `gemini-4-hydrogen` (`/api/v1/voice/transcribe`) for English & Bengali voice input.
5. **Future-Proof Mobile Device API (Phase 4 Contract):**
   - Exposes `POST /api/v1/devices/register`, `GET /api/v1/devices`, `POST /api/v1/devices/{device_id}/action`, and `WS /api/v1/devices/{device_id}/ws` ready for Android Companion App or MacroDroid webhooks.

---

## MongoDB Atlas Vector Search Index Setup

Jarvis automatically runs with its local cosine-similarity fallback on first launch so the app never crashes if you have not created the Atlas Vector Search index yet. For full Atlas-native vector retrieval, create a **Vector Search Index** in MongoDB Atlas:

- **Database:** `jarvis_master` (or your `MONGODB_DB_NAME`)
- **Collection:** `memories`
- **Index Name:** `jarvis_memories_vector_index` (must match `ATLAS_VECTOR_INDEX_NAME` in `.env`)
- **Index Definition (JSON):**

```json
{
  "fields": [
    {
      "type": "vector",
      "path": "embedding",
      "numDimensions": 768,
      "similarity": "cosine"
    },
    {
      "type": "filter",
      "path": "user_id"
    },
    {
      "type": "filter",
      "path": "category"
    }
  ]
}
```

---

## Setup & Running on Windows 11 (PowerShell)

### Prerequisites
- **Python 3.11+** (or [`uv`](https://docs.astral.sh/uv/) recommended)
- **Node.js 20+** and `npm`
- **MongoDB Atlas** cluster URI (or local MongoDB instance)
- **Google Gemini API Key** (`GEMINI_API_KEY`)
- *(Optional)* **ElevenLabs API Key** (`ELEVENLABS_API_KEY`) — leave blank to use free `edge-tts` immediately

---

### 1. Backend Setup (`/backend`)

Open Windows PowerShell in `d:\jarves\backend`:

```powershell
cd d:\jarves\backend

# Option A: Using uv (recommended, fastest)
uv sync --extra dev

# Option B: Using standard Python venv
# python -m venv .venv
# .\.venv\Scripts\Activate.ps1
# pip install -e ".[dev]"

# Create .env from template
Copy-Item .env.example .env
```

Generate a strong `JWT_SECRET` in PowerShell and paste it into `d:\jarves\backend\.env` along with `GEMINI_API_KEY` and `MONGODB_URI`:

```powershell
.\.venv\Scripts\python.exe -c "import secrets; print(secrets.token_urlsafe(48))"
```

Start the FastAPI backend:

```powershell
cd d:\jarves\backend
.\.venv\Scripts\uvicorn.exe app.main:app --reload --host 0.0.0.0 --port 8000
```

API health check: [http://localhost:8000/api/v1/health](http://localhost:8000/api/v1/health)  
Interactive Swagger docs: [http://localhost:8000/docs](http://localhost:8000/docs)

---

### 2. Frontend PWA Setup (`/frontend`)

Open a second PowerShell window in `d:\jarves\frontend`:

```powershell
cd d:\jarves\frontend
npm install
Copy-Item .env.example .env.local
```

Run in development mode:

```powershell
npm run dev
```

Or build & run in production mode (enables the PWA Service Worker `/sw.js` and offline fallback):

```powershell
npm run build
npm run start
```

Open [http://localhost:3000](http://localhost:3000) in Edge/Chrome on Windows 11.

#### First-Run Login
On first launch, Jarvis opens **Initialize Owner Vault**:
1. Enter your personal `username`, strong master `password` (min. 8 chars), and optional 4–8 digit Quick `PIN`.
2. Registration permanently locks once your owner account is created.
3. Thereafter you can unlock Jarvis with either your master password or Quick PIN.

#### Using on Android Phone (PWA)
- To test on Android on the same Wi-Fi LAN, set `NEXT_PUBLIC_API_URL=http://<YOUR_LAPTOP_LAN_IP>:8000/api/v1` in `frontend\.env.local`, add your laptop LAN origin to `CORS_ORIGINS` in `backend\.env`, and expose via HTTPS (e.g., Tailscale Serve / Cloudflare Tunnel) so Android Chrome grants microphone access & PWA installability.

---

## Automated Verification & Tests

### Run Backend Tests & Linter (`pytest` + `ruff`)
The backend test suite uses an async in-memory MongoDB test double and deterministic fakes so it runs offline with zero external keys required:

```powershell
cd d:\jarves\backend
.\.venv\Scripts\pytest.exe -v
.\.venv\Scripts\ruff.exe check app tests
```

### Run Frontend Typecheck, Lint & Production Build

```powershell
cd d:\jarves\frontend
npm run typecheck
npm run lint
npm run build
```

---

## Phase 2: Full Windows 11 Laptop Control & Bridge Setup

See [windows_bridge/README.md](windows_bridge/README.md) for complete setup instructions covering:
- **Zero-friction pairing:** Set matching `BRIDGE_SECRET` in `backend\.env` and `windows_bridge\.env` (or register a bridge token in **Settings -> Windows 11 Bridge**), then double-click `start_jarvis_bridge.bat`
- **Direct App & Window Control (`app_control.py`):** `open_app` (Start Menu / Registry App Paths / UWP lookup) & `manage_window` (`pygetwindow` focus, minimize, maximize, close)
- **Chrome Tab Control & Cyan Highlighting (`browser_control.py`):** Launch Chrome via `windows_bridge\launch_jarvis_chrome.bat` (`--remote-debugging-port=9222`) to open URLs, search Google/YouTube, list/switch/close tabs, and visually highlight text or elements in glowing cyan
- **File Search & Organization (`file_control.py`):** `search_files`, `open_file_or_folder`, and approval-gated `create_or_organize_file`
- **Audio, Display, Media & System Telemetry (`system_control.py`):** `set_volume` (`pycaw`), `set_brightness` (`screen-brightness-control`), `media_control`, `get_system_status` (`psutil`), and approval-gated `run_powershell`
- **Coding Agent (`coding_agent.py`):** `delegate_to_antigravity` creates projects cleanly, runs `agy` CLI, opens in VS Code, and launches local preview in Chrome automatically

Quick start (Windows PowerShell):

```powershell
cd d:\jarves\windows_bridge
uv sync --extra dev          # or: pip install -e ".[dev]"
Copy-Item .env.example .env  # set matching BRIDGE_SECRET from backend\.env
.\.venv\Scripts\pytest.exe -v

# Start the local bridge (or double-click start_jarvis_bridge.bat)
.\start_jarvis_bridge.ps1

# Launch Chrome with CDP port 9222 for tab control & glowing cyan highlighting
.\launch_jarvis_chrome.bat
```

---

## Mobile Companion API Contract (Phase 4 Ready)

| Method | Endpoint | Purpose |
| :--- | :--- | :--- |
| `POST` | `/api/v1/devices/register` | Register Android Companion / MacroDroid webhook; returns one-time `device_token` |
| `GET` | `/api/v1/devices` | List registered devices and online/offline status |
| `POST` | `/api/v1/devices/{device_id}/action` | Dispatch typed action via live Device WebSocket, webhook POST, or queued Phase 4 stub |
| `WS` | `/api/v1/devices/{device_id}/ws?token=...` | Persistent authenticated WebSocket for heartbeats, action push, and `action_ack` |

---

## Windows 11 Desktop Overlay App (`frontend/electron` + Electron Builder)

Jarvis Master App packages the existing Next.js HUD into a standalone, native Windows desktop overlay—end users do **not** need Node.js, npm, or developer tooling installed.

### Architecture & Key Features
- **Embedded Next.js Server (`frontend/electron/nextServer.ts`)**: Runs Next.js `output: "standalone"` (`server.js`) inside Electron's built-in Node runtime (`ELECTRON_RUN_AS_NODE=1`) bound to `127.0.0.1` on an ephemeral free port, preserving full Next.js server capabilities.
- **Frameless Transparent Overlay (`frontend/electron/overlayManager.ts`)**:
  - Frameless, transparent, always-on-top multi-monitor overlay window with saved bounds/monitor placement in `%APPDATA%\Jarvis AI Assistant\desktop-config.json`.
  - Click-through background transparency (`setIgnoreMouseEvents(true, { forward: true })`) automatically lets clicks pass through empty areas to underlying Windows apps while keeping interactive HUD controls (`[data-jarvis-interactive]`) clickable.
  - Switch seamlessly between **Expanded HUD** and a draggable **Collapsed Floating Bubble**, or toggle visibility anytime with the configurable global hotkey (`CommandOrControl+Shift+Space` by default).
- **Windows Startup & System Tray (`frontend/electron/trayAndUpdater.ts`)**:
  - Single-instance lock (`requestSingleInstanceLock`) focuses/expands the existing instance if launched twice.
  - Enabled by default on first run to launch silently at Windows login (`launchAtStartup: true`, with clear onboarding disclosure and toggle inside **Settings** and the Tray menu).
  - Closing the overlay hides to the System Tray with actions: **Open Jarvis**, **Hide Jarvis**, **Launch at startup**, **Check for updates**, and **Quit application**.
  - Hidden/tray-minimized windows pause `requestAnimationFrame` canvas rendering cleanly so background idle CPU stays minimal.
- **Zero-Secret Packaging (`frontend/scripts/prepare-desktop.mjs` & `frontend/electron-builder.yml`)**:
  - `.env*` files are explicitly stripped from `.next/standalone` and excluded from Electron ASAR bundles so private API keys are never shipped inside installers.
  - Runtime backend connection URL (default `http://localhost:8000`) is configurable directly in the desktop offline screen or **Settings**.

### Desktop Development & NSIS Installer Build Commands (Windows PowerShell)

Run Next.js dev mode inside the native Electron overlay:

```powershell
Set-Location d:\jarves\frontend
npm run desktop:dev
```

Typecheck, lint, and build self-contained Windows NSIS installers (`x64` & `arm64`):

```powershell
Set-Location d:\jarves\frontend
npm run typecheck
npm run typecheck:electron
npm run lint
npm run desktop:dist
```

Generated artifacts appear in `d:\jarves\frontend\release\`:
- `Jarvis-Setup-<version>-x64.exe` (Windows 10/11 64-bit x64)
- `Jarvis-Setup-<version>-arm64.exe` (Windows 11 ARM64)
- `Jarvis-Setup-<version>.exe` (combined dual-arch installer)
- `latest.yml` and `.blockmap` files for `electron-updater`

> [!NOTE]
> **Windows SmartScreen Notice:** Without an EV/OV Authenticode code-signing certificate (`WIN_CSC_LINK` + `WIN_CSC_KEY_PASSWORD`), Windows SmartScreen may show *"Windows protected your PC"* on first run. Click **More info** -> **Run anyway**.

---

## Automated GitHub Releases & Auto-Updater

- **CI/CD Workflow ([`.github/workflows/release.yml`](.github/workflows/release.yml))**: Triggers on any pushed version tag matching `v*` (e.g., `v1.0.0`) or manual `workflow_dispatch`, builds Next.js standalone + Electron + Windows NSIS installers (`--x64 --arm64 --publish always`), and publishes installers + `latest.yml` to GitHub Releases.
- **In-App Auto-Updates (`electron-updater`)**: Installed desktop builds check GitHub Releases automatically (`MithunTalukdar/AI`) and prompt inside Settings or the System Tray to download and restart to install updates without manual reinstallation.
- **Create & Push a Release Tag**:
  ```powershell
  git tag v1.0.0
  git push origin v1.0.0
  ```

---

## Download Landing Page (`landing-page/`)

An independent Next.js App Router product download website that runs cleanly on Vercel without requiring Electron or the FastAPI backend.

- **Dynamic Release Endpoints**:
  - `GET /api/latest-release` fetches the latest published release metadata and `.exe` asset sizes from GitHub Releases.
  - `GET /api/download?arch=x64` (and `arch=arm64`) resolves the matching installer asset directly from GitHub's latest release.
- **Local Verification Commands (Windows PowerShell)**:
  ```powershell
  Set-Location d:\jarves\landing-page
  npm install
  npm run typecheck
  npm run lint
  npm run build
  npm run start
  ```
- **Deploy to Vercel**: Connect this repository in Vercel, set **Root Directory** to `landing-page`, keep default Next.js build settings, and deploy (`GITHUB_TOKEN` is optional for higher GitHub API rate limits; `NEXT_PUBLIC_GITHUB_REPO` defaults to `MithunTalukdar/AI`).

