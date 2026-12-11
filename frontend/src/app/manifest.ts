import type { MetadataRoute } from "next";

export default function manifest(): MetadataRoute.Manifest {
  return {
    name: "Jarvis Master App",
    short_name: "Jarvis",
    description: "Personal AI Voice & Task Assistant HUD.",
    start_url: "/",
    display: "standalone",
    orientation: "portrait-primary",
    background_color: "#060A12",
    theme_color: "#22D3EE",
    icons: [
      {
        src: "/icons/icon-192.png",
        sizes: "192x192",
        type: "image/png",
      },
      {
        src: "/icons/icon-512.png",
        sizes: "512x512",
        type: "image/png",
      },
      {
        src: "/icons/icon-maskable-512.png",
        sizes: "512x512",
        type: "image/png",
        purpose: "maskable",
      },
    ],
  };
}
