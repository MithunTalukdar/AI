import { NextResponse } from "next/server";
import { getLatestRelease } from "@/lib/github";

export async function GET() {
  const release = await getLatestRelease();
  return NextResponse.json(release, {
    headers: {
      "Cache-Control": "public, s-maxage=300, stale-while-revalidate=600",
    },
  });
}
