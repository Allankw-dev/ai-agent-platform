import { readFileSync } from "node:fs";
import { join } from "node:path";

import { afterEach, describe, expect, it, vi } from "vitest";

import { metadata as appMetadata } from "@/app/(app)/layout";
import { metadata as authMetadata } from "@/app/(auth)/layout";
import { metadata as homeMetadata } from "@/app/(marketing)/page";
import { metadata as rootMetadata } from "@/app/layout";
import { COLORS, alt, size } from "@/app/opengraph-image";
import robots from "@/app/robots";
import sitemap from "@/app/sitemap";
import { PUBLIC_PAGES, searchVerification, siteUrl, structuredData } from "@/lib/site";

afterEach(() => vi.unstubAllEnvs());

describe("the site's address", () => {
  it("comes from NEXT_PUBLIC_SITE_URL, reduced to scheme, host and port", () => {
    expect(siteUrl("https://ackgate.example/some/path?x=1").href).toBe("https://ackgate.example/");
  });

  it("is this computer when nothing is set", () => {
    expect(siteUrl("").href).toBe("http://localhost:3000/");
    expect(siteUrl(undefined).href).toBe("http://localhost:3000/");
  });

  it("refuses something that is not an address, instead of building broken links", () => {
    expect(() => siteUrl("ackgate dot com")).toThrow();
  });
});

describe("what search engines are told", () => {
  it("may crawl the public site but not the signed-in app", () => {
    vi.stubEnv("NEXT_PUBLIC_SITE_URL", "https://ackgate.example");
    const rules = [robots().rules].flat();
    expect(rules[0]).toEqual({
      userAgent: "*",
      allow: "/",
      disallow: ["/orgs/", "/dashboard", "/invite/"],
    });
    expect(robots().sitemap).toBe("https://ackgate.example/sitemap.xml");
  });

  it("keeps the pages out of AI training, but open to AI search", () => {
    const rules = [robots().rules].flat();
    const blocked = rules.filter((rule) => rule.disallow === "/").flatMap((rule) => rule.userAgent);
    expect(blocked).toEqual(
      expect.arrayContaining(["GPTBot", "ClaudeBot", "Google-Extended", "CCBot"]),
    );
    for (const search of ["OAI-SearchBot", "Claude-SearchBot", "PerplexityBot", "Googlebot"]) {
      expect(blocked).not.toContain(search);
    }
  });

  it("lists only the public pages, at the site's own address", () => {
    vi.stubEnv("NEXT_PUBLIC_SITE_URL", "https://ackgate.example");
    expect(sitemap().map((entry) => entry.url)).toEqual(
      PUBLIC_PAGES.map((path) => `https://ackgate.example${path === "/" ? "/" : path}`),
    );
  });

  it("keeps sign-in and signed-in pages out of search results", () => {
    expect(appMetadata.robots).toEqual({ index: false, follow: false });
    expect(authMetadata.robots).toEqual({ index: false, follow: true });
  });

  it("names one address as the real home page", () => {
    expect(homeMetadata.alternates?.canonical).toBe("/");
  });
});

describe("link previews (WhatsApp, LinkedIn, X)", () => {
  it("carry the name, the description and a large picture", () => {
    expect(rootMetadata.metadataBase).toBeInstanceOf(URL);
    expect(rootMetadata.openGraph).toMatchObject({ type: "website", siteName: "Ackgate" });
    expect(rootMetadata.twitter).toMatchObject({ card: "summary_large_image" });
    expect(size).toEqual({ width: 1200, height: 630 });
    expect(alt).toMatch(/Ackgate/);
  });

  it("use only colours that are tokens of the dark theme", () => {
    const css = readFileSync(join(process.cwd(), "src/app/globals.css"), "utf8");
    const dark = css.slice(0, css.indexOf('[data-theme="light"]'));
    for (const colour of Object.values(COLORS)) expect(dark).toContain(`: ${colour};`);
  });
});

describe("what Google is told about the product", () => {
  it("says what it is, and claims nothing that was not measured", () => {
    const data = structuredData(new URL("https://ackgate.example"));
    expect(data).toMatchObject({
      "@context": "https://schema.org",
      "@type": "SoftwareApplication",
      name: "Ackgate",
      url: "https://ackgate.example/",
      applicationCategory: "BusinessApplication",
    });
    // Ratings, reviews, prices and download counts are never made up.
    for (const key of ["aggregateRating", "review", "offers", "downloadCount"]) {
      expect(data).not.toHaveProperty(key);
    }
  });
});

describe("proving to Google Search Console that the site is ours", () => {
  it("puts the code from GOOGLE_SITE_VERIFICATION on every page, and nothing when it is unset", () => {
    expect(searchVerification(" abc-DEF_123 ")).toEqual({ google: "abc-DEF_123" });
    expect(searchVerification("")).toBeUndefined();
    expect(searchVerification(undefined)).toBeUndefined();
  });

  it("refuses a value that is not a plain code, so a pasted tag or stray characters are never published", () => {
    for (const bad of ['<meta name="google-site-verification" content="x">', "two words", 'a"b'])
      expect(() => searchVerification(bad)).toThrow();
  });
});
