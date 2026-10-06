/** @type {import('next').NextConfig} */

// /api is proxied at runtime by app/api/[...path]/route.js so `next build`
// does not need KARMA_BACKEND_URL and Vercel never sees a localhost rewrite.
const nextConfig = {};

export default nextConfig;
