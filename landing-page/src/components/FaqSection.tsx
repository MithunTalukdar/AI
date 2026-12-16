"use client";

import { useState } from "react";
import { ChevronDown } from "lucide-react";

interface FaqItem {
  q: string;
  a: string;
}

const FAQ_ITEMS: FaqItem[] = [
  {
    q: "Do I need Node.js, Python, or developer tools installed to run Jarvis Desktop?",
    a: "No. The Windows installer bundles the complete Electron shell and compiled Next.js server runtime into one self-contained application. Just run the installer and point Jarvis to your backend server URL.",
  },
  {
    q: "Why does Windows SmartScreen show a warning on the installer?",
    a: "Open-source builds without a commercial EV Code Signing certificate trigger Microsoft Defender SmartScreen until the binary builds reputation. Click 'More info' and then 'Run anyway', or inspect every release asset and build workflow directly on GitHub.",
  },
  {
    q: "Are my API keys or personal data baked into the public installer?",
    a: "Never. Zero API keys, database credentials, or environment secrets are included in the installer binary. Backend URL, startup preferences, and window placement stay locally in your Windows AppData folder.",
  },
  {
    q: "How do automatic updates work?",
    a: "Jarvis uses electron-updater pointed at GitHub Releases. Whenever a new tagged version (e.g. v1.1.0) is published, Jarvis checks quietly in the background or when you click 'Check for updates' in the System Tray and prompts you to restart and install.",
  },
  {
    q: "How do I toggle the overlay or disable launch at Windows startup?",
    a: "Press Ctrl+Shift+Space from anywhere to show, focus, or hide Jarvis. You can collapse the HUD into a draggable floating desktop orb bubble, minimize to the System Tray on close, or uncheck 'Launch at startup' inside the Tray menu or Settings.",
  },
];

export function FaqSection() {
  const [openIdx, setOpenIdx] = useState<number | null>(0);

  return (
    <div className="divide-y divide-slate-800/80 rounded-2xl border border-slate-800/90 bg-[#080d18]">
      {FAQ_ITEMS.map((item, idx) => {
        const isOpen = openIdx === idx;
        return (
          <div key={item.q}>
            <button
              type="button"
              onClick={() => setOpenIdx(isOpen ? null : idx)}
              className="flex w-full items-center justify-between gap-4 px-5 py-4 text-left transition hover:bg-slate-900/40"
            >
              <span className="text-sm font-medium text-slate-100">{item.q}</span>
              <ChevronDown
                className={`h-4 w-4 shrink-0 text-slate-400 transition-transform ${
                  isOpen ? "rotate-180 text-cyan-400" : ""
                }`}
              />
            </button>
            {isOpen && (
              <div className="px-5 pb-4 text-sm leading-relaxed text-slate-400">
                {item.a}
              </div>
            )}
          </div>
        );
      })}
    </div>
  );
}
