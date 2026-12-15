"use client";

import { useCallback, useRef, useState } from "react";

import { nearestTown, type Town } from "./nearestTown";

// Agent's calls (register 15 Dec 2026): low accuracy is enough for a town and is gentler on privacy
// and battery; give up after 10 seconds; a reading up to 5 minutes old is fine.
export const GEOLOCATION_OPTIONS: PositionOptions = {
  enableHighAccuracy: false,
  timeout: 10_000,
  maximumAge: 300_000,
};

// Some browsers never call back after the permission prompt is dismissed, so the page stops waiting
// itself, a little after the browser's own 10 seconds plus the time to answer the prompt (agent's
// call, #297 review).
export const GEOLOCATION_GUARD_MS = 30_000;

// How long the page waits for the town list once it has the position, so a stalled connection never
// leaves the chip locked (agent's call, Codex review of #384).
export const LIST_GUARD_MS = 10_000;

export type NearMeFailure =
  "denied" | "unavailable" | "list" | "timeout" | "none" | "abroad" | "unsupported";

// Only a status and a town name: the position is never part of the state.
export type NearMeState =
  | { status: "idle" }
  | { status: "locating" }
  | { status: "found"; town: string }
  | { status: "failed"; reason: NearMeFailure };

// The code of a GeolocationPositionError: 1 permission denied, 2 position unavailable, 3 timeout.
// https://developer.mozilla.org/en-US/docs/Web/API/GeolocationPositionError/code
const ERROR_REASONS: Record<number, NearMeFailure> = {
  1: "denied",
  2: "unavailable",
  3: "timeout",
};

type TownsFile = {
  box: [number, number, number, number];
  towns: [string, number, number, number][];
};

// Asks the browser for the position on a tap only, turns it into the nearest town name on this
// device and returns the name. The position lives in one function call: it is not put in state,
// storage, a log or a request. The town list (a file Layover serves, the same for everyone) is
// asked for at the same moment as the position, so no request is made once the position is known.
export function useNearMe(): {
  state: NearMeState;
  locate: () => Promise<string | null>;
  reset: () => void;
} {
  const [state, setState] = useState<NearMeState>({ status: "idle" });
  const busy = useRef(false);

  const locate = useCallback(async (): Promise<string | null> => {
    if (busy.current) return null; // one request at a time
    const fail = (reason: NearMeFailure) => {
      setState({ status: "failed", reason });
      return null;
    };
    if (typeof navigator === "undefined" || !("geolocation" in navigator)) {
      return fail("unsupported");
    }
    busy.current = true;
    setState({ status: "locating" });
    try {
      const townsFile = import("@/lib/nearMe/towns.json").then(
        (module) => module.default as unknown as TownsFile,
      );
      townsFile.catch(() => undefined); // answered below; no unhandled rejection meanwhile
      let position: GeolocationPosition;
      try {
        position = await new Promise<GeolocationPosition>((resolve, reject) => {
          // The first answer wins: a late one from the browser is ignored by the promise.
          const guard = setTimeout(() => reject({ code: 3 }), GEOLOCATION_GUARD_MS);
          navigator.geolocation.getCurrentPosition(
            (found) => {
              clearTimeout(guard);
              resolve(found);
            },
            (failed) => {
              clearTimeout(guard);
              reject(failed);
            },
            GEOLOCATION_OPTIONS,
          );
        });
      } catch (caught) {
        const code = (caught as Partial<GeolocationPositionError> | null)?.code ?? 0;
        return fail(ERROR_REASONS[code] ?? "unavailable");
      }
      let file: TownsFile;
      try {
        let listGuard: ReturnType<typeof setTimeout> | undefined;
        const deadline = new Promise<never>((_, reject) => {
          listGuard = setTimeout(() => reject(new Error("town list timeout")), LIST_GUARD_MS);
        });
        try {
          file = await Promise.race([townsFile, deadline]);
        } finally {
          clearTimeout(listGuard);
        }
      } catch {
        return fail("list");
      }
      const towns: Town[] = file.towns.map(([name, lat, lon, uk]) => ({
        name,
        lat,
        lon,
        uk: uk === 1,
      }));
      const nearest = nearestTown(
        position.coords.latitude,
        position.coords.longitude,
        towns,
        file.box,
      );
      if (nearest.kind === "town") {
        setState({ status: "found", town: nearest.name });
        return nearest.name;
      }
      return fail(nearest.kind);
    } finally {
      busy.current = false;
    }
  }, []);

  const reset = useCallback(() => setState({ status: "idle" }), []);

  return { state, locate, reset };
}
