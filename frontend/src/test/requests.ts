// The address a `fetch` spy was called with, as path and query. The typed API client (`api` from
// `@/lib/api/browser`) calls `fetch` with a Request; a plain call passes a string.
export function pathOf(input: unknown): string {
  const text = input instanceof Request ? input.url : String(input);
  const url = new URL(text, "http://localhost");
  return url.pathname + url.search;
}
