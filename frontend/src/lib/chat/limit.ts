import { TIMEOUT_MS } from "@/lib/api/proxy";

/**
 * How long the proxy lets a chat reply stream. The proxy's timer covers the whole response, body
 * included, so the usual 60 s (`TIMEOUT_MS`) would cut a long streamed reply off part-way.
 *
 * Measured on 30 Nov 2026: a sample reply (the routes stream sample runs until build step 2's
 * PR B) took about 0.1 s through the proxy; see the PR for #156. No real reply could be measured
 * yet: the agents arrive with PR B, and a model call needs the owner's go-ahead. Until then the
 * limit comes from the backend's own model settings (backend/src/app/settings.py): one model call
 * may take `llm_timeout_seconds` (60 s) and is tried at most `llm_max_retries` + 1 (3) times, so
 * 3 minutes lets the backend give up first and send its own RUN_ERROR. Measure a real reply when
 * the website and the agents are joined (plan, Task 18) and set this again from it.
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
