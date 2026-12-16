import fs from "node:fs";
import path from "node:path";

const root = path.resolve(import.meta.dirname, "..");
const standaloneRoot = path.join(root, ".next", "standalone");

if (!fs.existsSync(standaloneRoot)) {
  throw new Error("Missing .next/standalone directory. Run `npm run build` first.");
}

const serverRoot = fs.existsSync(path.join(standaloneRoot, "server.js"))
  ? standaloneRoot
  : path.join(standaloneRoot, "frontend");

if (!fs.existsSync(path.join(serverRoot, "server.js"))) {
  throw new Error(`Could not locate server.js inside ${standaloneRoot}`);
}

const stageRoot = path.join(root, "desktop-stage", "next-standalone");
fs.rmSync(path.join(root, "desktop-stage"), { recursive: true, force: true });

// Stage under a dedicated subdirectory so electron-builder copies standalone node_modules intact
fs.cpSync(serverRoot, stageRoot, {
  recursive: true,
  dereference: true,
  filter: (src) => {
    const base = path.basename(src);
    return !base.startsWith(".env");
  },
});

const staticSrc = path.join(root, ".next", "static");
const staticDest = path.join(stageRoot, ".next", "static");
if (fs.existsSync(staticSrc)) {
  fs.rmSync(staticDest, { recursive: true, force: true });
  fs.cpSync(staticSrc, staticDest, { recursive: true });
}

const publicSrc = path.join(root, "public");
const publicDest = path.join(stageRoot, "public");
if (fs.existsSync(publicSrc)) {
  fs.rmSync(publicDest, { recursive: true, force: true });
  fs.cpSync(publicSrc, publicDest, { recursive: true });
}

// Double-check no developer .env secrets remain at stage root
for (const name of [".env", ".env.local", ".env.production", ".env.development"]) {
  const candidate = path.join(stageRoot, name);
  if (fs.existsSync(candidate)) {
    fs.rmSync(candidate, { force: true });
  }
}

console.log(`Prepared Electron Next.js standalone server cleanly at: ${stageRoot}`);
