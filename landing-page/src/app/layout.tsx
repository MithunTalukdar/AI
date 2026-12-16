import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "Jarvis AI Assistant — Native Windows Desktop Overlay",
  description:
    "Download Jarvis AI Assistant for Windows 10 & Windows 11. Frameless floating desktop overlay, system tray residency, direct voice control, and automatic updates.",
  icons: {
    icon: "/jarvis-icon.png",
  },
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="en" className="dark">
      <body className="min-h-screen bg-[#050911] text-slate-100 antialiased">
        {children}
      </body>
    </html>
  );
}
