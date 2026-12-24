"use client";

import { useCallback, useEffect, useRef } from "react";

import type { components } from "@/lib/api/schema";
import { FactsError } from "@/lib/facts";

import { FACTS_WAIT_MS } from "./useTripFacts";

type WorkingTrip = components["schemas"]["WorkingTrip"];

// A failed read after a reply is tried this many more times.
const RETRIES = 3;

// One read of the trip. `number` counts the reads in the order they were asked for.
export type TripRead = { trip: WorkingTrip; number: number };

/**
 * The one reader of the saved trip on a working trip's page. It reads after every saved reply, and
 * the facts hook reads through it, so one request serves both. `onRead` takes on the whole of each
 * answer that is newer than what the page has: a slow read never undoes a later read or a later
 * `trip_update`. It says whether the answer moved the page to another place or month.
 */
export function useSavedTrip(
  tripId: string,
  onRead: (trip: WorkingTrip, number: number) => boolean,
) {
  const started = useRef(0);
  const applied = useRef(0);
  // The read started for the newest saved reply, and its number. `offered` is that read while the
  // facts hook has not taken it.
  const forReply = useRef(0);
  const offered = useRef<Promise<TripRead> | null>(null);
  const read = useRef(onRead);
  useEffect(() => {
    read.current = onRead;
  });
  const gone = useRef(false);
  useEffect(() => {
    gone.current = false;
    return () => {
      gone.current = true;
    };
  }, []);

  const request = useCallback(async (): Promise<TripRead> => {
    const number = ++started.current;
    const response = await fetch(`/api/v1/trips/${encodeURIComponent(tripId)}`);
    if (!response.ok) throw new FactsError(response.status);
    const trip = (await response.json()) as WorkingTrip;
    if (number > applied.current) {
      applied.current = number;
      // A read that moved the page is also the facts hook's read for the new place or month.
      if (read.current(trip, number)) offered.current = Promise.resolve({ trip, number });
    }
    return { trip, number };
  }, [tripId]);

  // A reply has been saved: the trip is read, and again if that fails.
  const afterReply = useCallback(() => {
    const first = request();
    const number = started.current;
    forReply.current = number;
    offered.current = first;
    void first.catch(async () => {
      for (let tries = 0; tries < RETRIES; tries += 1) {
        await new Promise((resolve) => setTimeout(resolve, FACTS_WAIT_MS));
        // A later read, or the next reply's, has this one's answer.
        if (gone.current || applied.current > number || forReply.current !== number) return;
        try {
          await request();
          return;
        } catch {
          // Tried again, then at the next reply.
        }
      }
    });
  }, [request]);

  // A `trip_update` is newer than every read asked for before the newest saved reply's.
  const updated = useCallback(() => {
    applied.current = Math.max(applied.current, forReply.current - 1);
  }, []);

  // How many reads have been asked for.
  const count = useCallback(() => started.current, []);

  // The facts hook's read. The first one after a change takes the read that is waiting for it.
  const readTrip = useCallback(
    (afterChange: boolean) => {
      const waiting = offered.current;
      offered.current = null;
      return afterChange && waiting ? waiting.catch(request) : request();
    },
    [request],
  );

  // Whether the newest saved reply's trip has been read: a card of that reply is then older.
  const settled = useCallback(
    () => forReply.current > 0 && applied.current >= forReply.current,
    [],
  );

  return { afterReply, readTrip, settled, updated, count };
}
