"use client";

import { useEffect, useState, type FormEvent } from "react";
import { Laptop, Settings2, Smartphone, Trash2, Volume2, X } from "lucide-react";
import { jarvisApi } from "@/lib/api";
import type {
  BridgeItem,
  DeviceItem,
  TTSProvider,
  UserProfile,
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
  onUserUpdated,
  onClose,
}: SettingsModalProps) {
  const [ttsProvider, setTtsProvider] = useState<TTSProvider>(user.preferences.tts_provider);
  const [language, setLanguage] = useState<VoiceLanguage>(user.preferences.language);
  const [autoSpeak, setAutoSpeak] = useState<boolean>(user.preferences.auto_speak);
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

  useEffect(() => {
    jarvisApi
      .listDevices(token)
      .then(setDevices)
      .catch(() => setDevices([]));
    jarvisApi
      .listBridges(token)
      .then(setBridges)
      .catch(() => setBridges([]));
  }, [token]);

  async function handleSavePreferences(e: FormEvent) {
    e.preventDefault();
    setSaving(true);
    setStatusMsg(null);
    try {
      const updated = await jarvisApi.updatePreferences(token, {
        tts_provider: ttsProvider,
        language,
        auto_speak: autoSpeak,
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

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/75 p-4 backdrop-blur-sm">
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
              <pre className="overflow-x-auto rounded-xl border border-amber-500/40 bg-amber-950/30 p-3 font-mono text-[11px] text-amber-200">
                {`# Paste into windows_bridge/.env (shown once):\n${bridgeCredsIssued}`}
              </pre>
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
        </div>
      </div>
    </div>
  );
}
