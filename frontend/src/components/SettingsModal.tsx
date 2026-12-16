"use client";

import { useEffect, useState, type FormEvent } from "react";
import { Laptop, Mail, Monitor, Settings2, Smartphone, Trash2, Volume2, X } from "lucide-react";
import { jarvisApi } from "@/lib/api";
import {
  BACKEND_URL_STORAGE_KEY,
  getDesktopBridge,
  normalizeBackendApiUrl,
  type DesktopConfig,
  type DesktopUpdateState,
} from "@/lib/desktop";
import type {
  BridgeItem,
  DeviceItem,
  GoogleStatus,
  TTSProvider,
  UserProfile,
  VoiceInputMode,
  VoiceLanguage,
} from "@/lib/schemas";

interface SettingsModalProps {
  token: string;
  user: UserProfile;
  continuousMode: boolean;
  onContinuousModeChange: (enabled: boolean) => void;
  wakeWordOnly: boolean;
  onWakeWordOnlyChange: (enabled: boolean) => void;
  voiceBargeIn: boolean;
  onVoiceBargeInChange: (enabled: boolean) => void;
  googleStatus?: GoogleStatus | null;
  onGoogleStatusChanged?: (status: GoogleStatus) => void;
  onUserUpdated: (user: UserProfile) => void;
  onClose: () => void;
}

export function SettingsModal({
  token,
  user,
  continuousMode,
  onContinuousModeChange,
  wakeWordOnly,
  onWakeWordOnlyChange,
  voiceBargeIn,
  onVoiceBargeInChange,
  googleStatus: initialGoogleStatus = null,
  onGoogleStatusChanged,
  onUserUpdated,
  onClose,
}: SettingsModalProps) {
  const [ttsProvider, setTtsProvider] = useState<TTSProvider>(user.preferences.tts_provider);
  const [language, setLanguage] = useState<VoiceLanguage>(user.preferences.language);
  const [autoSpeak, setAutoSpeak] = useState<boolean>(user.preferences.auto_speak);
  const [voiceInputMode, setVoiceInputMode] = useState<VoiceInputMode>(
    user.preferences.voice_input_mode ?? "gemini_direct"
  );
  const [newPin, setNewPin] = useState("");
  const [saving, setSaving] = useState(false);
  const [statusMsg, setStatusMsg] = useState<string | null>(null);

  // Phase 4 Mobile Device quick registration
  const [devices, setDevices] = useState<DeviceItem[]>([]);
  const [deviceName, setDeviceName] = useState("");
  const [deviceTokenIssued, setDeviceTokenIssued] = useState<string | null>(null);

  // Phase 2 Windows 11 Bridge registration
  const [bridges, setBridges] = useState<BridgeItem[]>([]);
  const [bridgeName, setBridgeName] = useState("");
  const [bridgeCredsIssued, setBridgeCredsIssued] = useState<string | null>(null);

  // Google Workspace OAuth verification
  const [googleStatus, setGoogleStatus] = useState<GoogleStatus | null>(initialGoogleStatus);
  const [googleBusy, setGoogleBusy] = useState(false);
  const [googleNotice, setGoogleNotice] = useState<string | null>(null);

  // Electron desktop settings & auto-updater
  const desktopBridge = getDesktopBridge();
  const [desktopCfg, setDesktopCfg] = useState<DesktopConfig | null>(() =>
    desktopBridge?.getConfigSync() ?? null
  );
  const [desktopShortcut, setDesktopShortcut] = useState<string>(
    desktopCfg?.globalShortcut ?? "CommandOrControl+Shift+Space"
  );
  const [desktopBackendUrl, setDesktopBackendUrl] = useState<string>(
    desktopCfg?.backendUrl ?? "http://localhost:8000/api/v1"
  );
  const [desktopNotice, setDesktopNotice] = useState<string | null>(null);
  const [desktopUpdate, setDesktopUpdate] = useState<DesktopUpdateState>({ status: "idle" });

  useEffect(() => {
    jarvisApi
      .listDevices(token)
      .then(setDevices)
      .catch(() => setDevices([]));
    jarvisApi
      .getGoogleStatus(token)
      .then((st) => {
        setGoogleStatus(st);
        onGoogleStatusChanged?.(st);
      })
      .catch(() => {});

    const refreshBridges = () => {
      jarvisApi
        .listBridges(token)
        .then(setBridges)
        .catch(() => {});
    };
    refreshBridges();
    const bridgeTimer = setInterval(refreshBridges, 3000);
    return () => clearInterval(bridgeTimer);
  }, [token, onGoogleStatusChanged]);

  useEffect(() => {
    const onWindowMessage = (event: MessageEvent) => {
      const data = event.data as { type?: string; message?: string; email?: string } | null;
      if (!data?.type) return;
      if (data.type === "jarvis_google_connected") {
        setGoogleNotice(
          data.email ? `Google verified cleanly (${data.email}).` : "Google account verified."
        );
        jarvisApi
          .getGoogleStatus(token)
          .then((st) => {
            setGoogleStatus(st);
            onGoogleStatusChanged?.(st);
          })
          .catch(() => {});
      } else if (data.type === "jarvis_google_error") {
        setGoogleNotice(data.message || "Google verification was cancelled or blocked.");
      }
    };
    window.addEventListener("message", onWindowMessage);
    const unsubUpdate = desktopBridge?.onUpdateState(setDesktopUpdate);
    return () => {
      window.removeEventListener("message", onWindowMessage);
      unsubUpdate?.();
    };
  }, [desktopBridge, token, onGoogleStatusChanged]);

  async function handleSavePreferences(e: FormEvent) {
    e.preventDefault();
    setSaving(true);
    setStatusMsg(null);
    try {
      const updated = await jarvisApi.updatePreferences(token, {
        tts_provider: ttsProvider,
        language,
        auto_speak: autoSpeak,
        voice_input_mode: voiceInputMode,
        new_pin: newPin.trim() ? newPin.trim() : undefined,
      });
      onUserUpdated(updated);
      setNewPin("");
      setStatusMsg("Settings saved.");
    } catch {
      setStatusMsg("Failed to save settings.");
    } finally {
      setSaving(false);
    }
  }

  async function handleRegisterDevice(e: FormEvent) {
    e.preventDefault();
    if (deviceName.trim().length < 2) return;
    const res = await jarvisApi.registerDevice(token, {
      name: deviceName.trim(),
      platform: "android",
      capabilities: ["notification", "macrodroid_webhook"],
    });
    setDeviceName("");
    setDeviceTokenIssued(`${res.device.device_id} :: ${res.device_token}`);
    setDevices((prev) => [res.device, ...prev]);
  }

  async function handleRegisterBridge(e: FormEvent) {
    e.preventDefault();
    if (bridgeName.trim().length < 2) return;
    const res = await jarvisApi.registerBridge(token, {
      name: bridgeName.trim(),
    });
    setBridgeName("");
    setBridgeCredsIssued(
      `BRIDGE_ID=${res.bridge.bridge_id}\nBRIDGE_AUTH_TOKEN=${res.bridge_token}`
    );
    setBridges((prev) => [res.bridge, ...prev]);
  }

  async function handleDeleteBridge(bridgeId: string) {
    await jarvisApi.deleteBridge(token, bridgeId);
    setBridges((prev) => prev.filter((b) => b.bridge_id !== bridgeId));
  }

  async function handleStartGoogleVerify() {
    setGoogleBusy(true);
    setGoogleNotice(null);
    try {
      const { auth_url } = await jarvisApi.getGoogleAuthUrl(token);
      const popup = window.open(
        auth_url,
        "jarvisGoogleOAuth",
        "width=520,height=700,noopener=no"
      );
      if (!popup) {
        window.location.href = auth_url;
      }
    } catch (err) {
      setGoogleNotice(err instanceof Error ? err.message : "Could not start Google verification.");
    } finally {
      setGoogleBusy(false);
    }
  }

  async function handleDisconnectGoogle() {
    setGoogleBusy(true);
    setGoogleNotice(null);
    try {
      const updated = await jarvisApi.disconnectGoogle(token);
      setGoogleStatus(updated);
      onGoogleStatusChanged?.(updated);
      setGoogleNotice("Google account disconnected.");
    } catch {
      setGoogleNotice("Failed to disconnect Google account.");
    } finally {
      setGoogleBusy(false);
    }
  }

  async function handleSaveDesktopConfig(e: FormEvent) {
    e.preventDefault();
    if (!desktopBridge || !desktopCfg) return;
    setDesktopNotice(null);
    try {
      const normalized = normalizeBackendApiUrl(desktopBackendUrl);
      const updated = await desktopBridge.updateConfig({
        backendUrl: normalized,
        alwaysOnTop: desktopCfg.alwaysOnTop,
        launchAtStartup: desktopCfg.launchAtStartup,
        globalShortcut: desktopShortcut.trim() || "CommandOrControl+Shift+Space",
      });
      if (typeof window !== "undefined") {
        window.localStorage.setItem(BACKEND_URL_STORAGE_KEY, updated.backendUrl);
      }
      setDesktopCfg(updated);
      setDesktopBackendUrl(updated.backendUrl);
      setDesktopShortcut(updated.globalShortcut);
      setDesktopNotice("Desktop settings updated cleanly.");
    } catch (err) {
      setDesktopNotice(
        err instanceof Error ? err.message : "Could not apply desktop configuration."
      );
    }
  }

  return (
    <div
      data-jarvis-interactive="true"
      className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/75 p-4 backdrop-blur-sm"
    >
      <div className="flex max-h-[90vh] w-full max-w-xl flex-col rounded-2xl border border-cyan-500/30 bg-slate-950 shadow-2xl">
        <div className="flex items-center justify-between border-b border-slate-800 px-5 py-4">
          <div className="flex items-center gap-2">
            <Settings2 className="h-5 w-5 text-cyan-400" />
            <h2 className="text-sm font-semibold text-slate-100">
              Jarvis Voice, Security & Companion Devices
            </h2>
          </div>
          <button
            type="button"
            onClick={onClose}
            className="rounded-lg p-1.5 text-slate-400 hover:bg-slate-800 hover:text-slate-100"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        <div className="space-y-6 overflow-y-auto p-5">
          <form onSubmit={handleSavePreferences} className="space-y-4">
            <div className="flex items-center gap-2 font-mono text-xs uppercase tracking-wider text-cyan-300">
              <Volume2 className="h-4 w-4" />
              Voice &amp; Speech Settings
            </div>

            <div>
              <label className="mb-1.5 block text-xs text-slate-300">
                Voice Output Mode
              </label>
              <select
                value={ttsProvider}
                onChange={(e) => setTtsProvider(e.target.value as TTSProvider)}
                className="w-full rounded-xl border border-slate-700 bg-slate-900 px-3 py-2 text-xs text-slate-100 outline-none focus:border-cyan-400"
              >
                <option value="auto">Adaptive Studio Voice (Recommended)</option>
                <option value="edge_tts">Standard Neural Voice (Fast Local)</option>
                <option value="elevenlabs">Studio HD Voice (Priority)</option>
              </select>
            </div>

            <div>
              <label className="mb-1.5 block text-xs text-slate-300">
                Voice Input Engine
              </label>
              <select
                value={voiceInputMode}
                onChange={(e) => setVoiceInputMode(e.target.value as VoiceInputMode)}
                className="w-full rounded-xl border border-slate-700 bg-slate-900 px-3 py-2 text-xs text-slate-100 outline-none focus:border-cyan-400"
              >
                <option value="gemini_direct">
                  Direct Gemini Audio (Recommended for Bangla)
                </option>
                <option value="web_speech">Browser Web Speech</option>
              </select>
              <p className="mt-1 text-[11px] text-slate-400">
                Direct Audio skips slow STT and understands natural Bengali, English &amp; Benglish in one step.
              </p>
            </div>

            <div>
              <label className="mb-1.5 block text-xs text-slate-300">
                Voice Language
              </label>
              <select
                value={language}
                onChange={(e) => setLanguage(e.target.value as VoiceLanguage)}
                className="w-full rounded-xl border border-slate-700 bg-slate-900 px-3 py-2 text-xs text-slate-100 outline-none focus:border-cyan-400"
              >
                <option value="auto">Auto-detect (English / Bengali)</option>
                <option value="en">English (UK Neural)</option>
                <option value="bn">Bengali (India Neural)</option>
              </select>
            </div>

            <label className="flex items-center justify-between rounded-xl border border-slate-800 bg-slate-900/60 px-3.5 py-2.5 text-xs text-slate-200">
              <span>Auto-speak Jarvis replies</span>
              <input
                type="checkbox"
                checked={autoSpeak}
                onChange={(e) => setAutoSpeak(e.target.checked)}
                className="h-4 w-4 accent-cyan-400"
              />
            </label>

            <label className="flex items-center justify-between rounded-xl border border-slate-800 bg-slate-900/60 px-3.5 py-2.5 text-xs text-slate-200">
              <div>
                <p>Continuous Conversation Mode</p>
                <p className="text-[11px] text-slate-400">
                  Auto-listen for follow-ups after Jarvis replies without saying wake word
                </p>
              </div>
              <input
                type="checkbox"
                checked={continuousMode}
                onChange={(e) => onContinuousModeChange(e.target.checked)}
                className="h-4 w-4 accent-cyan-400"
              />
            </label>

            <label className="flex items-center justify-between rounded-xl border border-slate-800 bg-slate-900/60 px-3.5 py-2.5 text-xs text-slate-200">
              <div>
                <p>Wake Word Only (&ldquo;Hey Jarvis&rdquo;)</p>
                <p className="text-[11px] text-slate-400">
                  Require &ldquo;Hey Jarvis&rdquo; before capturing commands (Chrome/Android Web Speech; Always-Listen works on Edge too)
                </p>
              </div>
              <input
                type="checkbox"
                checked={wakeWordOnly}
                onChange={(e) => onWakeWordOnlyChange(e.target.checked)}
                className="h-4 w-4 accent-cyan-400"
              />
            </label>

            <label className="flex items-center justify-between rounded-xl border border-slate-800 bg-slate-900/60 px-3.5 py-2.5 text-xs text-slate-200">
              <div>
                <p>Voice Barge-In (&ldquo;Stop&rdquo; while speaking)</p>
                <p className="text-[11px] text-slate-400">
                  Listen for short &ldquo;Stop&rdquo; command during playback (tapping orb always interrupts)
                </p>
              </div>
              <input
                type="checkbox"
                checked={voiceBargeIn}
                onChange={(e) => onVoiceBargeInChange(e.target.checked)}
                className="h-4 w-4 accent-cyan-400"
              />
            </label>

            <div>
              <label className="mb-1.5 block text-xs text-slate-300">
                Set or Update Quick PIN (4-8 digits, optional)
              </label>
              <input
                type="password"
                inputMode="numeric"
                maxLength={8}
                placeholder={user.has_pin ? "Leave blank to keep existing PIN" : "Create PIN"}
                value={newPin}
                onChange={(e) => setNewPin(e.target.value.replace(/\D/g, ""))}
                className="w-full rounded-xl border border-slate-700 bg-slate-900 px-3 py-2 font-mono text-xs text-slate-100 placeholder-slate-500 outline-none focus:border-cyan-400"
              />
            </div>

            <div className="flex items-center justify-between gap-3">
              <span className="text-xs text-emerald-300">{statusMsg}</span>
              <button
                type="submit"
                disabled={saving}
                className="rounded-xl bg-cyan-500 px-4 py-2 text-xs font-semibold text-slate-950 hover:bg-cyan-400 disabled:opacity-50"
              >
                {saving ? "Saving..." : "Save Settings"}
              </button>
            </div>
          </form>

          {/* Google Workspace OAuth */}
          <div className="space-y-3 border-t border-slate-800 pt-5">
            <div className="flex items-center justify-between gap-2">
              <div className="flex items-center gap-2 font-mono text-xs uppercase tracking-wider text-cyan-300">
                <Mail className="h-4 w-4" />
                Google Workspace (Gmail &amp; Calendar)
              </div>
              <span
                className={`rounded-full px-2 py-0.5 font-mono text-[10px] ${
                  googleStatus?.connected
                    ? "bg-emerald-500/15 text-emerald-300"
                    : "bg-slate-800 text-slate-400"
                }`}
              >
                {googleStatus?.connected
                  ? googleStatus.has_refresh_token
                    ? "Verified • Offline"
                    : "Connected"
                  : googleStatus?.configured
                    ? "Ready to Verify"
                    : "Not Configured"}
              </span>
            </div>

            <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-slate-800 bg-slate-900/60 px-3 py-2.5 text-xs">
              <div>
                <p className="font-medium text-slate-200">
                  {googleStatus?.connected
                    ? googleStatus.email || "Google Account Linked"
                    : "Authorize Gmail & Calendar Read Access"}
                </p>
                <p className="font-mono text-[10px] text-slate-400">
                  {googleStatus?.project_id
                    ? `Project: ${googleStatus.project_id}`
                    : "Offline consent saves persistent refresh token"}
                </p>
              </div>
              <div className="flex items-center gap-2">
                <button
                  type="button"
                  disabled={googleBusy || !googleStatus?.configured}
                  onClick={handleStartGoogleVerify}
                  className="rounded-xl border border-cyan-500/40 bg-cyan-500/15 px-3 py-1.5 text-xs font-medium text-cyan-200 hover:bg-cyan-500/25 disabled:opacity-50"
                >
                  {googleBusy
                    ? "Opening..."
                    : googleStatus?.connected
                      ? "Re-verify"
                      : "Verify Google"}
                </button>
                {googleStatus?.connected && (
                  <button
                    type="button"
                    disabled={googleBusy}
                    onClick={handleDisconnectGoogle}
                    className="rounded-xl border border-rose-500/35 bg-rose-500/10 px-3 py-1.5 text-xs font-medium text-rose-200 hover:bg-rose-500/20 disabled:opacity-50"
                  >
                    Disconnect
                  </button>
                )}
              </div>
            </div>

            {googleNotice && <p className="text-xs text-cyan-300">{googleNotice}</p>}
          </div>

          {/* Phase 4 Mobile Companion Devices */}
          <div className="space-y-3 border-t border-slate-800 pt-5">
            <div className="flex items-center gap-2 font-mono text-xs uppercase tracking-wider text-cyan-300">
              <Smartphone className="h-4 w-4" />
              Registered Companion Devices (Phase 4 API)
            </div>

            <form onSubmit={handleRegisterDevice} className="flex gap-2">
              <input
                type="text"
                placeholder="Android phone name (e.g. Pixel 9)"
                value={deviceName}
                onChange={(e) => setDeviceName(e.target.value)}
                className="flex-1 rounded-xl border border-slate-700 bg-slate-900 px-3 py-2 text-xs text-slate-100 placeholder-slate-500 outline-none focus:border-cyan-400"
              />
              <button
                type="submit"
                className="rounded-xl border border-cyan-500/40 bg-cyan-500/15 px-3 py-2 text-xs font-medium text-cyan-300 hover:bg-cyan-500/25"
              >
                Register
              </button>
            </form>

            {deviceTokenIssued && (
              <div className="rounded-xl border border-amber-500/40 bg-amber-950/30 p-3 font-mono text-[11px] text-amber-200">
                Save one-time device token: <span className="break-all">{deviceTokenIssued}</span>
              </div>
            )}

            <div className="space-y-1.5">
              {devices.length === 0 ? (
                <p className="text-xs text-slate-500">No companion devices registered yet.</p>
              ) : (
                devices.map((d) => (
                  <div
                    key={d.device_id}
                    className="flex items-center justify-between rounded-xl border border-slate-800 bg-slate-900/60 px-3 py-2 text-xs"
                  >
                    <div>
                      <p className="font-medium text-slate-200">{d.name}</p>
                      <p className="font-mono text-[10px] text-slate-400">
                        {d.device_id} • {d.platform}
                      </p>
                    </div>
                    <span
                      className={`rounded-full px-2 py-0.5 font-mono text-[10px] ${
                        d.status === "online"
                          ? "bg-emerald-500/15 text-emerald-300"
                          : "bg-slate-800 text-slate-400"
                      }`}
                    >
                      {d.status}
                    </span>
                  </div>
                ))
              )}
            </div>
          </div>

          {/* Phase 2 Windows 11 Bridge */}
          <div className="space-y-3 border-t border-slate-800 pt-5">
            <div className="flex items-center gap-2 font-mono text-xs uppercase tracking-wider text-cyan-300">
              <Laptop className="h-4 w-4" />
              Windows 11 Bridge (Phase 2)
            </div>

            <form onSubmit={handleRegisterBridge} className="flex gap-2">
              <input
                type="text"
                placeholder="Windows laptop name (e.g. Main Win11 Laptop)"
                value={bridgeName}
                onChange={(e) => setBridgeName(e.target.value)}
                className="flex-1 rounded-xl border border-slate-700 bg-slate-900 px-3 py-2 text-xs text-slate-100 placeholder-slate-500 outline-none focus:border-cyan-400"
              />
              <button
                type="submit"
                className="rounded-xl border border-cyan-500/40 bg-cyan-500/15 px-3 py-2 text-xs font-medium text-cyan-300 hover:bg-cyan-500/25"
              >
                Register Bridge
              </button>
            </form>

            {bridgeCredsIssued && (
              <div className="space-y-1.5">
                <pre className="overflow-x-auto rounded-xl border border-amber-500/40 bg-amber-950/30 p-3 font-mono text-[11px] text-amber-200">
                  {`# Paste into windows_bridge/.env (shown once):\n${bridgeCredsIssued}`}
                </pre>
                <p className="text-[11px] text-amber-200/80">
                  Next: run <code className="text-cyan-300">windows_bridge\start_jarvis_bridge.bat</code>{" "}
                  to bring this PC online.
                </p>
              </div>
            )}

            <div className="space-y-1.5">
              {bridges.length === 0 ? (
                <p className="text-xs text-slate-500">No Windows Bridge registered yet.</p>
              ) : (
                bridges.map((b) => (
                  <div
                    key={b.bridge_id}
                    className="flex items-center justify-between rounded-xl border border-slate-800 bg-slate-900/60 px-3 py-2 text-xs"
                  >
                    <div>
                      <p className="font-medium text-slate-200">{b.name}</p>
                      <p className="font-mono text-[10px] text-slate-400">
                        {b.bridge_id}
                        {b.hostname ? ` • ${b.hostname}` : ""}
                      </p>
                    </div>
                    <div className="flex items-center gap-2">
                      <span
                        className={`rounded-full px-2 py-0.5 font-mono text-[10px] ${
                          b.status === "online"
                            ? "bg-emerald-500/15 text-emerald-300"
                            : "bg-slate-800 text-slate-400"
                        }`}
                      >
                        {b.status}
                      </span>
                      <button
                        type="button"
                        onClick={() => handleDeleteBridge(b.bridge_id)}
                        title="Delete bridge"
                        className="rounded p-1 text-slate-500 hover:bg-rose-500/15 hover:text-rose-300"
                      >
                        <Trash2 className="h-3.5 w-3.5" />
                      </button>
                    </div>
                  </div>
                ))
              )}
            </div>
          </div>

          {desktopBridge && desktopCfg && (
            <form
              onSubmit={handleSaveDesktopConfig}
              className="space-y-3 border-t border-slate-800 pt-5"
            >
              <div className="flex items-center justify-between gap-2">
                <div className="flex items-center gap-2 font-mono text-xs uppercase tracking-wider text-cyan-300">
                  <Monitor className="h-4 w-4" />
                  Windows Desktop App (v{desktopBridge.appVersion})
                </div>
                <button
                  type="button"
                  onClick={() => void desktopBridge.checkForUpdates().then(setDesktopUpdate)}
                  className="rounded-lg border border-cyan-500/35 bg-cyan-500/10 px-2.5 py-1 font-mono text-[10px] text-cyan-200 hover:bg-cyan-500/20"
                >
                  Check for updates
                </button>
              </div>

              {desktopUpdate.message && (
                <div className="flex items-center justify-between gap-2 rounded-xl border border-slate-800 bg-slate-900/70 px-3 py-2 text-xs text-cyan-200">
                  <span>{desktopUpdate.message}</span>
                  {desktopUpdate.status === "downloaded" && (
                    <button
                      type="button"
                      onClick={() => void desktopBridge.installUpdate()}
                      className="rounded-lg bg-emerald-400 px-2.5 py-1 text-[11px] font-semibold text-slate-950"
                    >
                      Install &amp; Restart
                    </button>
                  )}
                </div>
              )}

              <div>
                <label className="mb-1 block text-xs text-slate-300">
                  Backend Server URL
                </label>
                <input
                  type="text"
                  value={desktopBackendUrl}
                  onChange={(e) => setDesktopBackendUrl(e.target.value)}
                  className="w-full rounded-xl border border-slate-700 bg-slate-900 px-3 py-2 font-mono text-xs text-slate-100 outline-none focus:border-cyan-400"
                />
              </div>

              <div>
                <label className="mb-1 block text-xs text-slate-300">
                  Global Toggle Shortcut (Electron Accelerator)
                </label>
                <input
                  type="text"
                  value={desktopShortcut}
                  onChange={(e) => setDesktopShortcut(e.target.value)}
                  placeholder="CommandOrControl+Shift+Space"
                  className="w-full rounded-xl border border-slate-700 bg-slate-900 px-3 py-2 font-mono text-xs text-slate-100 outline-none focus:border-cyan-400"
                />
              </div>

              <label className="flex items-center justify-between rounded-xl border border-slate-800 bg-slate-900/60 px-3.5 py-2.5 text-xs text-slate-200">
                <span>Launch Jarvis at Windows startup</span>
                <input
                  type="checkbox"
                  checked={desktopCfg.launchAtStartup}
                  onChange={(e) =>
                    setDesktopCfg({ ...desktopCfg, launchAtStartup: e.target.checked })
                  }
                  className="h-4 w-4 accent-cyan-400"
                />
              </label>

              <label className="flex items-center justify-between rounded-xl border border-slate-800 bg-slate-900/60 px-3.5 py-2.5 text-xs text-slate-200">
                <span>Keep overlay Always on Top</span>
                <input
                  type="checkbox"
                  checked={desktopCfg.alwaysOnTop}
                  onChange={(e) =>
                    setDesktopCfg({ ...desktopCfg, alwaysOnTop: e.target.checked })
                  }
                  className="h-4 w-4 accent-cyan-400"
                />
              </label>

              <div className="flex items-center justify-between gap-2">
                <span className="text-xs text-cyan-300">{desktopNotice}</span>
                <button
                  type="submit"
                  className="rounded-xl border border-cyan-500/40 bg-cyan-500/15 px-3.5 py-1.5 text-xs font-medium text-cyan-200 hover:bg-cyan-500/25"
                >
                  Apply Desktop Settings
                </button>
              </div>
            </form>
          )}
        </div>
      </div>
    </div>
  );
}
