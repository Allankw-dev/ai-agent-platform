import type { NextConfig } from "next";

import { securityHeaders } from "./src/lib/security-headers";

// Docker on Windows and macOS does not report file changes to Next.js, so Compose asks it to look.
const pollIntervalMs = Number(process.env.WATCH_POLL_MS) || undefined;

const nextConfig: NextConfig = {
  // Only what the server needs, for frontend/Dockerfile.prod. Vercel and development leave it unset.
  output: process.env.NEXT_OUTPUT === "standalone" ? "standalone" : undefined,
  cacheComponents: true,
  poweredByHeader: false,
  async headers() {
    const env = {
      apiUrl: process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000",
      supabaseUrl: process.env.NEXT_PUBLIC_SUPABASE_URL ?? "",
      development: process.env.NODE_ENV === "development",
    };
    return [{ source: "/:path*", headers: securityHeaders(env) }];
  },
  partialPrefetching: true,
  watchOptions: { pollIntervalMs },
  turbopack: {
    rules: {
      "*.css": {
        loaders: ["@tailwindcss/turbopack"],
        as: "*.css",
      },
    },
  },
};

export default nextConfig;
