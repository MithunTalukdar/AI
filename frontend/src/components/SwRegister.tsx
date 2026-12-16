"use client";

import { useEffect } from "react";
import { isElectronDesktop } from "@/lib/desktop";

export function SwRegister() {
  useEffect(() => {
    if (isElectronDesktop()) {
      return;
    }
    if (
      typeof window !== "undefined" &&
      "serviceWorker" in navigator &&
      process.env.NODE_ENV === "production"
    ) {
      navigator.serviceWorker.register("/sw.js").catch((err) => {
        console.warn("Service worker registration skipped:", err);
      });
    }
  }, []);

  return null;
}
