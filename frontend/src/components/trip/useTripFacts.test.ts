import { act, renderHook } from "@testing-library/react";

import type { FactWidget, TripPlace } from "@/lib/facts";
import { card, fakeFacts, LISBON, PORTO } from "@/lib/facts.testing";
import { readBackAll } from "@/lib/readBack";

import { FACTS_WAIT_MS, useTripFacts } from "./useTripFacts";

const TRIP = "AbCdEfGhIjKlMnOpQrStUv";

let server: ReturnType<typeof fakeFacts>;
// The page's reader, as the hook sees it: `onRead` stands for the page taking a read on.
const onRead = vi.fn();
let reads = 0;
const reader = {
  count: () => reads,
  readTrip: async () => {
    const number = ++reads;
    const response = await fetch(`/api/v1/trips/${TRIP}`);
    const trip = await response.json();
    onRead(trip);
    return { trip, number };
  },
};
beforeEach(() => {
  onRead.mockReset();
  reads = 0;
  vi.useFakeTimers();
  server = fakeFacts();
  vi.stubGlobal("fetch", server.fetch);
});
afterEach(() => {
  vi.useRealTimers();
  vi.unstubAllGlobals();
});

// Lets the hook's requests and stream reads run.
const settle = () => act(async () => void (await vi.advanceTimersByTimeAsync(0)));
const say = async (stream: number, ...events: object[]) => {
  server.streams[stream]!.send(...events);
  await settle();
};
const startOf = (place: TripPlace, monthKey: string | null, ...kinds: string[]) => ({
  type: "start",
  place_id: place.id,
  month_key: monthKey,
  kinds,
});
const start = (place: TripPlace, ...kinds: string[]) => startOf(place, "2027-05", ...kinds);
const fact = (widget: object, place: TripPlace = LISBON) => ({
  type: "fact",
  place_id: place.id,
  widget,
});
const done = (place: TripPlace = LISBON) => ({ type: "done", place_id: place.id });

type Props = { place: TripPlace | null; monthKey: string | null };
async function hook(
  initial: FactWidget[] = [],
  props: Props = { place: LISBON, monthKey: "2027-05" },
) {
  const view = renderHook(
    ({ place, monthKey }: Props) => useTripFacts(TRIP, place, initial, monthKey, reader),
    { initialProps: props },
  );
  await settle();
  return view;
}
const kinds = (widgets: { kind: string }[]) => widgets.map((widget) => widget.kind);

describe("useTripFacts", () => {
  it("asks for nothing without a place", async () => {
    await hook([], { place: null, monthKey: null });
    expect(server.fetch).not.toHaveBeenCalled();
  });

  it("shows the saved cards at once, then asks for what is missing", async () => {
    const { result } = await hook([card("money")]);
    expect(kinds(result.current.widgets)).toEqual(["money"]);
    expect(server.streams.map((s) => s.body)).toEqual([{ retry: null }]);
    expect(server.reads).toEqual([]);
    expect(result.current.newCount).toBe(0);
  });

  // Spec 6f: the loading cards hold their place from the start, not from the route's first event.
  it("expects every card at once for a place with none saved", async () => {
    const { result } = await hook();
    // Never the sea's (the place may be inland).
    expect([...result.current.loading].sort()).toEqual([
      "advice_card",
      "climate_chart",
      "daylight",
      "map",
      "money",
      "place_intro",
      "public_holidays",
      "time_difference",
    ]);
  });

  it("expects no dated card with no month, and no time difference in the UK", async () => {
    const noMonth = await hook([], { place: LISBON, monthKey: null });
    expect([...noMonth.result.current.loading].sort()).toEqual([
      "advice_card",
      "map",
      "money",
      "place_intro",
    ]);
    // The backend's rule (`is_uk`, sources/time_difference.py).
    const york = { ...LISBON, id: "Q42462", name: "York", country: "United Kingdom" };
    const uk = await hook([], { place: { ...york, country_code: "GB" }, monthKey: "2027-05" });
    expect(uk.result.current.loading.has("time_difference")).toBe(false);
    // GOV.UK's foreign travel advice does not cover the UK.
    expect(uk.result.current.loading.has("advice_card")).toBe(false);
    expect(uk.result.current.loading.has("daylight")).toBe(true);
  });

  it("expects nothing of a place with saved cards until the route says", async () => {
    const { result } = await hook([card("money")]);
    expect(result.current.loading.size).toBe(0);
  });

  it("takes each card as it arrives", async () => {
    const { result } = await hook();
    await say(0, start(LISBON, "money", "daylight"));
    expect([...result.current.loading].sort()).toEqual(["daylight", "money"]);
    await say(0, fact(card("money")));
    expect(kinds(result.current.widgets)).toEqual(["money"]);
    expect([...result.current.loading]).toEqual(["daylight"]);
    // The sea is never promised: it joins when it arrives.
    await say(0, fact(card("sea_conditions")));
    await say(0, { type: "absent", place_id: "Q597", kind: "daylight" }, done());
    expect(kinds(result.current.widgets)).toEqual(["sea_conditions", "money"]);
    expect(result.current.loading.size).toBe(0);
    expect(result.current.newCount).toBe(2);
    expect(result.current.dropped).toBe(false);
  });

  it("ignores an event for another place", async () => {
    const { result } = await hook();
    await say(0, start(PORTO, "money"), fact(card("money", PORTO), PORTO));
    expect(result.current.widgets).toEqual([]);
    // Lisbon's cards are still awaited.
    expect(result.current.loading.has("money")).toBe(true);
  });

  it("a new place drops the old cards at once, reads the trip and asks again", async () => {
    const view = await hook([card("money")]);
    server.state.trip = { place: PORTO, facts: [card("advice_card", PORTO)] };
    view.rerender({ place: PORTO, monthKey: "2027-05" });
    expect(view.result.current.widgets).toEqual([]);
    await settle();
    expect(server.reads).toEqual([`/api/v1/trips/${TRIP}`]);
    expect(kinds(view.result.current.widgets)).toEqual(["advice_card"]);
    // A late card from Lisbon's run never shows under Porto.
    await say(0, fact(card("daylight"))).catch(() => {});
    expect(kinds(view.result.current.widgets)).toEqual(["advice_card"]);
    expect(server.streams).toHaveLength(2);
  });

  // Jerusalem is one ID listed under Israel and under Palestine (owner, 24 Dec 2026).
  it("another listing of the same place drops the old cards and asks again", async () => {
    const israel = { ...LISBON, id: "Q1218", name: "Jerusalem", country: "Israel" };
    const palestine = { ...israel, country: "Palestine" };
    const saved = card("money", israel);
    const view = await hook([saved], { place: israel, monthKey: "2027-05" });
    expect(kinds(view.result.current.widgets)).toEqual(["money"]);

    server.state.trip = { place: palestine, facts: [saved, card("daylight", palestine)] };
    view.rerender({ place: palestine, monthKey: "2027-05" });
    expect(view.result.current.widgets).toEqual([]);
    await settle();
    expect(kinds(view.result.current.widgets)).toEqual(["daylight"]);
    expect(server.streams).toHaveLength(2);
  });

  it("takes no card of another listing from a run, and reads the trip", async () => {
    const israel = { ...LISBON, id: "Q1218", name: "Jerusalem", country: "Israel" };
    const palestine = { ...israel, country: "Palestine" };
    const view = await hook([], { place: israel, monthKey: "2027-05" });
    // Another tab has changed the listing: the run is about Jerusalem, Palestine.
    server.state.trip = { place: palestine, facts: [] };
    await say(0, start(israel, "money"), fact(card("money", palestine), palestine));
    expect(view.result.current.widgets).toEqual([]);
    expect(onRead).toHaveBeenCalledWith(expect.objectContaining({ place: palestine }));
  });

  it("a new month puts the dated cards back to loading and asks again", async () => {
    const view = await hook([card("money"), card("daylight"), card("sea_conditions")]);
    server.state.trip = { place: LISBON, month_key: "2027-06", facts: [card("money")] };
    view.rerender({ place: LISBON, monthKey: "2027-06" });
    expect(kinds(view.result.current.widgets)).toEqual(["money"]);
    // The sea card has no loading card.
    expect([...view.result.current.loading]).toEqual(["daylight"]);
    await settle();
    expect(server.streams).toHaveLength(2);
  });

  it("a cleared month takes the dated cards away", async () => {
    const view = await hook([card("money"), card("daylight")]);
    server.state.trip = { place: LISBON, month_key: null, facts: [card("money")] };
    view.rerender({ place: LISBON, monthKey: null });
    await settle();
    expect(kinds(view.result.current.widgets)).toEqual(["money"]);
    expect(view.result.current.loading.size).toBe(0);
  });

  it("changing May to June while May's cards arrive ends with June's", async () => {
    const may = card("daylight", LISBON, { day: "2027-05-15" });
    const june = card("daylight", LISBON, { day: "2027-06-15" });
    const view = await hook();
    await say(0, start(LISBON, "daylight", "climate_chart"));
    view.rerender({ place: LISBON, monthKey: "2027-06" });
    // May's run is still going on the server.
    server.refuse(409);
    server.state.trip = { place: LISBON, month_key: "2027-06", facts: [] };
    await settle();
    // May's card arrives late on the abandoned stream: it never shows under June.
    await say(0, fact(may)).catch(() => {});
    expect(view.result.current.widgets).toEqual([]);
    await act(async () => void (await vi.advanceTimersByTimeAsync(FACTS_WAIT_MS)));
    await say(1, startOf(LISBON, "2027-06", "daylight"), fact(june), done());
    expect(view.result.current.widgets).toEqual([june]);
  });

  it("a 409 waits, reads the trip again and posts again", async () => {
    server.refuse(409);
    server.state.trip = { place: LISBON, facts: [card("money")] };
    const { result } = await hook();
    expect(server.streams).toHaveLength(0);
    expect(server.reads).toHaveLength(0);
    await act(async () => void (await vi.advanceTimersByTimeAsync(FACTS_WAIT_MS)));
    expect(server.reads).toHaveLength(1);
    expect(server.streams).toHaveLength(1);
    expect(kinds(result.current.widgets)).toEqual(["money"]);
    expect(result.current.dropped).toBe(false);
  });

  it("a dropped stream keeps the finished cards and can be tried again", async () => {
    const { result } = await hook();
    await say(0, start(LISBON, "money", "daylight"), fact(card("money")));
    server.streams[0]!.drop();
    await settle();
    expect(kinds(result.current.widgets)).toEqual(["money"]);
    expect(result.current.loading.size).toBe(0);
    expect(result.current.dropped).toBe(true);
    server.state.trip = { place: LISBON, facts: [card("money")] };
    act(() => result.current.retry());
    await settle();
    expect(result.current.dropped).toBe(false);
    expect(server.streams.map((s) => s.body)).toEqual([{ retry: null }, { retry: null }]);
  });

  it("a stream that ends before it is done counts as dropped", async () => {
    const { result } = await hook();
    await say(0, start(LISBON, "money"));
    server.streams[0]!.close();
    await settle();
    expect(result.current.dropped).toBe(true);
    expect(result.current.loading.size).toBe(0);
  });

  it("a refused route (503) is a failure that can be tried again", async () => {
    server.refuse(503);
    const { result } = await hook();
    expect(result.current.dropped).toBe(true);
  });

  it("retries one fact, after the run that is going", async () => {
    const failed = card("money", LISBON, { state: "error", sources: [] });
    const { result } = await hook();
    await say(0, start(LISBON, "money", "daylight"), fact(failed));
    act(() => result.current.retry("money"));
    expect(result.current.loading.has("money")).toBe(true);
    expect(server.streams).toHaveLength(1);
    await say(0, fact(card("daylight")), done());
    server.streams[0]!.close();
    await settle();
    expect(server.streams.map((s) => s.body)).toEqual([{ retry: null }, { retry: "money" }]);
    await say(1, start(LISBON, "money"), fact(card("money")), done());
    expect(kinds(result.current.widgets).sort()).toEqual(["daylight", "money"]);
  });
});

// A card saved as Live, as the trip holds it.
const savedLive = card("money", LISBON, {
  sources: [{ status: "live", source: "Frankfurter", captured_at: "2026-12-22T09:00:00Z" }],
});
const statuses = (widgets: FactWidget[] | { sources: { status: string }[] }[]) =>
  widgets.flatMap((widget) => widget.sources.map((label) => label.status));

describe("useTripFacts, the trip has moved on", () => {
  const failed = card("daylight", LISBON, { state: "error", sources: [] });
  const moved = { place: LISBON, month_key: "2027-06", facts: [] };

  async function failedDaylight() {
    const view = await hook();
    await say(0, start(LISBON, "daylight"), fact(failed), done());
    server.streams[0]!.close();
    await settle();
    return view;
  }

  it("reads the trip before a retry, and takes on a month it missed", async () => {
    const view = await failedDaylight();
    server.state.trip = moved;
    act(() => view.result.current.retry("daylight"));
    await settle();
    expect(onRead).toHaveBeenCalledWith(expect.objectContaining({ month_key: "2027-06" }));
    // Nothing is asked for the old month.
    expect(server.streams).toHaveLength(1);
    view.rerender({ place: LISBON, monthKey: "2027-06" });
    await settle();
    expect(server.streams.map((s) => s.body)).toEqual([{ retry: null }, { retry: null }]);
  });

  it("takes on the place a second tab chose", async () => {
    const view = await failedDaylight();
    server.state.trip = { place: PORTO, month_key: "2027-05", facts: [card("money", PORTO)] };
    act(() => view.result.current.retry("daylight"));
    await settle();
    expect(onRead).toHaveBeenCalledWith(expect.objectContaining({ place: PORTO }));
    expect(server.streams).toHaveLength(1);
    expect(kinds(view.result.current.widgets)).not.toContain("money");
  });

  it("after a 409, takes on a new month instead of asking again", async () => {
    server.refuse(409);
    server.state.trip = moved;
    await hook();
    await act(async () => void (await vi.advanceTimersByTimeAsync(FACTS_WAIT_MS)));
    expect(onRead).toHaveBeenCalledWith(expect.objectContaining({ month_key: "2027-06" }));
    expect(server.streams).toHaveLength(0);
  });

  it("drops the cards of a run for another month", async () => {
    const view = await hook();
    server.state.trip = moved;
    await say(
      0,
      startOf(LISBON, "2027-06", "daylight"),
      fact(card("daylight", LISBON, { day: "2027-06-15" })),
    ).catch(() => {});
    await settle();
    expect(view.result.current.widgets).toEqual([]);
    expect(onRead).toHaveBeenCalledWith(expect.objectContaining({ month_key: "2027-06" }));
  });

  it("asks again after a stale run when the trip agrees with the page", async () => {
    const view = await hook();
    await say(0, startOf(LISBON, "2027-06", "daylight"), fact(card("daylight"))).catch(() => {});
    await act(async () => void (await vi.advanceTimersByTimeAsync(FACTS_WAIT_MS)));
    expect(view.result.current.widgets).toEqual([]);
    expect(server.streams).toHaveLength(2);
  });

  it("shows the saved card when a retry sends none, and never says it could not finish", async () => {
    const view = await failedDaylight();
    server.state.trip = { place: LISBON, facts: [card("daylight")] };
    act(() => view.result.current.retry("daylight"));
    await settle();
    await say(1, start(LISBON), done());
    // Read back from the trip, so the sample's Live shows as Cached (decision 0025).
    expect(view.result.current.widgets).toEqual(readBackAll([card("daylight")]));
    expect(view.result.current.dropped).toBe(false);
    expect(view.result.current.loading.size).toBe(0);
    expect(view.result.current.announced).toBe(1);
  });
});

describe("useTripFacts, the count to announce", () => {
  it("counts a run's own cards at done, the late sea card too", async () => {
    const view = await hook();
    await say(0, start(LISBON, "money"), fact(card("money")));
    expect(view.result.current.announced).toBe(0);
    await say(0, fact(card("sea_conditions")), done());
    expect(view.result.current.announced).toBe(2);
    server.streams[0]!.close();
    await settle();

    // Clearing the month announces nothing.
    server.state.trip = { place: LISBON, month_key: null, facts: [card("money")] };
    view.rerender({ place: LISBON, monthKey: null });
    await settle();
    await say(1, startOf(LISBON, null), done());
    expect(view.result.current.announced).toBe(0);
  });

  it("counts one after one retry", async () => {
    const view = await hook();
    const failed = card("money", LISBON, { state: "error", sources: [] });
    await say(0, start(LISBON, "money", "daylight"), fact(failed), fact(card("daylight")), done());
    server.streams[0]!.close();
    await settle();
    server.state.trip = { place: LISBON, facts: [card("daylight")] };
    act(() => view.result.current.retry("money"));
    await settle();
    expect(view.result.current.announced).toBe(0);
    await say(1, start(LISBON, "money"), fact(card("money")), done());
    expect(view.result.current.announced).toBe(1);
  });
});

// Decision 0025: a value saved as Live and read back later shows as Cached.
describe("useTripFacts, cards read back from the trip", () => {
  it("shows them as Cached after a 409", async () => {
    server.refuse(409);
    server.state.trip = { place: LISBON, facts: [savedLive] };
    const view = await hook();
    await act(async () => void (await vi.advanceTimersByTimeAsync(FACTS_WAIT_MS)));
    expect(statuses(view.result.current.widgets)).toEqual(["cached"]);
  });

  it("shows them as Cached after a new place", async () => {
    const view = await hook([], { place: PORTO, monthKey: "2027-05" });
    server.state.trip = { place: LISBON, facts: [savedLive] };
    view.rerender({ place: LISBON, monthKey: "2027-05" });
    await settle();
    expect(statuses(view.result.current.widgets)).toEqual(["cached"]);
  });
});

describe("useTripFacts, what counts as new after a place change", () => {
  it("does not count the cards read back with the place", async () => {
    const view = await hook([], { place: PORTO, monthKey: "2027-05" });
    server.state.trip = { place: LISBON, facts: [card("money")] };
    view.rerender({ place: LISBON, monthKey: "2027-05" });
    await settle();
    expect(kinds(view.result.current.widgets)).toEqual(["money"]);
    await say(1, start(LISBON), done());
    expect(view.result.current.newCount).toBe(0);
    expect(view.result.current.announced).toBe(0);
  });

  it("still counts the cards read back after a 409", async () => {
    const view = await hook([], { place: PORTO, monthKey: "2027-05" });
    server.refuse(409);
    server.state.trip = { place: LISBON, facts: [] };
    view.rerender({ place: LISBON, monthKey: "2027-05" });
    await settle();
    // The run that was going saves a card meanwhile.
    server.state.trip = { place: LISBON, facts: [card("money")] };
    await act(async () => void (await vi.advanceTimersByTimeAsync(FACTS_WAIT_MS)));
    expect(view.result.current.newCount).toBe(1);
  });
});

describe("useTripFacts, a start it can't use", () => {
  it("still tells a run for another month by a start naming an unknown kind", async () => {
    const view = await hook();
    server.state.trip = { place: LISBON, month_key: "2027-06", facts: [] };
    await say(
      0,
      startOf(LISBON, "2027-06", "daylight", "new_kind" as string),
      fact(card("daylight", LISBON, { day: "2027-06-15" })),
    ).catch(() => {});
    await settle();
    expect(view.result.current.widgets).toEqual([]);
    expect(onRead).toHaveBeenCalledWith(expect.objectContaining({ month_key: "2027-06" }));
  });

  it("takes no card before a valid start", async () => {
    const view = await hook();
    await say(
      0,
      { type: "start", place_id: LISBON.id, kinds: ["daylight"] },
      fact(card("daylight")),
      { type: "absent", place_id: LISBON.id, kind: "money" },
      done(),
    );
    server.streams[0]!.close();
    await settle();
    expect(view.result.current.widgets).toEqual([]);
    expect(view.result.current.dropped).toBe(true);
  });
});

// A run of another page may save cards between this page's read and its own run: the route then
// sends nothing for them, so the trip is read again once the run has finished without them.
describe("useTripFacts, a finished run that leaves expected cards out", () => {
  const EXPECTED = [
    "map",
    "place_intro",
    "climate_chart",
    "daylight",
    "time_difference",
    "public_holidays",
    "money",
    "advice_card",
  ] as const;
  const all = () => EXPECTED.map((kind) => card(kind));

  it("reads the trip and shows what was saved, announced once", async () => {
    const view = await hook();
    server.state.trip = { place: LISBON, facts: all() };
    await say(0, start(LISBON), done());
    expect(server.reads).toEqual([`/api/v1/trips/${TRIP}`]);
    expect(kinds(view.result.current.widgets).sort()).toEqual([...EXPECTED].sort());
    expect(view.result.current.loading.size).toBe(0);
    expect(view.result.current.dropped).toBe(false);
    // The map is a card like the others, but not counted as new.
    expect(view.result.current.announced).toBe(EXPECTED.length - 1);
  });

  it("reads once for the run, and starts nothing when there is nothing to find", async () => {
    await hook([card("money")]);
    await say(0, start(LISBON), done());
    await act(async () => void (await vi.advanceTimersByTimeAsync(FACTS_WAIT_MS * 3)));
    expect(server.reads).toHaveLength(1);
    expect(server.streams).toHaveLength(1);
  });

  it("does not read for a missing sea card alone", async () => {
    await hook(all());
    await say(0, start(LISBON), done());
    expect(server.reads).toEqual([]);
  });

  it("does not read when the run answered for every card, one as not for this place", async () => {
    await hook();
    const [first, ...rest] = EXPECTED;
    await say(
      0,
      start(LISBON, ...EXPECTED),
      { type: "absent", place_id: "Q597", kind: first },
      ...rest.map((kind) => fact(card(kind))),
      done(),
    );
    expect(server.reads).toEqual([]);
  });
});

// A failed card is not an answer: another run may have saved a good one that the route then has no
// reason to send.
describe("useTripFacts, a failed card another run has since fixed", () => {
  const OTHERS = [
    "map",
    "place_intro",
    "climate_chart",
    "daylight",
    "time_difference",
    "public_holidays",
    "advice_card",
  ] as const;
  const failed = () => card("money", LISBON, { state: "error", sources: [] });
  const withMoney = (money: FactWidget) => [...OTHERS.map((kind) => card(kind)), money];
  const moneyOf = (widgets: { kind: string }[]) =>
    widgets.find((widget) => widget.kind === "money") as { state: string } | undefined;
  const nothingMore = () =>
    act(async () => void (await vi.advanceTimersByTimeAsync(FACTS_WAIT_MS * 3)));

  async function retriedMoney() {
    const view = await hook(OTHERS.map((kind) => card(kind)));
    await say(0, start(LISBON, "money"), fact(failed()), done());
    server.streams[0]!.close();
    await settle();
    expect(server.reads).toEqual([]);
    return view;
  }

  it("takes the good card on Try again, though the route sends nothing", async () => {
    const view = await retriedMoney();
    server.state.trip = { place: LISBON, facts: withMoney(card("money")) };
    act(() => view.result.current.retry("money"));
    await settle();
    await say(1, start(LISBON), done());
    expect(moneyOf(view.result.current.widgets)?.state).toBe("filled");
    expect(view.result.current.dropped).toBe(false);
    expect(view.result.current.loading.size).toBe(0);
  });

  it("takes the good card when the page opened with the failed one", async () => {
    const view = await hook(withMoney(failed()));
    server.state.trip = { place: LISBON, facts: withMoney(card("money")) };
    await say(0, start(LISBON), done());
    expect(server.reads).toHaveLength(1);
    expect(moneyOf(view.result.current.widgets)?.state).toBe("filled");
    expect(view.result.current.dropped).toBe(false);
  });

  it("shows a card that is still failed once, reading no more than the run needs", async () => {
    const view = await retriedMoney();
    server.state.trip = { place: LISBON, facts: withMoney(failed()) };
    act(() => view.result.current.retry("money"));
    await settle();
    await say(1, start(LISBON), done());
    await nothingMore();
    expect(view.result.current.widgets.filter((w) => w.kind === "money")).toHaveLength(1);
    expect(moneyOf(view.result.current.widgets)?.state).toBe("error");
    expect(view.result.current.loading.size).toBe(0);
    expect(view.result.current.dropped).toBe(false);
    // One read before the retry, one for its run that sent nothing.
    expect(server.reads).toHaveLength(2);
    expect(server.streams).toHaveLength(2);
  });

  it("does not read after a run that sends the failed card again", async () => {
    const view = await retriedMoney();
    server.state.trip = { place: LISBON, facts: withMoney(failed()) };
    act(() => view.result.current.retry("money"));
    await settle();
    await say(1, start(LISBON, "money"), fact(failed()), done());
    await nothingMore();
    expect(moneyOf(view.result.current.widgets)?.state).toBe("error");
    expect(server.reads).toHaveLength(1);
    expect(server.streams).toHaveLength(2);
  });
});

describe("useTripFacts, reads that answer out of order", () => {
  it("leaves a newer read's card when an older read is taken after it", async () => {
    const view = await hook([card("money")]);
    const failed = card("money", LISBON, { state: "error", sources: [] });
    const trip = (money: FactWidget) =>
      ({ place: LISBON, month_key: "2027-05", facts: [money] }) as never;
    act(() => view.result.current.take(trip(card("money")), 5));
    act(() => view.result.current.take(trip(failed), 4));
    expect((view.result.current.widgets[0] as { state: string }).state).toBe("filled");
  });
});
