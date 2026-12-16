import { app, ipcMain, screen, shell } from "electron";
import { DesktopConfigStore, type DesktopConfig } from "./configStore";
import { startNextServer, stopNextServer } from "./nextServer";
import { OverlayWindowManager } from "./overlayManager";
import { TrayAndUpdaterManager } from "./trayAndUpdater";

app.setName("Jarvis AI Assistant");

const gotSingleLock = app.requestSingleInstanceLock();
if (!gotSingleLock) {
  app.quit();
}

let store: DesktopConfigStore;
let overlay: OverlayWindowManager;
let trayUpdater: TrayAndUpdaterManager;

function registerIpcHandlers(): void {
  ipcMain.on("jarvis:get-version-sync", (event) => {
    event.returnValue = app.getVersion();
  });

  ipcMain.on("jarvis:get-config-sync", (event) => {
    event.returnValue = store.getPublicConfig();
  });

  ipcMain.handle("jarvis:update-config", (_event, patch: Partial<DesktopConfig>) => {
    const prev = store.getPublicConfig();
    const updated = store.update(patch);

    if (updated.alwaysOnTop !== prev.alwaysOnTop) {
      overlay.setAlwaysOnTop(updated.alwaysOnTop);
    }
    if (updated.launchAtStartup !== prev.launchAtStartup) {
      trayUpdater.applyStartupSetting(updated.launchAtStartup);
      trayUpdater.rebuildTrayMenu();
    }
    if (updated.globalShortcut !== prev.globalShortcut) {
      const ok = trayUpdater.registerGlobalShortcut(updated.globalShortcut);
      if (!ok) {
        trayUpdater.registerGlobalShortcut(prev.globalShortcut);
        store.update({ globalShortcut: prev.globalShortcut });
        throw new Error(`Could not register hotkey '${updated.globalShortcut}'.`);
      }
    }
    return store.getPublicConfig();
  });

  ipcMain.handle("jarvis:toggle-bubble", (_event, collapsed?: boolean) => {
    const next =
      typeof collapsed === "boolean" ? collapsed : !store.getPublicConfig().bubbleMode;
    overlay.setBubbleMode(next);
    return store.getPublicConfig();
  });

  ipcMain.handle("jarvis:show-window", () => {
    overlay.showAndFocus(true);
  });

  ipcMain.handle("jarvis:hide-to-tray", () => {
    overlay.hideToTray();
  });

  ipcMain.on("jarvis:set-ignore-mouse", (_event, ignore: boolean) => {
    overlay.setIgnoreMouseEvents(Boolean(ignore));
  });

  // Smooth custom drag offset helper for collapsed floating bubble
  let dragTimer: ReturnType<typeof setInterval> | null = null;
  const clearDragTimer = () => {
    if (dragTimer) {
      clearInterval(dragTimer);
      dragTimer = null;
    }
  };
  ipcMain.on("jarvis:start-drag", () => {
    const win = overlay.getWindow();
    if (!win) return;
    clearDragTimer();
    const startMouse = screen.getCursorScreenPoint();
    const startBounds = win.getBounds();
    dragTimer = setInterval(() => {
      const active = overlay.getWindow();
      if (!active) {
        clearDragTimer();
        return;
      }
      const nowPt = screen.getCursorScreenPoint();
      active.setPosition(
        Math.round(startBounds.x + (nowPt.x - startMouse.x)),
        Math.round(startBounds.y + (nowPt.y - startMouse.y))
      );
    }, 16);
  });
  ipcMain.on("jarvis:end-drag", clearDragTimer);

  ipcMain.handle("jarvis:check-updates", () => trayUpdater.checkForUpdates());

  ipcMain.handle("jarvis:install-update", () => {
    trayUpdater.installDownloadedUpdate();
  });

  ipcMain.handle("jarvis:open-external", (_event, rawUrl: string) => {
    try {
      const parsed = new URL(rawUrl);
      if (parsed.protocol === "https:" || parsed.protocol === "http:") {
        return shell.openExternal(parsed.toString());
      }
    } catch {
      // ignore invalid URL
    }
    return Promise.resolve();
  });
}

if (gotSingleLock) {
  app.on("second-instance", () => {
    overlay?.showAndFocus(true);
  });

  void app.whenReady().then(async () => {
    app.setAppUserModelId("com.mithuntalukdar.jarvis");
    store = new DesktopConfigStore();
    overlay = new OverlayWindowManager(store);
    trayUpdater = new TrayAndUpdaterManager(store, overlay);

    registerIpcHandlers();

    const cfg = store.getPublicConfig();
    trayUpdater.applyStartupSetting(cfg.launchAtStartup);
    trayUpdater.initTray();
    trayUpdater.registerGlobalShortcut(cfg.globalShortcut);
    trayUpdater.initAutoUpdater();

    const targetUrl = await startNextServer();
    overlay.createWindow(targetUrl, process.argv.includes("--autostart") && cfg.bubbleMode);
  });

  app.on("window-all-closed", () => {
    // Keep alive in System Tray on Windows
  });

  app.on("before-quit", () => {
    overlay?.markQuitting();
    trayUpdater?.dispose();
    stopNextServer();
  });
}
