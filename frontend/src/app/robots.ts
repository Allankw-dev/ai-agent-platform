import type { MetadataRoute } from "next";

import { siteUrl } from "@/lib/site";

/** Crawl the public site; the signed-in app is private and of no use in search results. */
export default function robots(): MetadataRoute.Robots {
  return {
    rules: { userAgent: "*", allow: "/", disallow: ["/orgs/", "/dashboard", "/invite/"] },
    sitemap: new URL("/sitemap.xml", siteUrl()).href,
  };
}
