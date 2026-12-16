import { contextBridge, ipcRenderer, type IpcRendererEvent } from "electron";

function subscribe<T>(channel: string, cb: (payload: T) => void): () => void {
  const listener = (_event: IpcRendererEvent, payload: T) => cb(payload);
  ipcRenderer.on(channel, listener);
  return () => ipcRenderer.removeListener(channel, listener);
}

contextBridge.exposeInMainWorld("jarvisDesktop", {
  isDesktop: true,
  platform: process.platform,
  appVersion: ipcRenderer.sendSync("jarvis:get-version-sync") as string,
  getConfigSync: () => ipcRenderer.sendSync("jarvis:get-config-sync"),
  updateConfig: (patch: Record<string, unknown>) =>
    ipcRenderer.invoke("jarvis:update-config", patch),
  toggleBubbleMode: (collapsed?: boolean) =>
    ipcRenderer.invoke("jarvis:toggle-bubble", collapsed),
  showWindow: () => ipcRenderer.invoke("jarvis:show-window"),
  hideToTray: () => ipcRenderer.invoke("jarvis:hide-to-tray"),
  startWindowDrag: () => ipcRenderer.send("jarvis:start-drag"),
  stopWindowDrag: () => ipcRenderer.send("jarvis:end-drag"),
  setIgnoreMouseEvents: (ignore: boolean) =>
    ipcRenderer.send("jarvis:set-ignore-mouse", Boolean(ignore)),
  checkForUpdates: () => ipcRenderer.invoke("jarvis:check-updates"),
  installUpdate: () => ipcRenderer.invoke("jarvis:install-update"),
  openExternal: (url: string) => ipcRenderer.invoke("jarvis:open-external", url),
  onUpdateState: (cb: (state: unknown) => void) => subscribe("jarvis:update-state", cb),
  onOverlayModeChanged: (cb: (collapsed: boolean) => void) =>
    subscribe("jarvis:overlay-mode-changed", cb),
  onTriggerVoiceShortcut: (cb: () => void) => {
    const fn = () => cb();
    ipcRenderer.on("jarvis:trigger-voice", fn);
    return () => ipcRenderer.removeListener("jarvis:trigger-voice", fn);
  },
  onVisibilityChanged: (cb: (visible: boolean) => void) =>
    subscribe("jarvis:visibility-changed", cb),
});
