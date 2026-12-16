"use client";

import { useState, type FormEvent } from "react";
import { KeyRound, Lock, ShieldCheck, UserCheck } from "lucide-react";
import { ApiClientError, jarvisApi } from "@/lib/api";
import { isElectronDesktop } from "@/lib/desktop";
import { LoginFormSchema, SetupFormSchema, type TokenResponse } from "@/lib/schemas";

interface AuthVaultProps {
  initialized: boolean;
  onAuthenticated: (tokenData: TokenResponse) => void;
}

export function AuthVault({ initialized, onAuthenticated }: AuthVaultProps) {
  const [authMode, setAuthMode] = useState<"password" | "pin">("password");
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [pin, setPin] = useState("");
  const [loading, setLoading] = useState(false);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  async function handleSubmit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    setErrorMsg(null);

    try {
      setLoading(true);
      if (!initialized) {
        const parsed = SetupFormSchema.safeParse({
          username,
          password,
          pin: pin.trim() ? pin.trim() : undefined,
        });
        if (!parsed.success) {
          setErrorMsg(parsed.error.issues[0]?.message ?? "Invalid setup form.");
          return;
        }
        const tokenData = await jarvisApi.setupOwner({
          username: parsed.data.username.toLowerCase(),
          password: parsed.data.password,
          pin: parsed.data.pin || undefined,
        });
        onAuthenticated(tokenData);
        return;
      }

      const trimmedUser = username.trim().replace(/\s+/g, " ").toLowerCase();
      const payload =
        authMode === "password"
          ? { username: trimmedUser, password }
          : { username: trimmedUser, pin };

      const parsed = LoginFormSchema.safeParse(payload);
      if (!parsed.success) {
        setErrorMsg(parsed.error.issues[0]?.message ?? "Invalid login details.");
        return;
      }

      const tokenData = await jarvisApi.login(payload);
      onAuthenticated(tokenData);
    } catch (err) {
      if (err instanceof ApiClientError) {
        setErrorMsg(err.message);
      } else {
        setErrorMsg("Unable to reach Jarvis backend. Verify server URL and network.");
      }
    } finally {
      setLoading(false);
    }
  }

  return (
    <main
      className={`${isElectronDesktop() ? "bg-transparent electron-drag" : "jarvis-grid-bg"} flex min-h-screen items-center justify-center p-4 sm:p-6`}
    >
      <div
        data-jarvis-interactive="true"
        className="electron-no-drag w-full max-w-md rounded-2xl border border-cyan-500/30 bg-slate-950/90 p-6 shadow-2xl shadow-cyan-950/60 backdrop-blur-xl sm:p-8"
      >
        <div className="mb-6 flex flex-col items-center text-center">
          <div className="mb-4 flex h-16 w-16 items-center justify-center rounded-full border border-cyan-400/50 bg-cyan-500/10 shadow-[0_0_28px_rgba(34,211,238,0.28)]">
            <div className="h-7 w-7 rounded-full border-2 border-cyan-300 bg-cyan-400/30 shadow-[0_0_14px_#22d3ee]" />
          </div>
          <p className="font-mono text-xs uppercase tracking-[0.26em] text-cyan-400">
            Jarvis Master App
          </p>
          <h1 className="mt-1 text-2xl font-semibold text-slate-100">
            {initialized ? "Unlock Personal Vault" : "Initialize Owner Vault"}
          </h1>
          <p className="mt-1.5 text-xs text-slate-400">
            {initialized
              ? "Authenticate with your master password or quick PIN."
              : "First-run setup: create your personal owner credentials."}
          </p>
        </div>

        {initialized && (
          <div className="mb-5 grid grid-cols-2 gap-2 rounded-xl border border-slate-800 bg-slate-900/70 p-1">
            <button
              type="button"
              onClick={() => {
                setAuthMode("password");
                setErrorMsg(null);
              }}
              className={`flex items-center justify-center gap-2 rounded-lg py-2 text-xs font-medium transition ${
                authMode === "password"
                  ? "bg-cyan-500/20 text-cyan-300 ring-1 ring-cyan-400/40"
                  : "text-slate-400 hover:text-slate-200"
              }`}
            >
              <Lock className="h-3.5 w-3.5" />
              Password
            </button>
            <button
              type="button"
              onClick={() => {
                setAuthMode("pin");
                setErrorMsg(null);
              }}
              className={`flex items-center justify-center gap-2 rounded-lg py-2 text-xs font-medium transition ${
                authMode === "pin"
                  ? "bg-cyan-500/20 text-cyan-300 ring-1 ring-cyan-400/40"
                  : "text-slate-400 hover:text-slate-200"
              }`}
            >
              <KeyRound className="h-3.5 w-3.5" />
              Quick PIN
            </button>
          </div>
        )}

        <form onSubmit={handleSubmit} className="space-y-4">
          <div>
            <label className="mb-1.5 block text-xs font-medium text-slate-300">
              Owner Username
            </label>
            <input
              type="text"
              required
              autoComplete="username"
              placeholder="e.g. mithun talukdar"
              value={username}
              onChange={(e) => setUsername(e.target.value)}
              className="w-full rounded-xl border border-slate-700/80 bg-slate-900/80 px-3.5 py-2.5 text-sm text-slate-100 placeholder-slate-500 outline-none transition focus:border-cyan-400 focus:ring-1 focus:ring-cyan-400/50"
            />
          </div>

          {(!initialized || authMode === "password") && (
            <div>
              <label className="mb-1.5 block text-xs font-medium text-slate-300">
                Master Password
              </label>
              <input
                type="password"
                required={!initialized || authMode === "password"}
                autoComplete={initialized ? "current-password" : "new-password"}
                placeholder={initialized ? "Enter password" : "Min. 8 characters"}
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                className="w-full rounded-xl border border-slate-700/80 bg-slate-900/80 px-3.5 py-2.5 text-sm text-slate-100 placeholder-slate-500 outline-none transition focus:border-cyan-400 focus:ring-1 focus:ring-cyan-400/50"
              />
            </div>
          )}

          {(!initialized || authMode === "pin") && (
            <div>
              <label className="mb-1.5 block text-xs font-medium text-slate-300">
                {initialized ? "Quick PIN (4-8 digits)" : "Optional Quick PIN (4-8 digits)"}
              </label>
              <input
                type="password"
                inputMode="numeric"
                pattern="[0-9]*"
                maxLength={8}
                required={initialized && authMode === "pin"}
                placeholder="••••"
                value={pin}
                onChange={(e) => setPin(e.target.value.replace(/\D/g, ""))}
                className="w-full rounded-xl border border-slate-700/80 bg-slate-900/80 px-3.5 py-2.5 font-mono text-sm tracking-[0.35em] text-slate-100 placeholder-slate-500 outline-none transition focus:border-cyan-400 focus:ring-1 focus:ring-cyan-400/50"
              />
            </div>
          )}

          {errorMsg && (
            <div className="rounded-xl border border-rose-500/40 bg-rose-950/40 px-3.5 py-2.5 text-xs text-rose-200">
              {errorMsg}
            </div>
          )}

          <button
            type="submit"
            disabled={loading}
            className="flex w-full items-center justify-center gap-2 rounded-xl bg-cyan-500 px-4 py-2.5 text-sm font-semibold text-slate-950 shadow-lg shadow-cyan-500/20 transition hover:bg-cyan-400 disabled:cursor-not-allowed disabled:opacity-60"
          >
            {initialized ? (
              <UserCheck className="h-4 w-4" />
            ) : (
              <ShieldCheck className="h-4 w-4" />
            )}
            {loading
              ? "Authenticating..."
              : initialized
                ? "Unlock Jarvis"
                : "Create Owner Account"}
          </button>
        </form>
      </div>
    </main>
  );
}
