"use client";

import { useSyncExternalStore } from "react";

import { WIDE_MAP_QUERY } from "./mapConfig";

// Whether the screen is at least 1280 px wide (the layout's `trip` breakpoint). The server and the
// first render say "no" (the phone and tablet layout), and the browser corrects it at once.
function subscribe(onChange: () => void) {
  if (typeof window.matchMedia !== "function") return () => {};
  const query = window.matchMedia(WIDE_MAP_QUERY);
  query.addEventListener("change", onChange);
  return () => query.removeEventListener("change", onChange);
}

export function useIsWide(): boolean {
  return useSyncExternalStore(
    subscribe,
    () => typeof window.matchMedia === "function" && window.matchMedia(WIDE_MAP_QUERY).matches,
    () => false,
  );
}
