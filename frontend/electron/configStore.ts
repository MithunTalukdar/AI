import fs from "node:fs";
import path from "node:path";
import { app, screen, type Rectangle } from "electron";

export interface DesktopConfig {
  backendUrl: string;
  alwaysOnTop: boolean;
  launchAtStartup: boolean;
  globalShortcut: string;
  bubbleMode: boolean;
  onboardingDismissed: boolean;
  expandedBounds?: Rectangle;
  bubblePosition?: { x: number; y: number };
}

const DEFAULT_CONFIG: DesktopConfig = {
  backendUrl: "http://localhost:8000/api/v1",
  alwaysOnTop: true,
  launchAtStartup: true,
  globalShortcut: "CommandOrControl+Shift+Space",
  bubbleMode: false,
  onboardingDismissed: false,
};

export const BUBBLE_WIDTH = 120;
export const BUBBLE_HEIGHT = 120;
export const EXPANDED_DEFAULT_WIDTH = 1140;
export const EXPANDED_DEFAULT_HEIGHT = 750;
export const EXPANDED_MIN_WIDTH = 420;
export const EXPANDED_MIN_HEIGHT = 560;

export function sanitizeBackendUrl(raw: string | undefined): string {
  const cleaned = (raw ?? "").trim().replace(/\/+$/, "");
  if (!cleaned) {
    return DEFAULT_CONFIG.backendUrl;
  }
  try {
    const withScheme = /^https?:\/\//i.test(cleaned) ? cleaned : `http://${cleaned}`;
    const parsed = new URL(withScheme);
    if (parsed.protocol !== "http:" && parsed.protocol !== "https:") {
      return DEFAULT_CONFIG.backendUrl;
    }
    const base = `${parsed.protocol}//${parsed.host}${parsed.pathname}`.replace(/\/+$/, "");
    return base.endsWith("/api/v1") ? base : `${base}/api/v1`;
  } catch {
    return DEFAULT_CONFIG.backendUrl;
  }
}

export function clampRectangleToDisplay(bounds: Rectangle): Rectangle {
  const display = screen.getDisplayMatching(bounds);
  const area = display.workArea;
  const width = Math.min(Math.max(bounds.width, 100), area.width);
  const height = Math.min(Math.max(bounds.height, 100), area.height);
  const x = Math.min(Math.max(bounds.x, area.x), area.x + area.width - width);
  const y = Math.min(Math.max(bounds.y, area.y), area.y + area.height - height);
  return { x: Math.round(x), y: Math.round(y), width: Math.round(width), height: Math.round(height) };
}

export function getDefaultExpandedBounds(): Rectangle {
  const cursor = screen.getCursorScreenPoint();
  const display = screen.getDisplayNearestPoint(cursor);
  const area = display.workArea;
  const width = Math.min(EXPANDED_DEFAULT_WIDTH, Math.round(area.width * 0.92));
  const height = Math.min(EXPANDED_DEFAULT_HEIGHT, Math.round(area.height * 0.9));
  return {
    x: Math.round(area.x + (area.width - width) / 2),
    y: Math.round(area.y + (area.height - height) / 2),
    width,
    height,
  };
}

export function getDefaultBubbleBounds(): Rectangle {
  const display = screen.getPrimaryDisplay();
  const area = display.workArea;
  return {
    x: Math.round(area.x + area.width - BUBBLE_WIDTH - 24),
    y: Math.round(area.y + area.height - BUBBLE_HEIGHT - 24),
    width: BUBBLE_WIDTH,
    height: BUBBLE_HEIGHT,
  };
}

export class DesktopConfigStore {
  private readonly filePath: string;
  private config: DesktopConfig;

  constructor() {
    this.filePath = path.join(app.getPath("userData"), "desktop-config.json");
    this.config = this.load();
  }

  private load(): DesktopConfig {
    try {
      if (!fs.existsSync(this.filePath)) {
        const fresh = { ...DEFAULT_CONFIG };
        this.saveToDisk(fresh);
        return fresh;
      }
      const raw = JSON.parse(fs.readFileSync(this.filePath, "utf8")) as Partial<DesktopConfig>;
      return {
        backendUrl: sanitizeBackendUrl(raw.backendUrl),
        alwaysOnTop: raw.alwaysOnTop ?? DEFAULT_CONFIG.alwaysOnTop,
        launchAtStartup: raw.launchAtStartup ?? DEFAULT_CONFIG.launchAtStartup,
        globalShortcut:
          typeof raw.globalShortcut === "string" && raw.globalShortcut.trim()
            ? raw.globalShortcut.trim()
            : DEFAULT_CONFIG.globalShortcut,
        bubbleMode: Boolean(raw.bubbleMode),
        onboardingDismissed: Boolean(raw.onboardingDismissed),
        expandedBounds: raw.expandedBounds,
        bubblePosition: raw.bubblePosition,
      };
    } catch {
      return { ...DEFAULT_CONFIG };
    }
  }

  private saveToDisk(data: DesktopConfig): void {
    try {
      fs.mkdirSync(path.dirname(this.filePath), { recursive: true });
      fs.writeFileSync(this.filePath, JSON.stringify(data, null, 2), "utf8");
    } catch {
      // Non-fatal if userData write temporarily fails
    }
  }

  public getPublicConfig(): DesktopConfig {
    return {
      backendUrl: this.config.backendUrl,
      alwaysOnTop: this.config.alwaysOnTop,
      launchAtStartup: this.config.launchAtStartup,
      globalShortcut: this.config.globalShortcut,
      bubbleMode: this.config.bubbleMode,
      onboardingDismissed: this.config.onboardingDismissed,
      expandedBounds: this.config.expandedBounds,
      bubblePosition: this.config.bubblePosition,
    };
  }

  public update(patch: Partial<DesktopConfig>): DesktopConfig {
    this.config = {
      ...this.config,
      ...(patch.backendUrl !== undefined
        ? { backendUrl: sanitizeBackendUrl(patch.backendUrl) }
        : {}),
      ...(patch.alwaysOnTop !== undefined ? { alwaysOnTop: Boolean(patch.alwaysOnTop) } : {}),
      ...(patch.launchAtStartup !== undefined
        ? { launchAtStartup: Boolean(patch.launchAtStartup) }
        : {}),
      ...(patch.globalShortcut !== undefined && patch.globalShortcut.trim()
        ? { globalShortcut: patch.globalShortcut.trim() }
        : {}),
      ...(patch.bubbleMode !== undefined ? { bubbleMode: Boolean(patch.bubbleMode) } : {}),
      ...(patch.onboardingDismissed !== undefined
        ? { onboardingDismissed: Boolean(patch.onboardingDismissed) }
        : {}),
      ...(patch.expandedBounds ? { expandedBounds: patch.expandedBounds } : {}),
      ...(patch.bubblePosition ? { bubblePosition: patch.bubblePosition } : {}),
    };
    this.saveToDisk(this.config);
    return this.getPublicConfig();
  }
}
