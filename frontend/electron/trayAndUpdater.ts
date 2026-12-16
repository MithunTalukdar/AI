import { Menu, Tray, app, globalShortcut, nativeImage } from "electron";
import { autoUpdater } from "electron-updater";
import type { DesktopConfigStore } from "./configStore";
import { resolveDesktopAsset, type OverlayWindowManager } from "./overlayManager";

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

export class TrayAndUpdaterManager {
  private tray: Tray | null = null;
  private updateState: DesktopUpdateState = { status: "idle" };
  private registeredShortcut: string | null = null;

  constructor(
    private readonly store: DesktopConfigStore,
    private readonly overlay: OverlayWindowManager
  ) {}

  public applyStartupSetting(enabled: boolean): void {
    if (!app.isPackaged || process.platform !== "win32") {
      return;
    }
    app.setLoginItemSettings({
      openAtLogin: enabled,
      path: process.execPath,
      args: ["--autostart"],
    });
  }

  public registerGlobalShortcut(shortcut: string): boolean {
    if (this.registeredShortcut) {
      globalShortcut.unregister(this.registeredShortcut);
      this.registeredShortcut = null;
    }
    const cleaned = shortcut.trim();
    if (!cleaned) return false;
    try {
      const ok = globalShortcut.register(cleaned, () => {
        this.overlay.toggleVisibilityOrFocus();
      });
      if (ok) {
        this.registeredShortcut = cleaned;
      }
      return ok;
    } catch {
      return false;
    }
  }

  public initTray(): Tray {
    const iconPath = resolveDesktopAsset("tray-icon.png");
    const image = nativeImage.createFromPath(iconPath);
    const tray = new Tray(image);
    tray.setToolTip(`Jarvis AI Assistant v${app.getVersion()}`);

    tray.on("click", () => {
      this.overlay.toggleVisibilityOrFocus();
    });
    tray.on("double-click", () => {
      this.overlay.showAndFocus(true);
    });

    this.tray = tray;
    this.rebuildTrayMenu();
    return tray;
  }

  public rebuildTrayMenu(): void {
    if (!this.tray) return;
    const cfg = this.store.getPublicConfig();
    const menu = Menu.buildFromTemplate([
      {
        label: "Open Jarvis",
        click: () => this.overlay.showAndFocus(true),
      },
      {
        label: "Hide Jarvis",
        click: () => this.overlay.hideToTray(),
      },
      { type: "separator" },
      {
        label: "Launch at startup",
        type: "checkbox",
        checked: cfg.launchAtStartup,
        click: (item) => {
          this.store.update({ launchAtStartup: item.checked });
          this.applyStartupSetting(item.checked);
          this.rebuildTrayMenu();
        },
      },
      {
        label: "Check for updates",
        click: () => {
          this.overlay.showAndFocus(true);
          void this.checkForUpdates();
        },
      },
      { type: "separator" },
      {
        label: "Quit application",
        click: () => {
          this.overlay.markQuitting();
          app.quit();
        },
      },
    ]);
    this.tray.setContextMenu(menu);
  }

  public getUpdateState(): DesktopUpdateState {
    return this.updateState;
  }

  private emitUpdateState(next: DesktopUpdateState): void {
    this.updateState = next;
    const win = this.overlay.getWindow();
    if (win) {
      win.webContents.send("jarvis:update-state", next);
    }
  }

  public initAutoUpdater(): void {
    autoUpdater.autoDownload = true;
    autoUpdater.autoInstallOnAppQuit = true;

    autoUpdater.on("checking-for-update", () => {
      this.emitUpdateState({ status: "checking", message: "Checking GitHub Releases..." });
    });

    autoUpdater.on("update-available", (info) => {
      this.emitUpdateState({
        status: "available",
        version: info.version,
        message: `Downloading Jarvis v${info.version}...`,
      });
    });

    autoUpdater.on("update-not-available", (info) => {
      this.emitUpdateState({
        status: "not-available",
        version: info.version,
        message: "You are running the latest version.",
      });
    });

    autoUpdater.on("download-progress", (progress) => {
      this.emitUpdateState({
        status: "downloading",
        progress: Math.round(progress.percent),
        message: `Downloading update (${Math.round(progress.percent)}%)...`,
      });
    });

    autoUpdater.on("update-downloaded", (info) => {
      this.emitUpdateState({
        status: "downloaded",
        version: info.version,
        message: `Jarvis v${info.version} ready to install.`,
      });
    });

    autoUpdater.on("error", (err) => {
      this.emitUpdateState({
        status: "error",
        message: err instanceof Error ? err.message : "Update check failed.",
      });
    });

    if (app.isPackaged) {
      setTimeout(() => {
        void this.checkForUpdates();
      }, 12000);
    }
  }

  public async checkForUpdates(): Promise<DesktopUpdateState> {
    if (!app.isPackaged) {
      this.emitUpdateState({
        status: "unsupported",
        message: "Auto-updates only run in packaged Windows builds.",
      });
      return this.updateState;
    }
    try {
      await autoUpdater.checkForUpdates();
    } catch (err) {
      this.emitUpdateState({
        status: "error",
        message: err instanceof Error ? err.message : "Could not check for updates.",
      });
    }
    return this.updateState;
  }

  public installDownloadedUpdate(): void {
    if (!app.isPackaged) return;
    this.overlay.markQuitting();
    autoUpdater.quitAndInstall(false, true);
  }

  public dispose(): void {
    globalShortcut.unregisterAll();
    if (this.tray && !this.tray.isDestroyed()) {
      this.tray.destroy();
    }
    this.tray = null;
  }
}
