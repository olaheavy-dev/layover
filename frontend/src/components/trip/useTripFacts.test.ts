import { act, renderHook } from "@testing-library/react";

import type { FactWidget, TripPlace } from "@/lib/facts";
import { card, fakeFacts, LISBON, PORTO } from "@/lib/facts.testing";

import { FACTS_WAIT_MS, useTripFacts } from "./useTripFacts";

const TRIP = "AbCdEfGhIjKlMnOpQrStUv";

let server: ReturnType<typeof fakeFacts>;
beforeEach(() => {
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
const start = (place: TripPlace, ...kinds: string[]) => ({
  type: "start",
  place_id: place.id,
  kinds,
});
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
    ({ place, monthKey }: Props) => useTripFacts(TRIP, place, initial, monthKey),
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
    expect(result.current.loading.size).toBe(0);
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

  it("a new month puts the dated cards back to loading and asks again", async () => {
    const view = await hook([card("money"), card("daylight"), card("sea_conditions")]);
    server.state.trip = { place: LISBON, facts: [card("money")] };
    view.rerender({ place: LISBON, monthKey: "2027-06" });
    expect(kinds(view.result.current.widgets)).toEqual(["money"]);
    // The sea card has no loading card.
    expect([...view.result.current.loading]).toEqual(["daylight"]);
    await settle();
    expect(server.streams).toHaveLength(2);
  });

  it("a cleared month takes the dated cards away", async () => {
    const view = await hook([card("money"), card("daylight")]);
    server.state.trip = { place: LISBON, facts: [card("money")] };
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
    server.state.trip = { place: LISBON, facts: [] };
    await settle();
    // May's card arrives late on the abandoned stream: it never shows under June.
    await say(0, fact(may)).catch(() => {});
    expect(view.result.current.widgets).toEqual([]);
    await act(async () => void (await vi.advanceTimersByTimeAsync(FACTS_WAIT_MS)));
    await say(1, start(LISBON, "daylight"), fact(june), done());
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
