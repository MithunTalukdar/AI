"use client";

import { useCallback, useEffect, useState, type FormEvent } from "react";
import { AuthVault } from "@/components/AuthVault";
import { JarvisWorkspace } from "@/components/JarvisWorkspace";
import { getApiBaseUrl, jarvisApi } from "@/lib/api";
import { unlockAudioContext } from "@/lib/audio";
import {
  BACKEND_URL_STORAGE_KEY,
  getDesktopBridge,
  isElectronDesktop,
  normalizeBackendApiUrl,
} from "@/lib/desktop";
import { UserProfileSchema, type TokenResponse, type UserProfile } from "@/lib/schemas";

const TOKEN_STORAGE_KEY = "jarvis_access_token";
const USER_STORAGE_KEY = "jarvis_cached_user";

function isJwtLikelyValid(token: string): boolean {
  try {
    const parts = token.split(".");
    if (parts.length !== 3 || !parts[1]) return false;
    const base64 = parts[1].replace(/-/g, "+").replace(/_/g, "/");
    const payload = JSON.parse(atob(base64)) as { exp?: number };
    return typeof payload.exp !== "number" || payload.exp * 1000 > Date.now() + 10_000;
  } catch {
    return false;
  }
}

export default function HomePage() {
  const [booting, setBooting] = useState(true);
  const [initialized, setInitialized] = useState(true);
  const [token, setToken] = useState<string | null>(null);
  const [user, setUser] = useState<UserProfile | null>(null);
  const [justUnlocked, setJustUnlocked] = useState(false);
  const [backendOffline, setBackendOffline] = useState(false);
  const [offlineReason, setOfflineReason] = useState<string | null>(null);
  const [serverUrlDraft, setServerUrlDraft] = useState("");
  const [savingServerUrl, setSavingServerUrl] = useState(false);

  useEffect(() => {
    setServerUrlDraft(getApiBaseUrl());
    if (isElectronDesktop()) {
      document.documentElement.classList.add("desktop-overlay");
      return () => document.documentElement.classList.remove("desktop-overlay");
    }
    return undefined;
  }, []);

  const bootstrap = useCallback(async () => {
    setBackendOffline(false);
    setOfflineReason(null);

    const savedToken =
      typeof window !== "undefined" ? window.localStorage.getItem(TOKEN_STORAGE_KEY) : null;
    const rawCachedUser =
      typeof window !== "undefined" ? window.localStorage.getItem(USER_STORAGE_KEY) : null;

    let renderedInstantly = false;
    if (savedToken && rawCachedUser && isJwtLikelyValid(savedToken)) {
      try {
        const parsedUser = UserProfileSchema.safeParse(JSON.parse(rawCachedUser));
        if (parsedUser.success) {
          setInitialized(true);
          setToken(savedToken);
          setUser(parsedUser.data);
          setBooting(false);
          renderedInstantly = true;
        }
      } catch {
        // Ignore malformed cache
      }
    }

    if (!renderedInstantly) {
      setBooting(true);
    }

    try {
      if (savedToken) {
        const [status, profile] = await Promise.all([
          jarvisApi.getAuthStatus(),
          jarvisApi.getMe(savedToken).catch(() => null),
        ]);
        setInitialized(status.initialized);
        if (status.initialized && profile) {
          window.localStorage.setItem(USER_STORAGE_KEY, JSON.stringify(profile));
          setToken(savedToken);
          setUser(profile);
        } else {
          window.localStorage.removeItem(TOKEN_STORAGE_KEY);
          window.localStorage.removeItem(USER_STORAGE_KEY);
          setToken(null);
          setUser(null);
        }
      } else {
        const status = await jarvisApi.getAuthStatus();
        setInitialized(status.initialized);
      }
    } catch (err) {
      if (!renderedInstantly) {
        setBackendOffline(true);
        setOfflineReason(err instanceof Error ? err.message : "Network error");
      }
    } finally {
      setBooting(false);
    }
  }, []);

  useEffect(() => {
    bootstrap();
  }, [bootstrap]);

  function handleAuthenticated(tokenData: TokenResponse) {
    if (typeof window !== "undefined") {
      window.localStorage.setItem(TOKEN_STORAGE_KEY, tokenData.access_token);
      window.localStorage.setItem(USER_STORAGE_KEY, JSON.stringify(tokenData.user));
    }
    void unlockAudioContext();
    setJustUnlocked(true);
    setInitialized(true);
    setToken(tokenData.access_token);
    setUser(tokenData.user);
  }

  function handleLogout() {
    if (typeof window !== "undefined") {
      window.localStorage.removeItem(TOKEN_STORAGE_KEY);
      window.localStorage.removeItem(USER_STORAGE_KEY);
    }
    setJustUnlocked(false);
    setToken(null);
    setUser(null);
  }

  async function handleSaveServerUrl(e: FormEvent) {
    e.preventDefault();
    setSavingServerUrl(true);
    try {
      const normalized = normalizeBackendApiUrl(serverUrlDraft);
      const desktop = getDesktopBridge();
      if (desktop) {
        await desktop.updateConfig({ backendUrl: normalized });
      }
      if (typeof window !== "undefined") {
        window.localStorage.setItem(BACKEND_URL_STORAGE_KEY, normalized);
      }
      setServerUrlDraft(normalized);
      await bootstrap();
    } finally {
      setSavingServerUrl(false);
    }
  }

  if (booting) {
    return (
      <main
        className={`${isElectronDesktop() ? "bg-transparent" : "jarvis-grid-bg"} flex min-h-screen flex-col items-center justify-center gap-3 p-6`}
      >
        <div
          data-jarvis-interactive="true"
          className="hud-glass-panel flex flex-col items-center gap-3 rounded-2xl px-8 py-6"
        >
          <div className="h-10 w-10 animate-spin rounded-full border-2 border-cyan-500/30 border-t-cyan-400" />
          <p className="font-mono text-xs uppercase tracking-[0.25em] text-cyan-300">
            Initializing Jarvis Core...
          </p>
        </div>
      </main>
    );
  }

  if (backendOffline) {
    const desktop = getDesktopBridge();
    return (
      <main
        className={`${isElectronDesktop() ? "bg-transparent" : "jarvis-grid-bg"} flex min-h-screen items-center justify-center p-6`}
      >
        <div
          data-jarvis-interactive="true"
          className="hud-glass-popup w-full max-w-md rounded-2xl p-6 text-center"
        >
          <h1 className="font-mono text-base font-semibold text-rose-300">
            JARVIS SERVER OFFLINE
          </h1>
          <p className="mt-2 text-xs text-slate-300">
            Could not reach your Jarvis backend at{" "}
            <code className="break-all text-cyan-300">{getApiBaseUrl()}</code>.
          </p>
          {offlineReason && (
            <p className="mt-1.5 font-mono text-[11px] text-rose-300/90">{offlineReason}</p>
          )}

          <form onSubmit={handleSaveServerUrl} className="mt-4 space-y-2 text-left">
            <label className="block font-mono text-[10px] uppercase tracking-wider text-slate-400">
              Jarvis Backend URL
            </label>
            <div className="flex gap-2">
              <input
                type="text"
                value={serverUrlDraft}
                onChange={(e) => setServerUrlDraft(e.target.value)}
                placeholder="http://localhost:8000/api/v1"
                className="flex-1 rounded-xl border border-slate-700 bg-slate-900/90 px-3 py-2 font-mono text-xs text-slate-100 outline-none focus:border-cyan-400"
              />
              <button
                type="submit"
                disabled={savingServerUrl}
                className="rounded-xl bg-cyan-500 px-3.5 py-2 text-xs font-semibold text-slate-950 hover:bg-cyan-400 disabled:opacity-50"
              >
                {savingServerUrl ? "..." : "Connect"}
              </button>
            </div>
          </form>

          <p className="mt-3 rounded-lg border border-slate-800 bg-slate-900/80 px-3 py-2 font-mono text-[10.5px] text-slate-400">
            Start your local Jarvis backend (`uvicorn`) or paste your HTTPS backend URL above.
          </p>
          <div className="mt-4 flex items-center justify-center gap-2">
            <button
              type="button"
              onClick={bootstrap}
              className="rounded-xl border border-cyan-500/40 bg-cyan-500/15 px-4 py-2 text-xs font-semibold text-cyan-200 hover:bg-cyan-500/25"
            >
              Retry Connection
            </button>
            {desktop && (
              <button
                type="button"
                onClick={() => void desktop.hideToTray()}
                className="rounded-xl border border-slate-700 bg-slate-900/80 px-3 py-2 text-xs text-slate-300 hover:text-white"
              >
                Minimize to Tray
              </button>
            )}
          </div>
        </div>
      </main>
    );
  }

  if (!token || !user) {
    return <AuthVault initialized={initialized} onAuthenticated={handleAuthenticated} />;
  }

  return (
    <JarvisWorkspace
      token={token}
      initialUser={user}
      autoStartHandsFree={justUnlocked}
      onLogout={handleLogout}
    />
  );
}
