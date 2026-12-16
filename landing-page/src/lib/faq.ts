export interface FaqItem {
  q: string;
  a: string;
}

export const FAQ_ITEMS: FaqItem[] = [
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
