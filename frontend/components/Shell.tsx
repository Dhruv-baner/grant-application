"use client";
import Link from "next/link";
import { usePathname } from "next/navigation";
import type { ReactNode } from "react";
import { DemoNotice } from "./DemoNotice";
import { useHealth } from "./Health";

const NAV = [
  { href: "/", label: "Queue" },
  { href: "/new", label: "New enquiry" },
  { href: "/evals", label: "Evals" },
];

export function Shell({ children }: { children: ReactNode }) {
  const path = usePathname() ?? "/";
  const { health, offline, loading } = useHealth();
  const active = (href: string) => (href === "/" ? path === "/" || path.startsWith("/enquiries") : path.startsWith(href));
  const status = offline ? "Backend offline" : loading || !health ? "Checking backend" : health.ai_enabled ? "AI on" : "AI off";

  return (
    <>
      <a href="#main" className="sr-only focus:not-sr-only focus:absolute focus:left-4 focus:top-4 focus:bg-white focus:px-4 focus:py-2">Skip to content</a>
      <DemoNotice />
      <header className="border-b border-line">
        <div className="mx-auto flex max-w-6xl flex-wrap items-baseline gap-x-10 gap-y-2 px-6 py-4">
          <Link href="/" className="text-base font-semibold">Grant application assistant</Link>
          <nav aria-label="Main" className="flex gap-6">
            {NAV.map((n) => (
              <Link key={n.href} href={n.href} aria-current={active(n.href) ? "page" : undefined}
                className={`text-sm ${active(n.href) ? "font-medium text-ink underline underline-offset-4" : "text-muted hover:text-ink"}`}>
                {n.label}
              </Link>
            ))}
          </nav>
          <p className="ml-auto text-xs text-muted" title={offline ? "Start it with make dev-backend" : undefined}>{status}</p>
        </div>
      </header>
      <main id="main" className="mx-auto max-w-6xl px-6 py-10">{children}</main>
    </>
  );
}
