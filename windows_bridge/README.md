# Jarvis Windows 11 Bridge (Phase 2)

The **Windows Bridge** runs natively on your Windows 11 laptop and connects outbound to your Jarvis FastAPI backend over an authenticated WebSocket (`/api/v1/bridge/ws`), enabling Jarvis to:
1. **`delegate_to_antigravity(task, workspace_path)`** — Invoke local `agy` CLI (or Antigravity IDE / VS Code workspace fallback) inside `ALLOWED_WORKSPACES`, with a **max 2-round Gemini review loop** and HITL approval gate.
2. **`open_windows_app(app_name)`** — Launch desktop applications safely without `shell=True`.
3. **`run_powershell(command)`** — Run PowerShell queries (with automatic **HITL approval gating** for destructive, mutating, piped, or chained commands).
4. **Optional `"Hey Jarvis"` Wake-Word Listener (`openWakeWord`)** — Hands-free offline wake-word detection using ONNX Runtime + `sounddevice` that captures your spoken command via VAD and streams it straight to Jarvis over the authenticated bridge WebSocket.

---

## 1. Install Dependencies (Windows PowerShell)

```powershell
cd d:\jarves\windows_bridge
uv sync --extra dev
Copy-Item .env.example .env
```

### Optional: Enable Offline `"Hey Jarvis"` Wake-Word (`openWakeWord`)
Windows uses `onnxruntime` for `openWakeWord`. To install cleanly without `tflite-runtime` Linux wheel conflicts on Python 3.12–3.14:

```powershell
cd d:\jarves\windows_bridge
uv sync --extra dev --extra wakeword
uv pip install --no-deps openwakeword
```

Verify Windows recognizes your microphone:

```powershell
.\.venv\Scripts\python.exe -c "import sounddevice as sd; print(sd.query_devices())"
```

---

## 2. Register & Configure Bridge Credentials

1. Open Jarvis PWA -> **Settings** -> **Windows 11 Bridge (Phase 2)**.
2. Enter your laptop name and click **Register Bridge**.
3. Copy the generated `BRIDGE_ID=...` and `BRIDGE_AUTH_TOKEN=...` into `d:\jarves\windows_bridge\.env`.
4. Set `ALLOWED_WORKSPACES` (e.g., `d:\projects,d:\jarves`) to restrict where `delegate_to_antigravity` may write.

---

## 3. Connect Securely via Cloudflare Tunnel (`wss://`)

If you host Jarvis Backend on your laptop or home server and want your Android PWA and Windows Bridge to connect securely over HTTPS/WSS from anywhere without port forwarding:

### Install `cloudflared` on Windows
```powershell
winget install --id Cloudflare.cloudflared -e
```

### Option A: Quick Tunnel (Instant Temporary `wss://` URL)
```powershell
cloudflared tunnel --url http://localhost:8000
```
Cloudflare outputs `https://<random-subdomain>.trycloudflare.com`. Use `wss://<random-subdomain>.trycloudflare.com/api/v1/bridge/ws` in `windows_bridge\.env`.

### Option B: Named Persistent Tunnel (`config.yml`)
1. Authenticate and create a named tunnel:
   ```powershell
   cloudflared tunnel login
   cloudflared tunnel create jarvis-tunnel
   cloudflared tunnel route dns jarvis-tunnel jarvis-api.yourdomain.com
   ```
2. Create `C:\Users\<YourUsername>\.cloudflared\config.yml`:
   ```yaml
   tunnel: <YOUR-TUNNEL-UUID>
   credentials-file: C:\Users\<YourUsername>\.cloudflared\<YOUR-TUNNEL-UUID>.json

   ingress:
     - hostname: jarvis-api.yourdomain.com
       service: http://localhost:8000
     - hostname: jarvis.yourdomain.com
       service: http://localhost:3000
     - service: http_status:404
   ```
3. In the **Cloudflare Dashboard -> your domain -> Network**, ensure **WebSockets** is toggled **On**.
4. Run the tunnel:
   ```powershell
   cloudflared tunnel --config C:\Users\<YourUsername>\.cloudflared\config.yml run jarvis-tunnel
   ```
5. Update `windows_bridge\.env`:
   ```env
   JARVIS_BACKEND_WS_URL=wss://jarvis-api.yourdomain.com/api/v1/bridge/ws
   ```
   And add `https://jarvis.yourdomain.com` to `CORS_ORIGINS` in `backend\.env`.

---

## 4. Run the Windows Bridge

Standard mode:
```powershell
cd d:\jarves\windows_bridge
.\.venv\Scripts\jarvis-bridge.exe
```

With hands-free `"Hey Jarvis"` wake-word enabled:
```powershell
cd d:\jarves\windows_bridge
.\.venv\Scripts\jarvis-bridge.exe --wakeword
```

Run tests & lint:
```powershell
cd d:\jarves\windows_bridge
.\.venv\Scripts\pytest.exe -v
.\.venv\Scripts\ruff.exe check src tests
```
