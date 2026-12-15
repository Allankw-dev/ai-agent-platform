/** What search engines and link previews are told about the public site. */

export const SITE_NAME = "Ackgate";
export const SITE_DESCRIPTION =
  "Build AI agents, connect your tools, and approve what matters. Every action is validated, permissioned and logged.";

/** The pages anyone may find. Everything else is behind sign-in or a sign-in form. */
export const PUBLIC_PAGES = ["/", "/status"] as const;

/**
 * Where the site lives (NEXT_PUBLIC_SITE_URL), as scheme, host and port only. Unset means this
 * computer. Something that is not an address throws, so no page is built with broken links.
 */
export function siteUrl(raw: string | undefined = process.env.NEXT_PUBLIC_SITE_URL): URL {
  const value = raw?.trim() || "http://localhost:3000";
  return new URL(new URL(value).origin);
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
