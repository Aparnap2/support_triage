import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  // Server-only modules configuration
  serverExternalPackages: ["@prisma/client", "prisma"],
  // Transpile packages that may have ESM/CJS issues
  transpilePackages: ["better-auth"],
};

export default nextConfig;
