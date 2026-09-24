/** @type {import('next').NextConfig} */

function backendUrl() {
  let raw = (process.env.KARMA_BACKEND_URL || "").trim().replace(/\/+$/, "");
  if (!raw) {
    if (process.env.VERCEL) {
      throw new Error(
        "Set KARMA_BACKEND_URL on Vercel to your Railway URL, e.g. https://xxx.up.railway.app (https, no trailing slash)."
      );
    }
    raw = "http://127.0.0.1:8790";
  }
  if (!/^https?:\/\//i.test(raw)) raw = `https://${raw}`;
  let parsed;
  try {
    parsed = new URL(raw);
  } catch {
    throw new Error(`KARMA_BACKEND_URL is not a valid URL: ${raw}`);
  }
  if (process.env.VERCEL && (parsed.hostname === "127.0.0.1" || parsed.hostname === "localhost")) {
    throw new Error("KARMA_BACKEND_URL cannot be localhost on Vercel. Use the Railway https URL.");
  }
  return parsed.origin;
}

const BACKEND = backendUrl();

const nextConfig = {
  async rewrites() {
    return [{ source: "/api/:path*", destination: `${BACKEND}/api/:path*` }];
  },
};

export default nextConfig;
