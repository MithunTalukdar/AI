const FALLBACK_SITE_URL = "https://hey-jarves.vercel.app";

export function getSiteUrl(): string {
  const raw = process.env.NEXT_PUBLIC_SITE_URL?.trim() || FALLBACK_SITE_URL;
  return raw.replace(/\/+$/, "");
}

export const SITE_URL = getSiteUrl();
