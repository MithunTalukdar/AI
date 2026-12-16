import Image from "next/image";
import Link from "next/link";
import {
  ArrowDownToLine,
  CheckCircle2,
  Cpu,
  Github,
  Keyboard,
  Layers,
  Mic,
  Monitor,
  RefreshCw,
  ShieldCheck,
  Terminal,
} from "lucide-react";
import { FaqSection } from "@/components/FaqSection";
import { FAQ_ITEMS } from "@/lib/faq";
import { getLatestRelease } from "@/lib/github";
import { SITE_URL } from "@/lib/site";

export const revalidate = 60;

export default async function LandingPage() {
  const release = await getLatestRelease();
  const releaseDate = release.publishedAt
    ? new Date(release.publishedAt).toLocaleDateString("en-US", {
        year: "numeric",
        month: "short",
        day: "numeric",
      })
    : "Latest Build";

  const softwareApplicationSchema = {
    "@context": "https://schema.org",
    "@type": "SoftwareApplication",
    name: "Jarvis AI Assistant",
    operatingSystem: "Windows 10, Windows 11",
    applicationCategory: "UtilitiesApplication, ProductivityApplication",
    url: SITE_URL,
    downloadUrl: `${SITE_URL}/api/download?arch=x64`,
    installUrl: release.x64Installer.url,
    softwareVersion: release.version || "1.0.0",
    releaseNotes: release.releaseUrl,
    image: `${SITE_URL}/opengraph-image`,
    offers: {
      "@type": "Offer",
      price: "0",
      priceCurrency: "USD",
    },
    description:
      "Free Gemini-powered voice AI assistant and frameless Windows 10/11 desktop overlay with hands-free English and Bengali voice commands, Chrome tab control, Gmail and Calendar automation, and System Tray integration.",
  };

  const faqPageSchema = {
    "@context": "https://schema.org",
    "@type": "FAQPage",
    mainEntity: FAQ_ITEMS.map((item) => ({
      "@type": "Question",
      name: item.q,
      acceptedAnswer: {
        "@type": "Answer",
        text: item.a,
      },
    })),
  };

  const features = [
    {
      icon: Layers,
      title: "Frameless Floating Desktop Overlay",
      desc: "Always-on-top glass HUD with click-through transparency so empty corners never block underlying Windows apps.",
    },
    {
      icon: Mic,
      title: "Direct Voice & Bilingual Audio",
      desc: "Speak naturally in English, Bengali, or mixed Benglish with fast VAD audio capture and studio speech replies.",
    },
    {
      icon: Keyboard,
      title: "Global Hotkey & Bubble Mode",
      desc: "Press Ctrl+Shift+Space anywhere to toggle Jarvis, or collapse it into a draggable floating orb bubble on any monitor.",
    },
    {
      icon: Monitor,
      title: "Windows Startup & System Tray",
      desc: "Launches quietly on Windows login (toggleable anytime), stays resident in the System Tray, and pauses rendering when hidden.",
    },
    {
      icon: ShieldCheck,
      title: "Human-in-the-Loop Safety",
      desc: "Requires explicit confirmation before deleting files, running mutating PowerShell commands, or modifying workspaces.",
    },
    {
      icon: RefreshCw,
      title: "Zero-Friction Auto-Updates",
      desc: "Built-in electron-updater verifies GitHub Releases automatically so you stay on the latest build without reinstalling.",
    },
  ];

  return (
    <div className="min-h-screen bg-[#050911] text-slate-100">
      <script
        type="application/ld+json"
        dangerouslySetInnerHTML={{ __html: JSON.stringify(softwareApplicationSchema) }}
      />
      <script
        type="application/ld+json"
        dangerouslySetInnerHTML={{ __html: JSON.stringify(faqPageSchema) }}
      />

      {/* Subtle Top Bar */}
      <header className="sticky top-0 z-40 border-b border-slate-800/80 bg-[#050911]/90 backdrop-blur-md">
        <div className="mx-auto flex max-w-6xl items-center justify-between px-5 py-3.5">
          <div className="flex items-center gap-3">
            <Image
              src="/jarvis-icon.png"
              alt="Jarvis AI Assistant for Windows 10 and 11 desktop orb logo"
              width={32}
              height={32}
              priority
              className="h-8 w-8 rounded-lg border border-cyan-500/35"
            />
            <div>
              <span className="font-mono text-sm font-semibold tracking-[0.16em] text-slate-100">
                J.A.R.V.I.S
              </span>
              <span className="ml-2 rounded border border-cyan-500/30 bg-cyan-500/10 px-1.5 py-0.5 font-mono text-[10px] text-cyan-300">
                {release.tagName}
              </span>
            </div>
          </div>

          <nav aria-label="Primary navigation" className="hidden items-center gap-6 text-xs text-slate-400 sm:flex">
            <a href="#features" className="transition hover:text-slate-100">
              Capabilities
            </a>
            <a href="#requirements" className="transition hover:text-slate-100">
              Requirements
            </a>
            <a href="#faq" className="transition hover:text-slate-100">
              FAQ
            </a>
            <Link
              href={release.repoUrl}
              target="_blank"
              rel="noreferrer"
              aria-label="View Jarvis AI Assistant source code on GitHub"
              className="inline-flex items-center gap-1.5 text-slate-300 transition hover:text-cyan-300"
            >
              <Github aria-hidden="true" className="h-3.5 w-3.5" />
              GitHub
            </Link>
          </nav>

          <a
            href="/api/download?arch=x64"
            aria-label={`Download Jarvis AI Assistant for Windows 64-bit installer version ${release.version}`}
            className="inline-flex items-center gap-1.5 rounded-lg bg-cyan-400 px-3.5 py-2 text-xs font-semibold text-slate-950 transition hover:bg-cyan-300"
          >
            <ArrowDownToLine aria-hidden="true" className="h-3.5 w-3.5" />
            Download EXE
          </a>
        </div>
      </header>

      <main>
        {/* Hero Section */}
        <section aria-label="Product overview and download" className="blueprint-grid border-b border-slate-800/80">
          <div className="mx-auto grid max-w-6xl gap-12 px-5 py-16 lg:grid-cols-12 lg:items-center lg:py-24">
            <div className="lg:col-span-6">
              <div className="inline-flex items-center gap-2 rounded-full border border-cyan-500/30 bg-cyan-500/10 px-3 py-1 font-mono text-[11px] text-cyan-300">
                <span>Windows 10 &amp; 11</span>
                <span aria-hidden="true" className="text-slate-600">•</span>
                <span>{release.tagName}</span>
                <span aria-hidden="true" className="text-slate-600">•</span>
                <span>{releaseDate}</span>
              </div>

              <h1 className="mt-5 text-3xl font-semibold tracking-tight text-white sm:text-5xl sm:leading-[1.12]">
                Jarvis AI Assistant for Windows — Voice-First Desktop AI App.
              </h1>

              <p className="mt-4 max-w-xl text-base leading-relaxed text-slate-400">
                Start your free voice AI assistant download for Windows 10 and 11. This
                Gemini-powered Windows assistant runs as a frameless Jarvis desktop overlay and
                hands-free PC assistant—press <code className="text-cyan-300">Ctrl+Shift+Space</code>{" "}
                anytime to manage Gmail &amp; Calendar, control Chrome tabs, or trigger Windows workflows.
              </p>

              <div className="mt-8 flex flex-wrap items-center gap-3">
                <a
                  href="/api/download?arch=x64"
                  aria-label={`Download Jarvis AI Assistant for Windows 64-bit (${release.x64Installer.sizeLabel})`}
                  className="inline-flex items-center gap-2.5 rounded-xl bg-cyan-400 px-5 py-3 text-sm font-semibold text-slate-950 shadow-[0_0_24px_rgba(34,211,238,0.22)] transition hover:bg-cyan-300"
                >
                  <ArrowDownToLine aria-hidden="true" className="h-4 w-4" />
                  Download for Windows
                  <span className="rounded bg-slate-950/15 px-1.5 py-0.5 font-mono text-[11px]">
                    x64 ({release.x64Installer.sizeLabel})
                  </span>
                </a>

                <a
                  href="/api/download?arch=arm64"
                  aria-label={`Download Jarvis AI Assistant for Windows ARM64 (${release.arm64Installer.sizeLabel})`}
                  className="inline-flex items-center gap-2 rounded-xl border border-slate-700 bg-[#0b1220] px-4 py-3 text-xs font-medium text-slate-200 transition hover:border-cyan-400/50 hover:text-cyan-200"
                >
                  ARM64 Installer
                </a>

                <Link
                  href={release.releaseUrl}
                  target="_blank"
                  rel="noreferrer"
                  aria-label={`View Jarvis AI Assistant ${release.tagName} release notes on GitHub`}
                  className="inline-flex items-center gap-1.5 px-3 py-3 text-xs font-medium text-slate-400 transition hover:text-slate-100"
                >
                  <Github aria-hidden="true" className="h-3.5 w-3.5" />
                  Release Notes
                </Link>
              </div>

              <div className="mt-5 flex flex-wrap items-center gap-x-5 gap-y-2 text-xs text-slate-500">
                <span className="inline-flex items-center gap-1.5">
                  <CheckCircle2 aria-hidden="true" className="h-3.5 w-3.5 text-emerald-400" />
                  No Node.js or Python required on desktop
                </span>
                <span className="inline-flex items-center gap-1.5">
                  <CheckCircle2 aria-hidden="true" className="h-3.5 w-3.5 text-emerald-400" />
                  Auto-updates via GitHub Releases
                </span>
                <span className="inline-flex items-center gap-1.5">
                  <CheckCircle2 aria-hidden="true" className="h-3.5 w-3.5 text-emerald-400" />
                  Zero bundled API keys
                </span>
              </div>
            </div>

            {/* Authentic Desktop Overlay Showcase Frame */}
            <aside
              aria-label="Interactive preview of the Jarvis AI Assistant Windows 11 desktop overlay displaying system telemetry, glowing voice orb, and system tray controls"
              className="lg:col-span-6"
            >
              <div className="relative rounded-2xl border border-cyan-500/25 bg-[#08101d] p-4 shadow-2xl">
                <div className="flex items-center justify-between border-b border-slate-800/90 pb-3">
                  <div className="flex items-center gap-2.5">
                    <span className="h-2.5 w-2.5 rounded-full bg-cyan-400 shadow-[0_0_8px_#22d3ee]" />
                    <span className="font-mono text-xs font-semibold tracking-[0.14em] text-slate-200">
                      J.A.R.V.I.S OVERLAY • {release.tagName}
                    </span>
                  </div>
                  <div className="flex items-center gap-2 font-mono text-[10px] text-slate-400">
                    <span className="rounded border border-emerald-500/35 bg-emerald-500/10 px-2 py-0.5 text-emerald-300">
                      PC BRIDGE: ONLINE
                    </span>
                    <span className="rounded border border-slate-700 px-2 py-0.5">
                      Ctrl+Shift+Space
                    </span>
                  </div>
                </div>

                <div className="mt-4 grid gap-3 sm:grid-cols-3">
                  <div className="rounded-xl border border-slate-800 bg-[#060c17] p-3">
                    <p className="font-mono text-[10px] uppercase tracking-wider text-cyan-300">
                      System Telemetry
                    </p>
                    <div className="mt-3 space-y-2 text-[11px] text-slate-300">
                      <div className="flex justify-between">
                        <span className="text-slate-500">Overlay Mode</span>
                        <span>Always On Top</span>
                      </div>
                      <div className="flex justify-between">
                        <span className="text-slate-500">Latency</span>
                        <span className="text-emerald-300">Single-Call Audio</span>
                      </div>
                      <div className="flex justify-between">
                        <span className="text-slate-500">Tray Status</span>
                        <span>Background Ready</span>
                      </div>
                    </div>
                  </div>

                  <div className="flex flex-col items-center justify-center rounded-xl border border-cyan-500/20 bg-[#050a14] p-5 text-center">
                    <div className="relative flex h-24 w-24 items-center justify-center rounded-full border border-cyan-400/45 bg-cyan-500/10 shadow-[0_0_32px_rgba(34,211,238,0.25)]">
                      <div className="h-14 w-14 rounded-full border border-sky-300/60 bg-cyan-400/20" />
                      <div className="absolute h-5 w-5 rounded-full bg-cyan-300 shadow-[0_0_14px_#67e8f9]" />
                    </div>
                    <p className="mt-3 font-mono text-[10px] tracking-[0.18em] text-cyan-200">
                      LISTENING • READY
                    </p>
                  </div>

                  <div className="rounded-xl border border-slate-800 bg-[#060c17] p-3">
                    <p className="font-mono text-[10px] uppercase tracking-wider text-cyan-300">
                      System Tray Controls
                    </p>
                    <ul className="mt-2.5 space-y-1.5 font-mono text-[11px] text-slate-300">
                      <li className="text-cyan-200">• Open Jarvis</li>
                      <li>• Hide Jarvis</li>
                      <li className="text-emerald-300">✓ Launch at startup</li>
                      <li>• Check for updates</li>
                      <li className="text-slate-500">• Quit application</li>
                    </ul>
                  </div>
                </div>

                <div className="mt-3 flex items-center justify-between rounded-xl border border-slate-800 bg-[#060b15] px-3.5 py-2.5 text-xs text-slate-400">
                  <span className="truncate font-mono">
                    &ldquo;Open Gmail and check unread priority emails&rdquo;
                  </span>
                  <span className="shrink-0 font-mono text-[10px] text-cyan-300">
                    VOICE HUD • BENGALI / EN
                  </span>
                </div>
              </div>
            </aside>
          </div>
        </section>

        {/* Capabilities Grid */}
        <section id="features" aria-labelledby="features-heading" className="mx-auto max-w-6xl px-5 py-16">
          <div className="max-w-2xl">
            <p className="font-mono text-xs uppercase tracking-[0.2em] text-cyan-400">
              Desktop Architecture
            </p>
            <h2 id="features-heading" className="mt-2 text-2xl font-semibold text-white sm:text-3xl">
              Built for daily Windows workflows, not wrapped browser chrome.
            </h2>
          </div>

          <div className="mt-10 grid gap-5 sm:grid-cols-2 lg:grid-cols-3">
            {features.map((feat) => {
              const Icon = feat.icon;
              return (
                <article
                  key={feat.title}
                  className="rounded-2xl border border-slate-800/90 bg-[#080e1a] p-5 transition hover:border-cyan-500/35"
                >
                  <div className="flex h-9 w-9 items-center justify-center rounded-lg border border-cyan-500/30 bg-cyan-500/10 text-cyan-300">
                    <Icon aria-hidden="true" className="h-4 w-4" />
                  </div>
                  <h3 className="mt-4 text-base font-medium text-white">{feat.title}</h3>
                  <p className="mt-2 text-sm leading-relaxed text-slate-400">{feat.desc}</p>
                </article>
              );
            })}
          </div>
        </section>

        {/* System Requirements & Install Steps */}
        <section
          id="requirements"
          aria-labelledby="requirements-heading"
          className="border-y border-slate-800/80 bg-[#070b15]"
        >
          <div className="mx-auto grid max-w-6xl gap-10 px-5 py-16 lg:grid-cols-2">
            <div>
              <div className="inline-flex items-center gap-2 font-mono text-xs uppercase tracking-[0.18em] text-cyan-400">
                <Cpu aria-hidden="true" className="h-4 w-4" />
                System Requirements
              </div>
              <h2 id="requirements-heading" className="mt-2 text-2xl font-semibold text-white">
                Lightweight footprint on Windows 10 &amp; 11
              </h2>
              <div className="mt-6 space-y-3 rounded-2xl border border-slate-800 bg-[#080f1c] p-5 text-sm">
                <div className="flex justify-between border-b border-slate-800/70 pb-2.5">
                  <span className="text-slate-400">Operating System</span>
                  <span className="font-medium text-slate-100">Windows 10 / 11 (x64 or ARM64)</span>
                </div>
                <div className="flex justify-between border-b border-slate-800/70 pb-2.5">
                  <span className="text-slate-400">Memory (RAM)</span>
                  <span className="font-medium text-slate-100">4 GB minimum (8 GB recommended)</span>
                </div>
                <div className="flex justify-between border-b border-slate-800/70 pb-2.5">
                  <span className="text-slate-400">Disk Space</span>
                  <span className="font-medium text-slate-100">350 MB free storage</span>
                </div>
                <div className="flex justify-between border-b border-slate-800/70 pb-2.5">
                  <span className="text-slate-400">Audio Input</span>
                  <span className="font-medium text-slate-100">Any system microphone for voice mode</span>
                </div>
                <div className="flex justify-between">
                  <span className="text-slate-400">Backend Connection</span>
                  <span className="font-medium text-slate-100">Local FastAPI or hosted HTTPS URL</span>
                </div>
              </div>
            </div>

            <div>
              <div className="inline-flex items-center gap-2 font-mono text-xs uppercase tracking-[0.18em] text-cyan-400">
                <Terminal aria-hidden="true" className="h-4 w-4" />
                Installation &amp; SmartScreen Note
              </div>
              <h2 className="mt-2 text-2xl font-semibold text-white">
                Up and running in under a minute
              </h2>
              <ol className="mt-6 space-y-4 rounded-2xl border border-slate-800 bg-[#080f1c] p-5 text-sm text-slate-300">
                <li className="flex gap-3">
                  <span className="flex h-6 w-6 shrink-0 items-center justify-center rounded-full border border-cyan-500/40 bg-cyan-500/10 font-mono text-xs text-cyan-300">
                    1
                  </span>
                  <div>
                    <h3 className="font-medium text-white">Download the Windows NSIS Installer</h3>
                    <p className="mt-0.5 text-slate-400">
                      Run <code className="text-cyan-300">{release.x64Installer.name}</code> (or ARM64
                      on Snapdragon Copilot+ PCs). Desktop and Start Menu shortcuts are added cleanly.
                    </p>
                  </div>
                </li>
                <li className="flex gap-3">
                  <span className="flex h-6 w-6 shrink-0 items-center justify-center rounded-full border border-cyan-500/40 bg-cyan-500/10 font-mono text-xs text-cyan-300">
                    2
                  </span>
                  <div>
                    <h3 className="font-medium text-white">Bypass Unsigned SmartScreen Prompt</h3>
                    <p className="mt-0.5 text-slate-400">
                      If Microsoft Defender SmartScreen warns on an unsigned release, click{" "}
                      <strong className="text-slate-200">More info</strong> →{" "}
                      <strong className="text-slate-200">Run anyway</strong>.
                    </p>
                  </div>
                </li>
                <li className="flex gap-3">
                  <span className="flex h-6 w-6 shrink-0 items-center justify-center rounded-full border border-cyan-500/40 bg-cyan-500/10 font-mono text-xs text-cyan-300">
                    3
                  </span>
                  <div>
                    <h3 className="font-medium text-white">Connect Your Jarvis Backend &amp; Unlock</h3>
                    <p className="mt-0.5 text-slate-400">
                      Enter your FastAPI server URL (`http://localhost:8000/api/v1` or remote HTTPS)
                      and sign in cleanly with your owner vault credentials.
                    </p>
                  </div>
                </li>
              </ol>
            </div>
          </div>
        </section>

        {/* FAQ Section */}
        <section id="faq" aria-labelledby="faq-heading" className="mx-auto max-w-4xl px-5 py-16">
          <div className="mb-8 text-center">
            <p className="font-mono text-xs uppercase tracking-[0.2em] text-cyan-400">FAQ</p>
            <h2 id="faq-heading" className="mt-2 text-2xl font-semibold text-white">
              Frequently Asked Questions
            </h2>
          </div>
          <FaqSection />
        </section>
      </main>

      {/* Footer */}
      <footer className="border-t border-slate-800/80 px-5 py-8 text-xs text-slate-500">
        <div className="mx-auto flex max-w-6xl flex-wrap items-center justify-between gap-4">
          <p>
            Jarvis AI Assistant ({release.tagName}) — Built by Mithun Talukdar
          </p>
          <div className="flex items-center gap-5">
            <Link
              href={release.releaseUrl}
              target="_blank"
              rel="noreferrer"
              aria-label="Open latest Jarvis AI Assistant release on GitHub"
              className="hover:text-slate-300"
            >
              Latest GitHub Release
            </Link>
            <Link
              href={release.repoUrl}
              target="_blank"
              rel="noreferrer"
              aria-label="Open Jarvis AI Assistant GitHub repository"
              className="hover:text-slate-300"
            >
              Source Code
            </Link>
          </div>
        </div>
      </footer>
    </div>
  );
}
