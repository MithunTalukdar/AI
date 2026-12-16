import { NextRequest, NextResponse } from "next/server";
import { getLatestRelease } from "@/lib/github";

export const dynamic = "force-dynamic";

export async function GET(request: NextRequest) {
  const rawArch = (request.nextUrl.searchParams.get("arch") ?? "x64").trim().toLowerCase();
  const arch = rawArch === "arm64" ? "arm64" : "x64";

  try {
    const release = await getLatestRelease({ fresh: true });
    const targetAsset = arch === "arm64" ? release.arm64Installer : release.x64Installer;
    const redirectTarget =
      release.isLiveRelease && targetAsset.url
        ? targetAsset.url
        : release.releaseUrl || "https://github.com/MithunTalukdar/AI/releases/latest";

    return NextResponse.redirect(redirectTarget, 302);
  } catch {
    return NextResponse.redirect(
      "https://github.com/MithunTalukdar/AI/releases/latest",
      302
    );
  }
}
