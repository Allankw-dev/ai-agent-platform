import Link from "next/link";

import { Brand } from "@/components/brand";
import { HeaderAuthLinks } from "@/components/header-auth-links";
import { ThemeToggle } from "@/components/theme-toggle";

/** The public pages, also listed in the footer, where a phone (no menu here) reaches them. */
export const SITE_LINKS = [
  { href: "/use-cases", label: "Use cases" },
  { href: "/approvals", label: "Approvals" },
  { href: "/pricing", label: "Pricing" },
  { href: "/status", label: "Status" },
];

export function SiteHeader() {
  return (
    <header className="sticky top-0 z-20 border-b border-border/60 bg-background/80 backdrop-blur">
      <div className="mx-auto flex h-16 max-w-6xl items-center justify-between px-6">
        <Link href="/" className="rounded-lg">
          <Brand />
        </Link>
        <div className="flex items-center gap-2">
          <nav aria-label="Main" className="hidden items-center gap-1 text-sm md:flex">
            {SITE_LINKS.map((link) => (
              <Link
                key={link.href}
                href={link.href}
                className="rounded-md px-3 py-2 text-muted-foreground transition-colors hover:text-foreground"
              >
                {link.label}
              </Link>
            ))}
          </nav>
          <span className="max-sm:hidden">
            <ThemeToggle />
          </span>
          <HeaderAuthLinks />
        </div>
      </div>
    </header>
  );
}
