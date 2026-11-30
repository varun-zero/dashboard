import type { Metadata } from "next";
import "./globals.css";
import { AstryxProviders } from "@/components/AstryxProviders";

export const metadata: Metadata = {
  title: "YT COMMAND — CutsFM Operations",
  description: "Local-first YouTube Shorts discovery, auditing, and publishing command center.",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en" data-astryx-theme="neutral" data-theme="dark" suppressHydrationWarning>
      <body>
        <AstryxProviders>{children}</AstryxProviders>
      </body>
    </html>
  );
}
