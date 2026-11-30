import path from "node:path";
import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  reactStrictMode: true,
  // Keep build tracing scoped to this app even if another lockfile exists above it.
  outputFileTracingRoot: path.join(process.cwd()),
};

export default nextConfig;
