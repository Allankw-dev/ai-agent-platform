import type { MetadataRoute } from "next";

import { PUBLIC_PAGES, siteUrl } from "@/lib/site";

/** The public pages. No "last modified" date: the site has no honest one to give yet. */
export default function sitemap(): MetadataRoute.Sitemap {
  const base = siteUrl();
  return PUBLIC_PAGES.map((path) => ({
    url: new URL(path, base).href,
    changeFrequency: "weekly",
    priority: path === "/" ? 1 : 0.3,
  }));
}
