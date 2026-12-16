import path from "node:path";
import { BrowserWindow, app, screen, session, shell, type Rectangle } from "electron";
import {
  BUBBLE_HEIGHT,
  BUBBLE_WIDTH,
  EXPANDED_MIN_HEIGHT,
  EXPANDED_MIN_WIDTH,
  clampRectangleToDisplay,
  getDefaultBubbleBounds,
  getDefaultExpandedBounds,
  type DesktopConfigStore,
} from "./configStore";

export function resolveDesktopAsset(filename: string): string {
  if (app.isPackaged) {
    return path.join(process.resourcesPath, "desktop-assets", filename);
  }
  return path.join(app.getAppPath(), "desktop-assets", filename);
}

export class OverlayWindowManager {
  private win: BrowserWindow | null = null;
  private isQuitting = false;
  private saveBoundsTimer: ReturnType<typeof setTimeout> | null = null;

  constructor(private readonly store: DesktopConfigStore) {}

  public getWindow(): BrowserWindow | null {
    return this.win && !this.win.isDestroyed() ? this.win : null;
  }

  public markQuitting(): void {
    this.isQuitting = true;
  }

  public configurePermissions(allowedOrigin: string, backendOrigin: string): void {
    const trustedMediaOrigins = new Set([allowedOrigin]);

    session.defaultSession.setPermissionRequestHandler((_webContents, permission, callback, details) => {
      const requestingOrigin = details.requestingUrl ? new URL(details.requestingUrl).origin : "";
      if (
        (permission === "media" || permission === "clipboard-sanitized-write") &&
        trustedMediaOrigins.has(requestingOrigin)
      ) {
        callback(true);
        return;
      }
      callback(false);
    });

    session.defaultSession.setPermissionCheckHandler((_webContents, permission, requestingOrigin) => {
      if (
        (permission === "media" || permission === "clipboard-sanitized-write") &&
        trustedMediaOrigins.has(requestingOrigin)
      ) {
        return true;
      }
      return false;
    });

    // Keep Google OAuth verification functional while opening external URLs in default browser
    this.win?.webContents.setWindowOpenHandler(({ url }) => {
      try {
        const parsed = new URL(url);
        const isGoogleOAuth =
          parsed.hostname === "accounts.google.com" || parsed.origin === backendOrigin;
        if (isGoogleOAuth) {
          return {
            action: "allow",
            overrideBrowserWindowOptions: {
              width: 520,
              height: 680,
              autoHideMenuBar: true,
              title: "Jarvis Google Verification",
              icon: resolveDesktopAsset("icon.ico"),
              webPreferences: {
                contextIsolation: true,
                nodeIntegration: false,
                sandbox: true,
              },
            },
          };
        }
      } catch {
        // fallback external
      }
      void shell.openExternal(url);
      return { action: "deny" };
    });
  }

  public createWindow(initialUrl: string, startCollapsed = false): BrowserWindow {
    const cfg = this.store.getPublicConfig();
    const initialCollapsed = startCollapsed || cfg.bubbleMode;
    const rawBounds: Rectangle = initialCollapsed
      ? {
          x: cfg.bubblePosition?.x ?? getDefaultBubbleBounds().x,
          y: cfg.bubblePosition?.y ?? getDefaultBubbleBounds().y,
          width: BUBBLE_WIDTH,
          height: BUBBLE_HEIGHT,
        }
      : cfg.expandedBounds ?? getDefaultExpandedBounds();

    const safeBounds = clampRectangleToDisplay(rawBounds);

    const win = new BrowserWindow({
      x: safeBounds.x,
      y: safeBounds.y,
      width: safeBounds.width,
      height: safeBounds.height,
      minWidth: initialCollapsed ? BUBBLE_WIDTH : EXPANDED_MIN_WIDTH,
      minHeight: initialCollapsed ? BUBBLE_HEIGHT : EXPANDED_MIN_HEIGHT,
      frame: false,
      transparent: true,
      backgroundColor: "#00000000",
      hasShadow: false,
      resizable: !initialCollapsed,
      maximizable: false,
      fullscreenable: false,
      autoHideMenuBar: true,
      alwaysOnTop: cfg.alwaysOnTop,
      show: false,
      icon: resolveDesktopAsset("icon.ico"),
      webPreferences: {
        preload: path.join(__dirname, "preload.js"),
        contextIsolation: true,
        nodeIntegration: false,
        sandbox: true,
        backgroundThrottling: true,
      },
    });

    win.setMenuBarVisibility(false);
    if (cfg.alwaysOnTop) {
      win.setAlwaysOnTop(true, "screen-saver");
    }

    this.win = win;
    const appOrigin = new URL(initialUrl).origin;
    const backendOrigin = new URL(cfg.backendUrl).origin;
    this.configurePermissions(appOrigin, backendOrigin);

    win.on("close", (event) => {
      if (!this.isQuitting) {
        event.preventDefault();
        this.hideToTray();
      }
    });

    win.on("move", () => this.scheduleSaveBounds());
    win.on("resize", () => this.scheduleSaveBounds());

    win.on("show", () => {
      win.webContents.send("jarvis:visibility-changed", true);
    });
    win.on("hide", () => {
      win.webContents.send("jarvis:visibility-changed", false);
    });

    win.once("ready-to-show", () => {
      win.show();
      win.focus();
    });

    const clampCurrentWindow = () => {
      if (win.isDestroyed()) return;
      const clamped = clampRectangleToDisplay(win.getBounds());
      win.setBounds(clamped);
    };
    screen.on("display-metrics-changed", clampCurrentWindow);
    screen.on("display-removed", clampCurrentWindow);

    void win.loadURL(initialUrl);
    return win;
  }

  private scheduleSaveBounds(): void {
    const win = this.getWindow();
    if (!win) return;
    if (this.saveBoundsTimer) {
      clearTimeout(this.saveBoundsTimer);
    }
    this.saveBoundsTimer = setTimeout(() => {
      const activeWin = this.getWindow();
      if (!activeWin) return;
      const bounds = activeWin.getBounds();
      const cfg = this.store.getPublicConfig();
      if (cfg.bubbleMode) {
        this.store.update({ bubblePosition: { x: bounds.x, y: bounds.y } });
      } else {
        this.store.update({ expandedBounds: bounds });
      }
    }, 250);
  }

  public showAndFocus(expandIfCollapsed = false): void {
    const win = this.getWindow();
    if (!win) return;
    if (expandIfCollapsed && this.store.getPublicConfig().bubbleMode) {
      this.setBubbleMode(false);
    }
    win.setSkipTaskbar(this.store.getPublicConfig().bubbleMode);
    if (!win.isVisible()) {
      win.show();
    }
    if (win.isMinimized()) {
      win.restore();
    }
    win.focus();
  }

  public hideToTray(): void {
    const win = this.getWindow();
    if (!win) return;
    win.setIgnoreMouseEvents(false);
    win.setSkipTaskbar(true);
    win.hide();
  }

  public setAlwaysOnTop(enabled: boolean): void {
    const win = this.getWindow();
    if (!win) return;
    if (enabled) {
      win.setAlwaysOnTop(true, "screen-saver");
    } else {
      win.setAlwaysOnTop(false);
    }
  }

  public setIgnoreMouseEvents(ignore: boolean): void {
    const win = this.getWindow();
    if (!win || !win.isVisible()) return;
    if (ignore) {
      win.setIgnoreMouseEvents(true, { forward: true });
    } else {
      win.setIgnoreMouseEvents(false);
    }
  }

  public setBubbleMode(collapsed: boolean): boolean {
    const win = this.getWindow();
    if (!win) return collapsed;

    const current = win.getBounds();
    const prevCfg = this.store.getPublicConfig();

    if (collapsed && !prevCfg.bubbleMode) {
      this.store.update({ expandedBounds: current, bubbleMode: true });
    } else if (!collapsed && prevCfg.bubbleMode) {
      this.store.update({ bubblePosition: { x: current.x, y: current.y }, bubbleMode: false });
    } else {
      this.store.update({ bubbleMode: collapsed });
    }

    const updated = this.store.getPublicConfig();
    if (collapsed) {
      win.setMinimumSize(BUBBLE_WIDTH, BUBBLE_HEIGHT);
      win.setResizable(false);
      win.setSkipTaskbar(true);
      const target = clampRectangleToDisplay({
        x: updated.bubblePosition?.x ?? getDefaultBubbleBounds().x,
        y: updated.bubblePosition?.y ?? getDefaultBubbleBounds().y,
        width: BUBBLE_WIDTH,
        height: BUBBLE_HEIGHT,
      });
      win.setBounds(target, true);
    } else {
      win.setResizable(true);
      win.setMinimumSize(EXPANDED_MIN_WIDTH, EXPANDED_MIN_HEIGHT);
      win.setSkipTaskbar(false);
      win.setIgnoreMouseEvents(false);
      const target = clampRectangleToDisplay(
        updated.expandedBounds ?? getDefaultExpandedBounds()
      );
      win.setBounds(target, true);
    }

    if (!win.isVisible()) {
      win.show();
    }
    win.focus();
    win.webContents.send("jarvis:overlay-mode-changed", collapsed);
    return collapsed;
  }

  public toggleVisibilityOrFocus(): void {
    const win = this.getWindow();
    if (!win) return;
    if (win.isVisible() && !win.isMinimized()) {
      if (this.store.getPublicConfig().bubbleMode) {
        this.setBubbleMode(false);
      } else {
        this.hideToTray();
      }
      return;
    }
    this.showAndFocus(true);
  }
}
