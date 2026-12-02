import type { Metadata } from "next";
import "@fontsource/ibm-plex-sans/400.css";
import "@fontsource/ibm-plex-sans/500.css";
import "@fontsource/ibm-plex-sans/600.css";
import "./globals.css";
import { HealthProvider } from "@/components/Health";
import { Shell } from "@/components/Shell";

export const metadata: Metadata = {
  title: "Grant application assistant",
  description: "Drafts BSFZ applications for the German R&D tax credit",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body className="min-h-screen antialiased">
        <HealthProvider>
          <Shell>{children}</Shell>
        </HealthProvider>
      </body>
    </html>
  );
}
