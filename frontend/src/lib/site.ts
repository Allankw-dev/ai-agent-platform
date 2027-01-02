/** What search engines and link previews are told about the public site. */

import { STARTERS } from "@/features/agents/starters";

export const SITE_NAME = "Ackgate";
export const SITE_DESCRIPTION =
  "Build AI agents, connect your tools, and approve what matters. Every action is validated, permissioned and logged.";

/**
 * The pages anyone may find, in the sitemap's order. Each starter agent has its own page, so a new
 * starter is listed without anyone adding it here. Everything else is behind sign-in or a form.
 */
export const PUBLIC_PAGES: readonly string[] = [
  "/",
  "/use-cases",
  ...STARTERS.map((starter) => `/use-cases/${starter.id}`),
  "/approvals",
  "/pricing",
  "/status",
  "/privacy",
  "/terms",
];

/**
 * Where the site lives (NEXT_PUBLIC_SITE_URL), as scheme, host and port only. Unset means this
 * computer. Something that is not an address throws, so no page is built with broken links.
 */
export function siteUrl(raw: string | undefined = process.env.NEXT_PUBLIC_SITE_URL): URL {
  const value = raw?.trim() || "http://localhost:3000";
  return new URL(new URL(value).origin);
}

/**
 * The code Google Search Console gives to prove the site is ours (GOOGLE_SITE_VERIFICATION, read at
 * build time). It is not a secret: it ends up in every page. Only a plain code is accepted, so a
 * pasted whole tag, or a value with spaces or quotes, fails the build instead of being published.
 */
export function searchVerification(
  raw: string | undefined = process.env.GOOGLE_SITE_VERIFICATION,
): { google: string } | undefined {
  const value = raw?.trim();
  if (!value) return undefined;
  if (!/^[A-Za-z0-9_-]{10,100}$/.test(value)) {
    throw new Error("GOOGLE_SITE_VERIFICATION must be only the code from Search Console's tag.");
  }
  return { google: value };
}

/** schema.org facts about the product. Only what is true: no ratings, reviews or prices. */
export function structuredData(base: URL) {
  return {
    "@context": "https://schema.org",
    "@type": "SoftwareApplication",
    name: SITE_NAME,
    description: SITE_DESCRIPTION,
    url: base.href,
    applicationCategory: "BusinessApplication",
    operatingSystem: "Web",
  };
}
