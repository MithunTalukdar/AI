# Jarvis Windows 11 Laptop Control Bridge

The **Windows Bridge** runs natively on your Windows 11 laptop and connects outbound to your Jarvis FastAPI backend over an authenticated WebSocket (`/api/v1/bridge/ws`), enabling full hands-free PC control:

1. **Direct App & Window Control (`app_control.py`):**
   - `open_app(app_name)` — launches Chrome, VS Code, Spotify, MS Word, File Explorer, Terminal, or installed Start Menu / Registry / UWP apps directly (`shell=False`).
   - `manage_window(action, app_name)` — focuses, minimizes, maximizes, restores, lists, or closes (`requires_approval=True`) open windows via `pygetwindow` & Win32 API.
2. **Chrome CDP Tab Control & Cyan Highlighting (`browser_control.py`):**
   - Connects over `--remote-debugging-port=9222` to open URLs, search Google/YouTube directly in new tabs, list/switch/close tabs, and inject glowing Jarvis cyan highlight overlays around matched text or CSS selectors.
3. **File Search & Organization (`file_control.py`):**
   - `search_files` across Desktop, Documents, Downloads, and Projects; `open_file_or_folder` in default Windows app or VS Code; `create_or_organize_file` with strict HITL approval on `delete`, `overwrite`, `move`, and `rename`.
4. **System, Audio, Brightness & Media (`system_control.py`):**
   - `set_volume` (`pycaw`), `set_brightness` (`screen-brightness-control`), `media_control` (Spotify/YouTube play/pause/next/previous), `get_system_status` (`psutil` CPU/RAM/Battery), and `run_powershell` (`requires_approval=True` on any mutating or shutdown command).
5. **Coding Agent Delegation (`coding_agent.py`):**
   - `delegate_to_antigravity` runs headless `agy` CLI (max 2-round Gemini review loop), opens finished code in VS Code, and launches local preview URLs automatically in Chrome.

---

## 1. Install Dependencies (Windows 11 PowerShell)

```powershell
cd d:\jarves\windows_bridge

# Using uv (recommended)
uv sync --extra dev

# Or standard pip inside a Python 3.11+ venv:
# python -m venv .venv
# .\.venv\Scripts\Activate.ps1
# pip install -e ".[dev]"

Copy-Item .env.example .env
```

### Optional: Offline `"Hey Jarvis"` Wake-Word (`openWakeWord`)
```powershell
cd d:\jarves\windows_bridge
uv sync --extra dev --extra wakeword
uv pip install --no-deps openwakeword
```

---

## 2. Configure Pairing (`BRIDGE_SECRET` or Registered Token)

### Option A: Shared `BRIDGE_SECRET` (Fastest)
Set the exact same random secret string in both:
- `d:\jarves\backend\.env` -> `BRIDGE_SECRET=<your-secret>`
- `d:\jarves\windows_bridge\.env` -> `BRIDGE_SECRET=<your-secret>`

### Option B: Per-Bridge Token (Via Jarvis HUD UI)
1. Open Jarvis PWA -> **Settings** -> **Windows 11 Bridge**.
2. Register your laptop and copy `BRIDGE_ID` and `BRIDGE_AUTH_TOKEN` into `d:\jarves\windows_bridge\.env`.

---

## 3. One-Click Start & Chrome Debugging Launchers

1. **Start the Windows 11 Bridge Agent:**
   - Double-click **`d:\jarves\windows_bridge\start_jarvis_bridge.bat`** (or run `.\start_jarvis_bridge.ps1`).
   - Once connected, the top header in the Jarvis HUD turns green: **`PC Bridge: Online`**.

2. **Enable Live Chrome Tab Control & Glowing Cyan Highlighting:**
   - Double-click **`d:\jarves\windows_bridge\launch_jarvis_chrome.bat`** to start Chrome with `--remote-debugging-port=9222` and a persistent profile (`%LOCALAPPDATA%\Jarvis\ChromeDebugProfile`).
   - Note: If Chrome is not already running on port 9222 when you issue a browser voice command, Jarvis automatically attempts to launch that debug profile too.

---

## 4. Connect Remotely via Cloudflare Tunnel (`wss://`)

```powershell
winget install --id Cloudflare.cloudflared -e
cloudflared tunnel --url http://localhost:8000
```
Set `JARVIS_BACKEND_WS_URL=wss://<your-tunnel-domain>/api/v1/bridge/ws` in `windows_bridge\.env`.

---

## 5. Run Tests & Linter

```powershell
cd d:\jarves\windows_bridge
.\.venv\Scripts\pytest.exe -v
.\.venv\Scripts\ruff.exe check src tests
```
