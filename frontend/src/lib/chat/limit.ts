import { TIMEOUT_MS } from "@/lib/api/proxy";

/**
 * How long the proxy lets a chat reply stream. The proxy's timer covers the whole response, body
 * included, so the usual 60 s (`TIMEOUT_MS`) would cut a long streamed reply off part-way.
 *
 * Provisional. Measured on 30 Nov 2026, only on a sample reply: the routes streamed sample runs until
 * build step 2's PR B, and a model call needs the owner's go-ahead, so no real reply could be
 * measured. Since PR E1 the routes run the workflow, but on a scripted model outside production,
 * which takes no model time either. Five first messages sent straight to the backend's POST /v1/chat with curl, on the
 * end-to-end tests' backend and database, took 0.03 to 0.09 s each, whole stream included.
 * 3 minutes is one model call's worst case in the backend's own settings (backend/src/app/settings.py: `llm_timeout_seconds`,
 * 60 s, tried `llm_max_retries` + 1 = 3 times). A real run makes at least two calls in a row (the
 * classifier, then the brief agent), so a run that slow is cut here before the backend sends its
 * own RUN_ERROR, and the traveller sees "Layover could not finish this answer" with Try again.
 * Measure real replies (#183: the first ones are PR E2's live runs, #220) and set this from them.
 */
export const CHAT_TIMEOUT_MS = 180_000;

// The two chat routes: POST /api/v1/chat and POST /api/v1/trips/{trip_id}/chat.
function isChatRoute(method: string, path: string[]): boolean {
  if (method !== "POST") return false;
  const [version, first, , last] = path;
  if (version !== "v1") return false;
  if (path.length === 2) return first === "chat";
  return path.length === 4 && first === "trips" && last === "chat";
}

/** The proxy's limit for one call: longer for the chat routes, which stream a reply. */
export function timeoutFor(method: string, path: string[]): number {
  return isChatRoute(method, path) ? CHAT_TIMEOUT_MS : TIMEOUT_MS;
}
