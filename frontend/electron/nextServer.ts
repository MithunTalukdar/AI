import { spawn, type ChildProcess } from "node:child_process";
import fs from "node:fs";
import http from "node:http";
import net from "node:net";
import path from "node:path";
import { app } from "electron";

let serverProc: ChildProcess | null = null;
let serverUrl: string | null = null;

function findFreePort(): Promise<number> {
  return new Promise((resolve, reject) => {
    const srv = net.createServer();
    srv.unref();
    srv.on("error", reject);
    srv.listen(0, "127.0.0.1", () => {
      const addr = srv.address();
      if (!addr || typeof addr === "string") {
        srv.close(() => reject(new Error("Could not allocate local port.")));
        return;
      }
      const { port } = addr;
      srv.close(() => resolve(port));
    });
  });
}

function httpReachable(targetUrl: string): Promise<boolean> {
  return new Promise((resolve) => {
    const req = http.get(targetUrl, { timeout: 1200 }, (res) => {
      res.resume();
      resolve((res.statusCode ?? 500) < 500);
    });
    req.on("error", () => resolve(false));
    req.on("timeout", () => {
      req.destroy();
      resolve(false);
    });
  });
}

async function waitForServerReady(targetUrl: string, timeoutMs = 20000): Promise<void> {
  const start = Date.now();
  while (Date.now() - start < timeoutMs) {
    if (await httpReachable(targetUrl)) {
      return;
    }
    await new Promise((r) => setTimeout(r, 200));
  }
  throw new Error(`Embedded Next.js server failed to start within ${timeoutMs}ms.`);
}

function resolveStandaloneServerPath(): string {
  if (app.isPackaged) {
    const direct = path.join(process.resourcesPath, "next-standalone", "server.js");
    if (fs.existsSync(direct)) {
      return direct;
    }
    const nested = path.join(process.resourcesPath, "next-standalone", "frontend", "server.js");
    if (fs.existsSync(nested)) {
      return nested;
    }
    throw new Error(`Packaged Next.js standalone server not found at ${direct}`);
  }

  const appRoot = app.getAppPath();
  const devDirect = path.join(appRoot, ".next", "standalone", "server.js");
  if (fs.existsSync(devDirect)) {
    return devDirect;
  }
  const devNested = path.join(appRoot, ".next", "standalone", "frontend", "server.js");
  if (fs.existsSync(devNested)) {
    return devNested;
  }
  throw new Error("Run `npm run build` first or pass ELECTRON_START_URL=http://localhost:3001.");
}

export async function startNextServer(): Promise<string> {
  if (serverUrl) {
    return serverUrl;
  }

  const envUrl = process.env.ELECTRON_START_URL?.trim();
  if (envUrl) {
    await waitForServerReady(envUrl, 15000);
    serverUrl = envUrl;
    return serverUrl;
  }

  if (!app.isPackaged) {
    const devUrl = "http://localhost:3001";
    if (await httpReachable(devUrl)) {
      serverUrl = devUrl;
      return serverUrl;
    }
  }

  const entryPath = resolveStandaloneServerPath();
  const cwd = path.dirname(entryPath);
  const port = await findFreePort();
  const targetUrl = `http://127.0.0.1:${port}`;

  serverProc = spawn(process.execPath, [entryPath], {
    cwd,
    env: {
      ...process.env,
      ELECTRON_RUN_AS_NODE: "1",
      NODE_ENV: "production",
      HOSTNAME: "127.0.0.1",
      PORT: String(port),
      NEXT_TELEMETRY_DISABLED: "1",
    },
    stdio: ["ignore", "pipe", "pipe"],
    windowsHide: true,
  });

  serverProc.stderr?.on("data", (chunk: Buffer) => {
    const line = chunk.toString("utf8").trim();
    if (line) {
      console.warn(`[NextServer] ${line}`);
    }
  });

  await waitForServerReady(targetUrl, 20000);
  serverUrl = targetUrl;
  return serverUrl;
}

export function stopNextServer(): void {
  if (!serverProc) {
    return;
  }
  try {
    serverProc.kill("SIGTERM");
  } catch {
    // ignore cleanup errors
  }
  serverProc = null;
  serverUrl = null;
}
