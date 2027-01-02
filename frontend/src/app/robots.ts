import type { MetadataRoute } from "next";

import { siteUrl } from "@/lib/site";

/**
 * Crawlers that collect pages to train AI models. Ackgate's pages are not training material; AI
 * search (OAI-SearchBot, Claude-SearchBot, PerplexityBot) and ordinary search engines still read
 * them, so the product can be found and cited. Google-Extended is a token, not a crawler: it
 * keeps pages out of Gemini training without touching Google Search.
 */
const AI_TRAINING = ["GPTBot", "ClaudeBot", "Google-Extended", "Applebot-Extended", "CCBot"];

/** Crawl the public site; the signed-in app is private and of no use in search results. */
export default function robots(): MetadataRoute.Robots {
  return {
    rules: [
      { userAgent: "*", allow: "/", disallow: ["/orgs/", "/dashboard", "/invite/"] },
      { userAgent: AI_TRAINING, disallow: "/" },
    ],
    sitemap: new URL("/sitemap.xml", siteUrl()).href,
  };
}
