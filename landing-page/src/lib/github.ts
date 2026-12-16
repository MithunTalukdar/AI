export interface ReleaseAssetInfo {
  name: string;
  url: string;
  sizeBytes: number;
  sizeLabel: string;
  arch: "x64" | "arm64";
}

export interface LatestReleaseInfo {
  version: string;
  tagName: string;
  publishedAt: string | null;
  releaseUrl: string;
  repoUrl: string;
  notes: string;
  isLiveRelease: boolean;
  x64Installer: ReleaseAssetInfo;
  arm64Installer: ReleaseAssetInfo;
}

const DEFAULT_REPO = "MithunTalukdar/AI";
const configuredRepo = (process.env.NEXT_PUBLIC_GITHUB_REPO ?? DEFAULT_REPO).trim() || DEFAULT_REPO;
const [REPO_OWNER, REPO_NAME] = configuredRepo.includes("/")
  ? (configuredRepo.split("/", 2) as [string, string])
  : ["MithunTalukdar", "AI"];
const REPO_URL = `https://github.com/${REPO_OWNER}/${REPO_NAME}`;
const FALLBACK_VERSION = "1.0.0";
const FALLBACK_TAG = `v${FALLBACK_VERSION}`;

function formatBytes(bytes: number): string {
  if (!bytes || bytes <= 0) return "~189 MB";
  const mb = bytes / (1024 * 1024);
  return `${mb.toFixed(1)} MB`;
}

function buildFallbackRelease(): LatestReleaseInfo {
  const baseDownload = `${REPO_URL}/releases/latest/download`;
  return {
    version: FALLBACK_VERSION,
    tagName: FALLBACK_TAG,
    publishedAt: null,
    releaseUrl: `${REPO_URL}/releases/latest`,
    repoUrl: REPO_URL,
    notes:
      "Initial desktop release featuring the frameless Jarvis Desktop Overlay, System Tray residency, Windows startup support, automatic updates via GitHub Releases, and bundled Next.js runtime.",
    isLiveRelease: false,
    x64Installer: {
      name: `Jarvis-Setup-${FALLBACK_VERSION}-x64.exe`,
      url: `${baseDownload}/Jarvis-Setup-${FALLBACK_VERSION}-x64.exe`,
      sizeBytes: 0,
      sizeLabel: "Windows 64-bit",
      arch: "x64",
    },
    arm64Installer: {
      name: `Jarvis-Setup-${FALLBACK_VERSION}-arm64.exe`,
      url: `${baseDownload}/Jarvis-Setup-${FALLBACK_VERSION}-arm64.exe`,
      sizeBytes: 0,
      sizeLabel: "Windows ARM64",
      arch: "arm64",
    },
  };
}

interface GitHubAsset {
  name?: string;
  browser_download_url?: string;
  size?: number;
}

interface GitHubReleasePayload {
  tag_name?: string;
  published_at?: string;
  html_url?: string;
  body?: string;
  draft?: boolean;
  assets?: GitHubAsset[];
}

function getExeAssets(release: GitHubReleasePayload | null | undefined): GitHubAsset[] {
  const assets = Array.isArray(release?.assets) ? release.assets : [];
  return assets.filter(
    (a) =>
      typeof a.name === "string" &&
      a.name.toLowerCase().endsWith(".exe") &&
      typeof a.browser_download_url === "string"
  );
}

function pickBestRelease(releases: GitHubReleasePayload[]): GitHubReleasePayload | null {
  const published = releases.filter((r) => !r.draft);
  return published.find((r) => getExeAssets(r).length > 0) ?? published[0] ?? null;
}

export async function getLatestRelease(options?: { fresh?: boolean }): Promise<LatestReleaseInfo> {
  const fallback = buildFallbackRelease();
  try {
    const headers: Record<string, string> = {
      Accept: "application/vnd.github+json",
      "User-Agent": "jarvis-landing-page",
    };
    const token = process.env.GITHUB_TOKEN?.trim();
    if (token) {
      headers.Authorization = `Bearer ${token}`;
    }

    const fetchOptions: RequestInit & { next?: { revalidate: number } } = options?.fresh
      ? { headers, cache: "no-store" }
      : { headers, next: { revalidate: 60 } };

    let chosen: GitHubReleasePayload | null = null;
    const latestRes = await fetch(
      `https://api.github.com/repos/${REPO_OWNER}/${REPO_NAME}/releases/latest`,
      fetchOptions
    );

    if (latestRes.ok) {
      const latestData = (await latestRes.json()) as GitHubReleasePayload;
      if (getExeAssets(latestData).length > 0) {
        chosen = latestData;
      } else {
        chosen = latestData;
      }
    }

    // If /releases/latest returned no .exe assets (e.g. partial upload or duplicate tag release), inspect recent releases
    if (!chosen || getExeAssets(chosen).length === 0) {
      const listRes = await fetch(
        `https://api.github.com/repos/${REPO_OWNER}/${REPO_NAME}/releases?per_page=10`,
        fetchOptions
      );
      if (listRes.ok) {
        const listData = (await listRes.json()) as GitHubReleasePayload[];
        if (Array.isArray(listData)) {
          const withExe = pickBestRelease(listData);
          if (withExe && getExeAssets(withExe).length > 0) {
            chosen = withExe;
          } else if (!chosen && withExe) {
            chosen = withExe;
          }
        }
      }
    }

    if (!chosen) {
      return fallback;
    }

    const tag = (chosen.tag_name ?? FALLBACK_TAG).trim() || FALLBACK_TAG;
    const cleanVersion = tag.replace(/^v/i, "");
    const exeAssets = getExeAssets(chosen);

    const universalExe =
      exeAssets.find((a) => {
        const name = a.name!.toLowerCase();
        return !name.includes("x64") && !name.includes("amd64") && !name.includes("arm64") && !name.includes("ia32");
      }) ?? exeAssets[0];

    const x64 =
      exeAssets.find((a) => {
        const name = a.name!.toLowerCase();
        return name.includes("x64") || name.includes("amd64") || name.includes("win64");
      }) ?? universalExe;

    const arm64 =
      exeAssets.find((a) => a.name!.toLowerCase().includes("arm64")) ?? universalExe;

    return {
      version: cleanVersion,
      tagName: tag,
      publishedAt: chosen.published_at ?? null,
      releaseUrl: chosen.html_url || `${REPO_URL}/releases/tag/${tag}`,
      repoUrl: REPO_URL,
      notes: (chosen.body ?? "").trim() || fallback.notes,
      isLiveRelease: exeAssets.length > 0,
      x64Installer: x64
        ? {
            name: x64.name!,
            url: x64.browser_download_url!,
            sizeBytes: x64.size ?? 0,
            sizeLabel: formatBytes(x64.size ?? 0),
            arch: "x64",
          }
        : {
            ...fallback.x64Installer,
            name: `Jarvis-Setup-${cleanVersion}-x64.exe`,
            url: `${REPO_URL}/releases/latest/download/Jarvis-Setup-${cleanVersion}-x64.exe`,
          },
      arm64Installer: arm64
        ? {
            name: arm64.name!,
            url: arm64.browser_download_url!,
            sizeBytes: arm64.size ?? 0,
            sizeLabel: formatBytes(arm64.size ?? 0),
            arch: "arm64",
          }
        : {
            ...fallback.arm64Installer,
            name: `Jarvis-Setup-${cleanVersion}-arm64.exe`,
            url: `${REPO_URL}/releases/latest/download/Jarvis-Setup-${cleanVersion}-arm64.exe`,
          },
    };
  } catch {
    return fallback;
  }
}
