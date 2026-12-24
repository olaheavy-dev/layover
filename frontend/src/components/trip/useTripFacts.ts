"use client";

import { useCallback, useEffect, useMemo, useRef, useState } from "react";

import type { components } from "@/lib/api/schema";
import {
  DATED_KINDS,
  FACT_KINDS,
  FactsError,
  isAbout,
  isFact,
  listingOf,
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
  // The place shown, as `listingOf` writes it.
  listing: string | null;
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
function about(
  widgets: readonly components["schemas"]["SampleWidget"]["widget"][],
  place: TripPlace,
) {
  return Object.fromEntries(
    widgets
      .filter(isFact)
      .filter((widget) => isAbout(widget, place))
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

function emptyState(listing: string | null, monthKey: string | null): State {
  return {
    listing,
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

// The page's reads of the saved trip (`useSavedTrip`): one read, and how many have been asked for.
export type Reader = {
  readTrip: (afterChange: boolean) => Promise<{ trip: WorkingTrip; number: number }>;
  count: () => number;
};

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
  // The page's one reader of the saved trip. The page takes on the whole of what it reads, so a
  // place or month the trip has moved to (a change missed, or made in another tab) comes back here
  // as `place` and `monthKey`.
  reader: Reader,
): {
  widgets: components["schemas"]["SampleWidget"]["widget"][];
  loading: ReadonlySet<FactKind>;
  newCount: number;
  // The last finished run's new cards, to announce once; 0 while a run is going.
  announced: number;
  dropped: boolean;
  // Fetches one failed fact again; with no kind, everything that is still missing.
  retry: (kind?: FactKind) => void;
  // Takes the saved cards of a read the page made.
  take: (trip: WorkingTrip, number: number) => void;
} {
  const placeId = place?.id ?? null;
  const listing = place ? listingOf(place) : null;
  const [state, setState] = useState<State>(() => {
    const widgets = place ? about(initial, place) : {};
    const none = Object.keys(widgets).length === 0;
    return {
      ...emptyState(listing, monthKey),
      widgets,
      loading: place && none ? expectedOf(place, monthKey) : NONE,
    };
  });
  // A new place or month is applied while rendering, so an old card is never drawn under it
  // (https://react.dev/learn/you-might-not-need-an-effect#adjusting-some-state-when-a-prop-changes).
  if (state.listing !== listing) {
    setState({
      ...emptyState(listing, monthKey),
      loading: place ? expectedOf(place, monthKey) : NONE,
      returning: true,
    });
  } else if (state.monthKey !== monthKey) setState(withMonth(state, monthKey));

  const key = `${listing} ${monthKey}`;
  const firstKey = useRef(key);
  const moved = useRef(false);
  const retryRef = useRef<(kind?: FactKind) => void>(() => {});
  const takeRef = useRef<(trip: WorkingTrip, number: number) => void>(() => {});
  const readerRef = useRef(reader);
  const placeRef = useRef(place);
  const heldRef = useRef(state.widgets);
  useEffect(() => {
    readerRef.current = reader;
    placeRef.current = place;
    heldRef.current = state.widgets;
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
    // The kinds with a good card, or none to have. A failed card is not one: another run may have
    // fixed it since. `answered` are the kinds the run going has sent, failed or not. `streamed`
    // is how many reads had been asked for when the stream brought each card: a read asked for
    // before that holds an older one.
    const have = new Set(
      Object.values(heldRef.current)
        .filter((card) => card.state !== "error")
        .map((card) => card.kind),
    );
    const answered = new Set<FactKind>();
    const streamed = new Map<FactKind, number>();
    let lastTaken = 0;
    // The retry that is being asked, and whether a run's events are coming in.
    let asking: FactKind | undefined;
    let streaming = false;

    const change = (next: (current: State) => State) =>
      setState((current) =>
        current.listing === listing && current.monthKey === monthKey ? next(current) : current,
      );
    const queued = () => jobs.flatMap((job) => (job.kind ? [job.kind] : []));
    const fail = () => {
      jobs.length = 0;
      change((current) => ({ ...current, loading: NONE, dropped: true }));
    };

    const elsewhere = (trip: WorkingTrip) =>
      (trip.place ? listingOf(trip.place) : null) !== listing ||
      (trip.month_key ?? null) !== monthKey;

    // Puts a read's saved cards in, when it is about this place and month and no older than the
    // last one taken.
    function take(trip: WorkingTrip, number: number) {
      if (signal.aborted || number < lastTaken || elsewhere(trip)) return;
      lastTaken = number;
      // A card being retried, now or next, stays loading until its run answers.
      const waiting = [...queued(), asking];
      const saved = Object.values(about(readBackAll(trip.facts ?? []), placeRef.current!)).filter(
        (card) => !waiting.includes(card.kind) && !((streamed.get(card.kind) ?? -1) >= number),
      );
      const coming = streaming;
      const running = busy;
      if (!coming) {
        for (const card of saved) if (card.state !== "error") have.add(card.kind);
      }
      change((current) => {
        // While a run's events are coming in, a card still loading is left to the run.
        const cards = coming ? saved.filter((card) => !current.loading.has(card.kind)) : saved;
        const loading = without(current.loading, ...cards.map((card) => card.kind));
        // The first read after a new place brings back cards, not new ones.
        if (current.returning) {
          const widgets = { ...current.widgets, ...byKind(cards) };
          return { ...current, widgets, loading, returning: false };
        }
        if (running) return { ...withCards(current, cards), loading };
        // Outside a run, what the read brought is announced on its own.
        const next = withCards({ ...current, arrived: 0 }, cards);
        return { ...next, loading, announced: next.arrived || current.announced };
      });
    }

    // Reads the trip and takes its saved facts. When the trip has another place or month than the
    // page, nothing more is asked for this one.
    async function reread(job: Job): Promise<"same" | "stop"> {
      try {
        const { trip, number } = await readerRef.current.readTrip(job.changed === true);
        if (signal.aborted) return "stop";
        if (elsewhere(trip)) {
          jobs.length = 0;
          change((current) => ({ ...current, loading: NONE }));
          return "stop";
        }
        take(trip, number);
        return "same";
      } catch {
        if (!signal.aborted) fail();
        return "stop";
      }
    }

    const pause = () => new Promise((resolve) => setTimeout(resolve, FACTS_WAIT_MS));

    async function run(job: Job): Promise<void> {
      change((current) => ({ ...current, dropped: false, arrived: 0, announced: 0 }));
      asking = job.kind;
      answered.clear();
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
            // A card of another listing: the place changed elsewhere. As a stale run, read the
            // trip again.
            if (event.type === "fact" && !isAbout(event.widget, placeRef.current!)) {
              stale = true;
              break;
            }
            streaming = true;
            if (event.type === "fact" && isFact(event.widget)) {
              answered.add(event.widget.kind);
              if (event.widget.state === "error") have.delete(event.widget.kind);
              else have.add(event.widget.kind);
              streamed.set(event.widget.kind, readerRef.current.count());
            } else if (event.type === "absent") have.add(event.kind);
            else if (event.type === "done") {
              finished = true;
              streaming = false;
              asking = undefined;
              // The route sends nothing for a card another run has already saved: when one that
              // can be expected is missing or failed, the trip is read, once for this run. A
              // "Try again" run was asked for its one card only.
              const expected = job.kind ? [job.kind] : [...expectedOf(placeRef.current!, monthKey)];
              const missing = expected.filter(
                (k) => !have.has(k) && !answered.has(k) && !queued().includes(k),
              );
              if (missing.length > 0 && (await reread(job)) === "stop") return;
            }
            const waiting = queued();
            change((current) => applied(current, event, job.kind === undefined, waiting));
          }
          streaming = false;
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

    takeRef.current = take;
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
  }, [tripId, placeId, listing, monthKey, key]);

  const widgets = useMemo(
    () =>
      FACT_KINDS.flatMap((kind) => {
        const widget = state.widgets[kind];
        return widget && !state.loading.has(kind) ? [widget] : [];
      }),
    [state.widgets, state.loading],
  );
  const retry = useCallback((kind?: FactKind) => retryRef.current(kind), []);
  const take = useCallback(
    (trip: WorkingTrip, number: number) => takeRef.current(trip, number),
    [],
  );
  return {
    widgets,
    loading: state.loading,
    newCount: state.fresh.size,
    announced: state.announced,
    dropped: state.dropped,
    retry,
    take,
  };
}
