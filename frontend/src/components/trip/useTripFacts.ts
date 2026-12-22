"use client";

import { useCallback, useEffect, useMemo, useRef, useState } from "react";

import type { components } from "@/lib/api/schema";
import {
  aboutOf,
  DATED_KINDS,
  FACT_KINDS,
  FactsError,
  isFact,
  streamFacts,
  type FactEvent,
  type FactKind,
  type FactWidget,
  type TripPlace,
} from "@/lib/facts";
import { readBackAll } from "@/lib/readBack";

type WorkingTrip = components["schemas"]["WorkingTrip"];

// The route answers 409 while a run is already going for this trip and place (for example the one a
// month change left behind). The website waits, reads the trip and asks again, for about a minute.
export const FACTS_WAIT_MS = 2000;
const MAX_WAITS = 30;

type Widgets = Partial<Record<FactKind, FactWidget>>;

type State = {
  placeId: string | null;
  monthKey: string | null;
  widgets: Widgets;
  // The cards being fetched: each shows its loading state instead of what was there.
  loading: ReadonlySet<FactKind>;
  // The filled cards that arrived from the route, for "3 new".
  fresh: ReadonlySet<FactKind>;
  // The last run did not finish: the connection dropped or the route refused.
  dropped: boolean;
};

const NONE: ReadonlySet<FactKind> = new Set();

const without = (set: ReadonlySet<FactKind>, ...kinds: FactKind[]) =>
  new Set([...set].filter((kind) => !kinds.includes(kind)));

// The saved or given cards about one place, by kind.
function about(widgets: readonly components["schemas"]["SampleWidget"]["widget"][], id: string) {
  return Object.fromEntries(
    widgets
      .filter(isFact)
      .filter((widget) => aboutOf(widget)?.id === id)
      .map((widget) => [widget.kind, widget]),
  ) as Widgets;
}

function emptyState(placeId: string | null, monthKey: string | null): State {
  return { placeId, monthKey, widgets: {}, loading: NONE, fresh: NONE, dropped: false };
}

// A new month: the dated cards go at once, so May's figures never sit under June. The ones that were
// there go back to loading, except the sea card, which has no loading card. A cleared month leaves
// no dated card at all.
function withMonth(state: State, monthKey: string | null): State {
  const widgets = { ...state.widgets };
  const loading = new Set(without(state.loading, ...DATED_KINDS));
  for (const kind of DATED_KINDS) {
    const held = widgets[kind] !== undefined || state.loading.has(kind);
    if (monthKey !== null && held && kind !== "sea_conditions") loading.add(kind);
    delete widgets[kind];
  }
  const fresh = without(state.fresh, ...DATED_KINDS);
  return { ...state, monthKey, widgets, loading, fresh, dropped: false };
}

// One event of a run. `queued` are the facts waiting to be retried, which stay loading; `full` says
// the run asked for everything that is due, so its `start` names every card to expect.
function applied(state: State, event: FactEvent, full: boolean, queued: FactKind[]): State {
  switch (event.type) {
    case "start": {
      const expected = event.kinds.filter((kind) => kind !== "sea_conditions");
      return {
        ...state,
        loading: new Set([...(full ? [] : state.loading), ...expected, ...queued]),
      };
    }
    case "fact": {
      const widget = event.widget;
      if (!isFact(widget)) return state;
      const { kind } = widget;
      const isNew =
        widget.state === "filled" && kind !== "map" && state.widgets[kind]?.state !== "filled";
      return {
        ...state,
        widgets: { ...state.widgets, [kind]: widget },
        loading: queued.includes(kind) ? state.loading : without(state.loading, kind),
        fresh: isNew ? new Set([...state.fresh, kind]) : state.fresh,
      };
    }
    case "absent": {
      const widgets = { ...state.widgets };
      delete widgets[event.kind];
      return { ...state, widgets, loading: without(state.loading, event.kind) };
    }
    case "done": {
      // A card that was promised and never came is a run that did not finish.
      const missing = [...state.loading].filter((kind) => !queued.includes(kind));
      return {
        ...state,
        loading: without(state.loading, ...missing),
        dropped: state.dropped || missing.length > 0,
      };
    }
  }
}

type Job = { kind?: FactKind; reread: boolean };

/**
 * The fact cards of the trip's place. It shows the saved ones at once and asks the facts route for
 * the rest, again after a new place or month. Cards join as they arrive. An answer for an earlier
 * place or month is left out.
 */
export function useTripFacts(
  tripId: string,
  place: TripPlace | null,
  initial: components["schemas"]["SampleWidget"]["widget"][],
  monthKey: string | null,
): {
  widgets: components["schemas"]["SampleWidget"]["widget"][];
  loading: ReadonlySet<FactKind>;
  newCount: number;
  dropped: boolean;
  // Fetches one failed fact again; with no kind, everything that is still missing.
  retry: (kind?: FactKind) => void;
} {
  const placeId = place?.id ?? null;
  const [state, setState] = useState<State>(() => ({
    ...emptyState(placeId, monthKey),
    widgets: placeId ? about(initial, placeId) : {},
  }));
  // A new place or month is applied while rendering, so an old card is never drawn under it
  // (https://react.dev/learn/you-might-not-need-an-effect#adjusting-some-state-when-a-prop-changes).
  if (state.placeId !== placeId) setState(emptyState(placeId, monthKey));
  else if (state.monthKey !== monthKey) setState(withMonth(state, monthKey));

  const key = `${placeId} ${monthKey}`;
  const firstKey = useRef(key);
  const moved = useRef(false);
  const retryRef = useRef<(kind?: FactKind) => void>(() => {});

  useEffect(() => {
    if (key !== firstKey.current) moved.current = true;
    if (!placeId) return;
    const controller = new AbortController();
    const { signal } = controller;
    const send: typeof fetch = (input, init) => fetch(input, { ...init, signal });
    // The saved facts came with the page; after a change they are read from the trip again.
    const jobs: Job[] = [{ reread: moved.current }];
    let busy = false;

    const change = (next: (current: State) => State) =>
      setState((current) =>
        current.placeId === placeId && current.monthKey === monthKey ? next(current) : current,
      );
    const queued = () => jobs.flatMap((job) => (job.kind ? [job.kind] : []));
    const fail = () => {
      jobs.length = 0;
      change((current) => ({ ...current, loading: NONE, dropped: true }));
    };

    // Takes the saved facts from the trip. False when the trip can't be read or has moved on.
    async function reread(): Promise<boolean> {
      try {
        const response = await send(`/api/v1/trips/${encodeURIComponent(tripId)}`);
        if (!response.ok) return false;
        const trip = (await response.json()) as WorkingTrip;
        if (signal.aborted || trip.place?.id !== placeId) return false;
        const saved = about(readBackAll(trip.facts), placeId!);
        change((current) => ({
          ...current,
          widgets: { ...current.widgets, ...saved },
          loading: without(current.loading, ...(Object.keys(saved) as FactKind[])),
        }));
        return true;
      } catch {
        return false;
      }
    }

    async function run(job: Job): Promise<void> {
      change((current) => ({ ...current, dropped: false }));
      if (job.reread && !(await reread())) return signal.aborted ? undefined : fail();
      for (let waits = 0; waits <= MAX_WAITS; waits += 1) {
        try {
          let finished = false;
          for await (const event of streamFacts(tripId, job.kind, send)) {
            if (signal.aborted) return;
            if (event.place_id !== placeId) continue;
            const waiting = queued();
            change((current) => applied(current, event, job.kind === undefined, waiting));
            finished ||= event.type === "done";
          }
          if (!finished && !signal.aborted) fail();
          return;
        } catch (error) {
          if (signal.aborted) return;
          if (!(error instanceof FactsError && error.status === 409)) return fail();
          await new Promise((resolve) => setTimeout(resolve, FACTS_WAIT_MS));
          if (signal.aborted) return;
          if (!(await reread())) return signal.aborted ? undefined : fail();
        }
      }
      fail();
    }

    // One run at a time: a retry waits for the run that is going.
    async function drain() {
      if (busy) return;
      busy = true;
      while (jobs.length > 0 && !signal.aborted) await run(jobs.shift()!);
      busy = false;
    }

    retryRef.current = (kind) => {
      if (signal.aborted || (kind && queued().includes(kind))) return;
      jobs.push(kind ? { kind, reread: false } : { reread: true });
      change((current) => ({
        ...current,
        dropped: false,
        loading:
          kind && kind !== "sea_conditions" ? new Set([...current.loading, kind]) : current.loading,
      }));
      void drain();
    };
    // Started after the effect, so React's double run in development asks only once.
    queueMicrotask(() => void drain());
    return () => controller.abort();
  }, [tripId, placeId, monthKey, key]);

  const widgets = useMemo(
    () =>
      FACT_KINDS.flatMap((kind) => {
        const widget = state.widgets[kind];
        return widget && !state.loading.has(kind) ? [widget] : [];
      }),
    [state.widgets, state.loading],
  );
  const retry = useCallback((kind?: FactKind) => retryRef.current(kind), []);
  return {
    widgets,
    loading: state.loading,
    newCount: state.fresh.size,
    dropped: state.dropped,
    retry,
  };
}
