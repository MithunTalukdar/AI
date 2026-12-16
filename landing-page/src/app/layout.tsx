import type { Metadata } from "next";
import { Inter, JetBrains_Mono } from "next/font/google";
import { SITE_URL } from "@/lib/site";
import "./globals.css";

const inter = Inter({
  subsets: ["latin"],
  display: "swap",
  variable: "--font-inter",
});

const jetbrainsMono = JetBrains_Mono({
  subsets: ["latin"],
  display: "swap",
  variable: "--font-jetbrains-mono",
});

const SITE_TITLE = "Jarvis AI Assistant for Windows — Voice-First Desktop AI App";
const SITE_DESCRIPTION =
  "Free voice AI assistant download for Windows 10 & Windows 11. Jarvis desktop overlay is a Gemini-powered Windows assistant with hands-free PC control, Chrome tabs, Gmail automation, and system tray residency.";

export const metadata: Metadata = {
  metadataBase: new URL(SITE_URL),
  title: {
    default: SITE_TITLE,
    template: "%s | Jarvis AI Assistant",
  },
  description: SITE_DESCRIPTION,
  keywords: [
    "Jarvis AI Assistant",
    "Jarvis AI Assistant for Windows",
    "Windows 11 AI assistant",
    "Jarvis desktop overlay",
    "Gemini-powered Windows assistant",
    "free voice AI assistant download",
    "hands-free PC assistant",
    "Windows voice assistant desktop app",
  ],
  authors: [{ name: "Mithun Talukdar", url: "https://github.com/MithunTalukdar" }],
  creator: "Mithun Talukdar",
  publisher: "Mithun Talukdar",
  alternates: {
    canonical: "/",
  },
  robots: {
    index: true,
    follow: true,
    googleBot: {
      index: true,
      follow: true,
      "max-image-preview": "large",
      "max-snippet": -1,
      "max-video-preview": -1,
    },
  },
  openGraph: {
    type: "website",
    url: "/",
    siteName: "Jarvis AI Assistant",
    title: SITE_TITLE,
    description: SITE_DESCRIPTION,
    locale: "en_US",
    images: [
      {
        url: "/opengraph-image",
        width: 1200,
        height: 630,
        alt: "Jarvis AI Assistant for Windows — Voice-first desktop overlay app preview",
      },
    ],
  },
  twitter: {
    card: "summary_large_image",
    title: SITE_TITLE,
    description: SITE_DESCRIPTION,
    images: ["/opengraph-image"],
  },
  icons: {
    icon: "/jarvis-icon.png",
    apple: "/jarvis-icon.png",
  },
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="en" className={`dark ${inter.variable} ${jetbrainsMono.variable}`}>
      <body className="min-h-screen bg-[#050911] text-slate-100 antialiased">
        {children}
      </body>
    </html>
  );
}
