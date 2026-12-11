import Link from "next/link";

export default function OfflinePage() {
  return (
    <main className="jarvis-grid-bg flex min-h-screen flex-col items-center justify-center p-6 text-center">
      <div className="w-full max-w-md rounded-2xl border border-cyan-500/30 bg-slate-900/90 p-8 shadow-2xl shadow-cyan-950/50 backdrop-blur-xl">
        <div className="mx-auto mb-5 flex h-16 w-16 items-center justify-center rounded-full border border-cyan-400/50 bg-cyan-500/10">
          <span className="h-6 w-6 animate-pulse rounded-full bg-cyan-400 shadow-[0_0_20px_#22d3ee]" />
        </div>
        <h1 className="text-xl font-semibold tracking-wide text-cyan-300">
          JARVIS LINK OFFLINE
        </h1>
        <p className="mt-2 text-sm text-slate-400">
          Your device cannot currently reach the Jarvis Master App backend. Check your
          local network or server status and retry.
        </p>
        <Link
          href="/"
          className="mt-6 inline-flex items-center justify-center rounded-xl bg-cyan-500 px-5 py-2.5 text-sm font-semibold text-slate-950 transition hover:bg-cyan-400"
        >
          Reconnect Interface
        </Link>
      </div>
    </main>
  );
}
