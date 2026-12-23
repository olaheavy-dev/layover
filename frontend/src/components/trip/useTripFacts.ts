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
// What the trip says now, when it has moved on from what the page shows.
export type TripNow = Pick<WorkingTrip, "place" | "name" | "month_key" | "brief">;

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
  // The filled cards that arrived after the page was opened, for "3 new".
  fresh: ReadonlySet<FactKind>;
  // How many filled cards this run has brought, and the count to say once it is done.
  arrived: number;
  announced: number;
  // The place has just changed: what the trip already holds about it is not new.
  returning: boolean;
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

// The cards a place with none saved can expect, shown loading before the route answers, so nothing
// below them jumps. The route's `start` then says which are coming. Never the sea's (the place may be
// inland) or advice, which the route does not gather yet; no time difference in the UK (the
// backend's `is_uk`).
function expectedOf(place: TripPlace, monthKey: string | null): ReadonlySet<FactKind> {
  const uk = place.country_code ? place.country_code === "GB" : place.country === "United Kingdom";
  return new Set(
    FACT_KINDS.filter(
      (kind) =>
        kind !== "sea_conditions" &&
        kind !== "advice_card" &&
        !(uk && kind === "time_difference") &&
        !(monthKey === null && DATED_KINDS.has(kind)),
    ),
  );
}

function emptyState(placeId: string | null, monthKey: string | null): State {
  return {
    placeId,
    monthKey,
    widgets: {},
    loading: NONE,
    fresh: NONE,
    arrived: 0,
    announced: 0,
    returning: false,
    dropped: false,
  };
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
  return { ...state, monthKey, widgets, loading, fresh, announced: 0, dropped: false };
}

// The state with cards put in, from the route or read back from the trip. A card that was not
// filled before is new. The map is not counted: it is not a fact.
function withCards(state: State, cards: FactWidget[]): State {
  const widgets = { ...state.widgets };
  const fresh = new Set(state.fresh);
  let arrived = state.arrived;
  for (const card of cards) {
    const { kind } = card;
    if (card.state === "filled" && kind !== "map" && widgets[kind]?.state !== "filled") {
      fresh.add(kind);
      arrived += 1;
    }
    widgets[kind] = card;
  }
  return { ...state, widgets, fresh, arrived };
}

const byKind = (cards: FactWidget[]) =>
  Object.fromEntries(cards.map((card) => [card.kind, card])) as Widgets;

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
      return {
        ...withCards(state, [widget]),
        loading: queued.includes(kind) ? state.loading : without(state.loading, kind),
      };
    }
    case "absent": {
      const widgets = { ...state.widgets };
      delete widgets[event.kind];
      return { ...state, widgets, loading: without(state.loading, event.kind) };
    }
    case "done": {
      // A card that was promised and never came is a run that did not finish, unless the trip
      // already holds a good one: the route sends nothing for a card that needs no fetching.
      const missing = [...state.loading].filter((kind) => !queued.includes(kind));
      const broken = missing.filter((kind) => {
        const held = state.widgets[kind];
        return !held || held.state === "error";
      });
      return {
        ...state,
        loading: without(state.loading, ...missing),
        announced: state.arrived,
        dropped: state.dropped || broken.length > 0,
      };
    }
  }
}

// `changed` marks the read that follows a new place or month.
type Job = { kind?: FactKind; reread: boolean; changed?: boolean };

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
  // Called when the trip turns out to have another place or month than the page: the change was
  // missed, or made in another tab. The page takes them on, and what is due loads.
  onStale?: (trip: TripNow) => void,
  // How the trip is read, when the page shares its reads (`useSavedTrip`).
  readTrip?: (afterChange: boolean) => Promise<WorkingTrip>,
): {
  widgets: components["schemas"]["SampleWidget"]["widget"][];
  loading: ReadonlySet<FactKind>;
  newCount: number;
  // The last finished run's new cards, to announce once; 0 while a run is going.
  announced: number;
  dropped: boolean;
  // Fetches one failed fact again; with no kind, everything that is still missing.
  retry: (kind?: FactKind) => void;
} {
  const placeId = place?.id ?? null;
  const [state, setState] = useState<State>(() => {
    const widgets = place ? about(initial, place.id) : {};
    const none = Object.keys(widgets).length === 0;
    return {
      ...emptyState(placeId, monthKey),
      widgets,
      loading: place && none ? expectedOf(place, monthKey) : NONE,
    };
  });
  // A new place or month is applied while rendering, so an old card is never drawn under it
  // (https://react.dev/learn/you-might-not-need-an-effect#adjusting-some-state-when-a-prop-changes).
  if (state.placeId !== placeId) {
    setState({
      ...emptyState(placeId, monthKey),
      loading: place ? expectedOf(place, monthKey) : NONE,
      returning: true,
    });
  } else if (state.monthKey !== monthKey) setState(withMonth(state, monthKey));

  const key = `${placeId} ${monthKey}`;
  const firstKey = useRef(key);
  const moved = useRef(false);
  const retryRef = useRef<(kind?: FactKind) => void>(() => {});
  const staleRef = useRef(onStale);
  const readRef = useRef(readTrip);
  useEffect(() => {
    staleRef.current = onStale;
    readRef.current = readTrip;
  });

  useEffect(() => {
    if (key !== firstKey.current) moved.current = true;
    if (!placeId) return;
    const controller = new AbortController();
    const { signal } = controller;
    const send: typeof fetch = (input, init) => fetch(input, { ...init, signal });
    // The saved facts came with the page; after a change they are read from the trip again.
    const jobs: Job[] = [{ reread: moved.current, changed: true }];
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

    async function ownRead(): Promise<WorkingTrip> {
      const response = await send(`/api/v1/trips/${encodeURIComponent(tripId)}`);
      if (!response.ok) throw new FactsError(response.status);
      return (await response.json()) as WorkingTrip;
    }

    // Takes the saved facts from the trip. When the trip has another place or month than the page,
    // the page is told, and nothing more is asked for this one.
    async function reread(job: Job): Promise<"same" | "stop"> {
      try {
        const trip = await (readRef.current?.(job.changed === true) ?? ownRead());
        if (signal.aborted) return "stop";
        if ((trip.place?.id ?? null) !== placeId || (trip.month_key ?? null) !== monthKey) {
          jobs.length = 0;
          change((current) => ({ ...current, loading: NONE }));
          staleRef.current?.(trip);
          return "stop";
        }
        const saved = Object.values(about(readBackAll(trip.facts), placeId!));
        // A card being retried, now or next, stays loading until its run answers.
        const waiting = [...queued(), job.kind];
        const settled = saved.map((card) => card.kind).filter((kind) => !waiting.includes(kind));
        change((current) => {
          // The first read after a new place brings back cards, not new ones.
          const next = current.returning
            ? { ...current, widgets: { ...current.widgets, ...byKind(saved) }, returning: false }
            : withCards(current, saved);
          return { ...next, loading: without(current.loading, ...settled) };
        });
        return "same";
      } catch {
        if (!signal.aborted) fail();
        return "stop";
      }
    }

    const pause = () => new Promise((resolve) => setTimeout(resolve, FACTS_WAIT_MS));

    async function run(job: Job): Promise<void> {
      change((current) => ({ ...current, dropped: false, arrived: 0, announced: 0 }));
      if (job.reread && (await reread(job)) === "stop") return;
      for (let waits = 0; waits <= MAX_WAITS; waits += 1) {
        try {
          let finished = false;
          let stale = false;
          // No card is taken before a start says which place and month the run is for.
          let started = false;
          for await (const event of streamFacts(tripId, job.kind, send)) {
            if (signal.aborted) return;
            // A run for another place or month than the page's: none of its cards are shown.
            if (
              event.type === "start" &&
              (event.place_id !== placeId || event.month_key !== monthKey)
            ) {
              stale = true;
              break;
            }
            started ||= event.type === "start";
            if (!started || event.place_id !== placeId) continue;
            const waiting = queued();
            change((current) => applied(current, event, job.kind === undefined, waiting));
            finished ||= event.type === "done";
          }
          if (!stale) {
            if (!finished && !signal.aborted) fail();
            return;
          }
          // The trip says which of the two is right. If it agrees with the page, ask again.
          if ((await reread(job)) === "stop") return;
          await pause();
          if (signal.aborted) return;
        } catch (error) {
          if (signal.aborted) return;
          if (!(error instanceof FactsError && error.status === 409)) return fail();
          await pause();
          if (signal.aborted || (await reread(job)) === "stop") return;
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
      jobs.push({ kind, reread: true });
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
    announced: state.announced,
    dropped: state.dropped,
    retry,
  };
}
