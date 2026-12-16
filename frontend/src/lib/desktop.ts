export interface DesktopConfig {
  backendUrl: string;
  alwaysOnTop: boolean;
  launchAtStartup: boolean;
  globalShortcut: string;
  bubbleMode: boolean;
  onboardingDismissed: boolean;
}

export interface DesktopUpdateState {
  status:
    | "idle"
    | "checking"
    | "available"
    | "not-available"
    | "downloading"
    | "downloaded"
    | "error"
    | "unsupported";
  version?: string;
  progress?: number;
  message?: string;
}

export interface JarvisDesktopBridge {
  isDesktop: true;
  platform: string;
  appVersion: string;
  getConfigSync: () => DesktopConfig;
  updateConfig: (patch: Partial<DesktopConfig>) => Promise<DesktopConfig>;
  toggleBubbleMode: (collapsed?: boolean) => Promise<DesktopConfig>;
  showWindow: () => Promise<void>;
  hideToTray: () => Promise<void>;
  startWindowDrag: () => void;
  stopWindowDrag: () => void;
  setIgnoreMouseEvents: (ignore: boolean) => void;
  checkForUpdates: () => Promise<DesktopUpdateState>;
  installUpdate: () => Promise<void>;
  openExternal: (url: string) => Promise<void>;
  onUpdateState: (cb: (state: DesktopUpdateState) => void) => () => void;
  onOverlayModeChanged: (cb: (collapsed: boolean) => void) => () => void;
  onTriggerVoiceShortcut: (cb: () => void) => () => void;
  onVisibilityChanged: (cb: (visible: boolean) => void) => () => void;
}

declare global {
  interface Window {
    jarvisDesktop?: JarvisDesktopBridge;
  }
}

export const BACKEND_URL_STORAGE_KEY = "jarvis_backend_url_override";

export function getDesktopBridge(): JarvisDesktopBridge | null {
  if (typeof window === "undefined") {
    return null;
  }
  return window.jarvisDesktop?.isDesktop ? window.jarvisDesktop : null;
}

export function isElectronDesktop(): boolean {
  return getDesktopBridge() !== null;
}

export function normalizeBackendApiUrl(raw: string): string {
  const cleaned = raw.trim().replace(/\/+$/, "");
  if (!cleaned) {
    return "http://localhost:8000/api/v1";
  }
  const withScheme = /^https?:\/\//i.test(cleaned) ? cleaned : `http://${cleaned}`;
  return withScheme.endsWith("/api/v1") ? withScheme : `${withScheme}/api/v1`;
}
