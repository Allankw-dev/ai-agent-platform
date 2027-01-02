import Link from "next/link";

import { SITE_LINKS } from "@/components/site-header";

/** In the footer only: people look for them there, and the menu stays short. */
const LEGAL_LINKS = [
  { href: "/privacy", label: "Privacy" },
  { href: "/terms", label: "Terms" },
];

export function SiteFooter() {
  return (
    <footer className="border-t border-border/60">
      <div className="mx-auto flex max-w-6xl flex-col gap-4 px-6 py-8 text-sm text-muted-foreground">
        <nav aria-label="Site">
          <ul className="flex flex-wrap gap-x-6 gap-y-2">
            {[...SITE_LINKS, ...LEGAL_LINKS].map((link) => (
              <li key={link.href}>
                <Link
                  href={link.href}
                  className="text-foreground underline-offset-4 hover:underline"
                >
                  {link.label}
                </Link>
              </li>
            ))}
          </ul>
        </nav>
        <p>
          Ackgate is in active development. Features described here are the product direction, not a
          finished release.
        </p>
      </div>
    </footer>
  );
}
