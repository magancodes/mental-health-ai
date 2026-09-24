export const dynamic = "force-dynamic";
export const runtime = "nodejs";
export const maxDuration = 60;

function backendOrigin() {
  let raw = (process.env.KARMA_BACKEND_URL || "").trim().replace(/\/+$/, "");
  if (!raw) raw = "http://127.0.0.1:8790";
  if (!/^https?:\/\//i.test(raw)) raw = `https://${raw}`;
  return new URL(raw).origin;
}

function targetUrl(req, path) {
  const joined = Array.isArray(path) ? path.join("/") : path || "";
  const { search } = new URL(req.url);
  return `${backendOrigin()}/api/${joined}${search}`;
}

async function proxy(req, { params }) {
  const dest = targetUrl(req, params.path);
  const headers = new Headers();
  req.headers.forEach((value, key) => {
    const lower = key.toLowerCase();
    if (lower === "host" || lower === "connection" || lower === "content-length") return;
    headers.set(key, value);
  });

  const init = { method: req.method, headers };
  if (req.method !== "GET" && req.method !== "HEAD") {
    init.body = Buffer.from(await req.arrayBuffer());
  }

  const res = await fetch(dest, init);
  const out = new Headers();
  res.headers.forEach((value, key) => {
    const lower = key.toLowerCase();
    if (lower === "transfer-encoding" || lower === "connection") return;
    out.set(key, value);
  });
  return new Response(res.body, { status: res.status, statusText: res.statusText, headers: out });
}

export const GET = proxy;
export const POST = proxy;
export const PUT = proxy;
export const PATCH = proxy;
export const DELETE = proxy;
