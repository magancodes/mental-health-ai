/** @type {import('next').NextConfig} */

// The FastAPI core holds the provider keys. Proxying it under /api keeps the
// browser on one origin — no CORS, and no Azure or Sarvam credential ever
// reaches the client.
const BACKEND = process.env.KARMA_BACKEND_URL || "http://127.0.0.1:8790";

const nextConfig = {
  async rewrites() {
    return [{ source: "/api/:path*", destination: `${BACKEND}/api/:path*` }];
  },
};

export default nextConfig;
