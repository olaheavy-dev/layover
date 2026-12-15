// Whether the place list has an Explore page's place (asked by the proxy before the page streams,
// so an unknown place gets a real 404). Not server-only: the proxy (src/proxy.ts) reads it.
import { SERVER_API_TIMEOUT_MS } from "@/lib/api/timeout";

/**
 * True only when the backend answers 404 for `GET /v1/places/{slug}`, which reads Layover's own
 * place list and calls nothing outside. Anything else (the place is there, a shared name, the
 * backend fails or can't be reached, no API_BASE_URL) is left to the page.
 */
export async function placeIsMissing(
  slug: string,
  {
    baseUrl,
    fetch: send = fetch,
  }: {
    baseUrl: string | undefined;
    fetch?: (url: string, init?: RequestInit) => Promise<Response>;
  },
): Promise<boolean> {
  if (!baseUrl) return false;
  const base = baseUrl.endsWith("/") ? baseUrl.slice(0, -1) : baseUrl;
  try {
    const response = await send(`${base}/v1/places/${encodeURIComponent(slug)}`, {
      signal: AbortSignal.timeout(SERVER_API_TIMEOUT_MS),
      headers: { accept: "application/json" },
    });
    await response.body?.cancel();
    return response.status === 404;
  } catch {
    return false;
  }
}
