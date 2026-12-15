import type { NextConfig } from "next";

// The website forwards /api and /media to the Python backend, so the browser only ever
// talks to one address (http://localhost:3000). No CORS, and it works in every browser.
const BACKEND = (process.env.SAHIDISHA_BACKEND_URL || "http://127.0.0.1:8000").replace(/\/$/, "");

const nextConfig: NextConfig = {
  cacheComponents: true,
  partialPrefetching: true,
  experimental: {
    // Fallback upload path: forwarded bodies are buffered in memory, so allow large videos
    // (same 1 GB cap as the backend) and slow uploads (10 minutes).
    proxyClientMaxBodySize: "1gb",
    proxyTimeout: 10 * 60 * 1000,
  },
  async rewrites() {
    return [
      { source: "/api/:path*", destination: `${BACKEND}/api/:path*` },
      { source: "/media/:path*", destination: `${BACKEND}/media/:path*` },
    ];
  },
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
