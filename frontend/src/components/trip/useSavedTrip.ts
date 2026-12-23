"use client";

import { useCallback, useEffect, useRef } from "react";

import type { components } from "@/lib/api/schema";
import { FactsError } from "@/lib/facts";

import { FACTS_WAIT_MS } from "./useTripFacts";

type WorkingTrip = components["schemas"]["WorkingTrip"];

// A failed read after a reply is tried this many more times.
const RETRIES = 3;

/**
 * The one reader of the saved trip on a working trip's page. It reads after every saved reply, and
 * the facts hook reads through it, so one request serves both. `onRead` gets each answer that is
 * newer than the last one given: a slow read never undoes a later one.
 */
export function useSavedTrip(tripId: string, onRead: (trip: WorkingTrip) => void) {
  const started = useRef(0);
  const applied = useRef(0);
  // The read started for the newest saved reply, and its number. `offered` is that read while the
  // facts hook has not taken it.
  const forReply = useRef(0);
  const offered = useRef<Promise<WorkingTrip> | null>(null);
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

  const request = useCallback(async () => {
    const number = ++started.current;
    const response = await fetch(`/api/v1/trips/${encodeURIComponent(tripId)}`);
    if (!response.ok) throw new FactsError(response.status);
    const trip = (await response.json()) as WorkingTrip;
    if (number > applied.current) {
      applied.current = number;
      read.current(trip);
    }
    return trip;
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

  // The facts hook's read. The first one after a change takes the reply's read, if it is waiting.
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

  return { afterReply, readTrip, settled };
}
