export const dynamic = "force-dynamic";
export const runtime = "nodejs";
export const maxDuration = 60;

function backendOrigin() {
  let raw = (process.env.KARMA_BACKEND_URL || "").trim().replace(/\/+$/, "");
  if (!raw) {
    if (process.env.VERCEL) {
      throw new Error("KARMA_BACKEND_URL is not set on Vercel");
    }
    raw = "http://127.0.0.1:8790";
  }
  if (!/^https?:\/\//i.test(raw)) raw = `https://${raw}`;
  return new URL(raw).origin;
}

function targetUrl(req, path) {
  const joined = Array.isArray(path) ? path.join("/") : path || "";
  const { search } = new URL(req.url);
  return `${backendOrigin()}/api/${joined}${search}`;
}

async function proxy(req, context) {
  try {
    const params = await context.params;
    const dest = targetUrl(req, params?.path);
    const headers = new Headers();
    req.headers.forEach((value, key) => {
      const lower = key.toLowerCase();
      if (
        lower === "host" ||
        lower === "connection" ||
        lower === "content-length" ||
        lower === "accept-encoding"
      ) {
        return;
      }
      headers.set(key, value);
    });

    const init = { method: req.method, headers, redirect: "manual" };
    if (req.method !== "GET" && req.method !== "HEAD") {
      const buf = Buffer.from(await req.arrayBuffer());
      if (buf.length) {
        init.body = buf;
        init.duplex = "half";
      }
    }

    const res = await fetch(dest, init);
    const out = new Headers();
    res.headers.forEach((value, key) => {
      const lower = key.toLowerCase();
      if (
        lower === "transfer-encoding" ||
        lower === "connection" ||
        lower === "content-encoding" ||
        lower === "content-length"
      ) {
        return;
      }
      out.set(key, value);
    });
    const buf = Buffer.from(await res.arrayBuffer());
    return new Response(buf, { status: res.status, statusText: res.statusText, headers: out });
  } catch (err) {
    const detail = err?.message === "fetch failed"
      ? "Could not reach the Karma API. " + (process.env.VERCEL
        ? "Check KARMA_BACKEND_URL and that the backend is running."
        : "Start the backend with: cd backend && .venv/bin/python karma_main.py (default port 8790), or check KARMA_BACKEND_URL.")
      : err?.message || "Could not reach the Karma API";
    return Response.json(
      { detail },
      { status: 502 }
    );
  }
}

export const GET = proxy;
export const POST = proxy;
export const PUT = proxy;
export const PATCH = proxy;
export const DELETE = proxy;
