import type { NextConfig } from "next";

// Docker on Windows and macOS does not report file changes to Next.js, so Compose asks it to look.
const pollIntervalMs = Number(process.env.WATCH_POLL_MS) || undefined;

const nextConfig: NextConfig = {
  /* config options here */
  cacheComponents: true,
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
