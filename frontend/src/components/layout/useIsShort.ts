"use client";

import { useSyncExternalStore } from "react";

// A window too short for the chat and everything round it (#470): a phone on its side, or a page at
// 200% zoom. The limit is the `short` variant's in app/globals.css, which says how it was chosen.
export const SHORT_QUERY = "(height < 34rem)";

function subscribe(onChange: () => void) {
  if (typeof window.matchMedia !== "function") return () => {};
  const query = window.matchMedia(SHORT_QUERY);
  query.addEventListener("change", onChange);
  return () => query.removeEventListener("change", onChange);
}

// The server and the first render say "no", and the browser corrects it at once.
export function useIsShort(): boolean {
  return useSyncExternalStore(
    subscribe,
    () => typeof window.matchMedia === "function" && window.matchMedia(SHORT_QUERY).matches,
    () => false,
  );
}
