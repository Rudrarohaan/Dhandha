function resolveApiBase(): string {
  if (typeof window === "undefined") {
    // Server-side: use Vercel runtime service binding first, then configured URL or localhost.
    return (
      process.env.BACKEND_URL ||
      process.env.NEXT_PUBLIC_API_URL ||
      "http://localhost:8000"
    );
  }
  // Browser-side: default to same-origin relative URLs so Vercel `/api/(.*)` rewrites
  // (or Next.js `/api/[...path]` proxy) route cleanly without hardcoded localhost URLs.
  return process.env.NEXT_PUBLIC_API_URL || "";
}

export class ApiError extends Error {
  status: number;
  constructor(status: number, message: string) {
    super(message);
    this.status = status;
  }
}

export async function apiFetch<T>(
  path: string,
  token: string | null,
  init: RequestInit = {}
): Promise<T> {
  const headers = new Headers(init.headers);
  if (!headers.has("Content-Type") && init.body) {
    headers.set("Content-Type", "application/json");
  }
  if (token) {
    headers.set("Authorization", `Bearer ${token}`);
  }

  const base = resolveApiBase().replace(/\/+$/, "");
  const normalizedPath = path.startsWith("/") ? path : `/${path}`;
  const url = base ? new URL(normalizedPath, `${base}/`).toString() : normalizedPath;

  const res = await fetch(url, { ...init, headers });
  if (!res.ok) {
    let detail = `Request failed (${res.status})`;
    try {
      const body = await res.json();
      if (body?.detail) {
        detail = typeof body.detail === "string" ? body.detail : JSON.stringify(body.detail);
      }
    } catch {
      // ignore non-JSON error
    }
    throw new ApiError(res.status, detail);
  }
  return (await res.json()) as T;
}

export function newIdempotencyKey(prefix = "web"): string {
  if (typeof crypto !== "undefined" && crypto.randomUUID) {
    return `${prefix}-${crypto.randomUUID()}`;
  }
  return `${prefix}-${Date.now()}-${Math.random().toString(36).slice(2, 10)}`;
}
