import constants from "next/constants.js";

/** @type {import('next').NextConfig} */
// /api is proxied at runtime by app/api/[...path]/route.js so `next build`
// does not need KARMA_BACKEND_URL and Vercel never sees a localhost rewrite.
const nextConfig = {};

export default function config(phase) {
  return {
    ...nextConfig,
    // Keep production builds from overwriting a running development server.
    distDir: phase === constants.PHASE_DEVELOPMENT_SERVER ? ".next-dev" : ".next",
  };
}
