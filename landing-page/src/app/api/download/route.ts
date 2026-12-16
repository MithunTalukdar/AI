import { NextRequest, NextResponse } from "next/server";
import { getLatestRelease } from "@/lib/github";

export async function GET(request: NextRequest) {
  const arch = request.nextUrl.searchParams.get("arch") === "arm64" ? "arm64" : "x64";
  const release = await getLatestRelease({ fresh: true });
  const targetAsset = arch === "arm64" ? release.arm64Installer : release.x64Installer;
  const redirectTarget = release.isLiveRelease ? targetAsset.url : release.releaseUrl;
  return NextResponse.redirect(redirectTarget, 302);
}
