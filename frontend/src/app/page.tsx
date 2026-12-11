"use client";

import { useCallback, useEffect, useState } from "react";
import { AuthVault } from "@/components/AuthVault";
import { JarvisWorkspace } from "@/components/JarvisWorkspace";
import { getApiBaseUrl, jarvisApi } from "@/lib/api";
import { unlockAudioContext } from "@/lib/audio";
import { UserProfileSchema, type TokenResponse, type UserProfile } from "@/lib/schemas";

const TOKEN_STORAGE_KEY = "jarvis_access_token";
const USER_STORAGE_KEY = "jarvis_cached_user";

export default function HomePage() {
  const [booting, setBooting] = useState(true);
  const [initialized, setInitialized] = useState(true);
  const [token, setToken] = useState<string | null>(null);
  const [user, setUser] = useState<UserProfile | null>(null);
  const [justUnlocked, setJustUnlocked] = useState(false);
  const [backendOffline, setBackendOffline] = useState(false);
  const [offlineReason, setOfflineReason] = useState<string | null>(null);

  const bootstrap = useCallback(async () => {
    setBackendOffline(false);
    setOfflineReason(null);

    const savedToken =
      typeof window !== "undefined" ? window.localStorage.getItem(TOKEN_STORAGE_KEY) : null;
    const rawCachedUser =
      typeof window !== "undefined" ? window.localStorage.getItem(USER_STORAGE_KEY) : null;

    let renderedInstantly = false;
    if (savedToken && rawCachedUser) {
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

  if (booting) {
    return (
      <main className="jarvis-grid-bg flex min-h-screen flex-col items-center justify-center gap-3 p-6">
        <div className="h-12 w-12 animate-spin rounded-full border-2 border-cyan-500/30 border-t-cyan-400" />
        <p className="font-mono text-xs uppercase tracking-[0.25em] text-cyan-300">
          Initializing Jarvis Core...
        </p>
      </main>
    );
  }

  if (backendOffline) {
    return (
      <main className="jarvis-grid-bg flex min-h-screen items-center justify-center p-6">
        <div className="w-full max-w-md rounded-2xl border border-rose-500/30 bg-slate-950/90 p-6 text-center shadow-2xl">
          <h1 className="font-mono text-base font-semibold text-rose-300">
            BACKEND UNREACHABLE
          </h1>
          <p className="mt-2 text-xs text-slate-400">
            Could not connect to server at{" "}
            <code className="break-all text-cyan-300">{getApiBaseUrl()}</code>.
          </p>
          {offlineReason && (
            <p className="mt-1.5 font-mono text-[11px] text-rose-300/90">{offlineReason}</p>
          )}
          <p className="mt-3 rounded-lg border border-slate-800 bg-slate-900/80 px-3 py-2 font-mono text-[11px] text-slate-300">
            cd d:\jarves\backend &amp;&amp; .\.venv\Scripts\uvicorn.exe app.main:app --host 0.0.0.0 --port 8000
          </p>
          <button
            type="button"
            onClick={bootstrap}
            className="mt-5 rounded-xl bg-cyan-500 px-4 py-2 text-xs font-semibold text-slate-950 hover:bg-cyan-400"
          >
            Retry Connection
          </button>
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
