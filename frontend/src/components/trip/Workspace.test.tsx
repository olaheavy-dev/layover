import { act, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { useContext } from "react";

import { SectionReportContext } from "@/components/map/follow";

import { fakeFetch, sampleRun } from "@/lib/chat/testing";
import type { TripPlace } from "@/lib/facts";
import { FACTS_WAIT_MS } from "./useTripFacts";
import { card, fakeFacts, LISBON, PORTO } from "@/lib/facts.testing";

import { Workspace } from "./Workspace";

// The map needs WebGL, which jsdom has not; its own tests are in TripMap.test.tsx.
vi.mock("@/components/map/TripMap", () => ({
  TripMap: ({
    padding,
    frame,
    onPan,
    placesLabel,
  }: {
    padding: { left?: number; bottom?: number };
    frame?: { pins: { name: string }[] } | null;
    onPan?: () => void;
    placesLabel?: string;
  }) => (
    <div
      data-testid="trip-map"
      data-places-label={placesLabel}
      data-padding-left={padding.left ?? 0}
      data-padding-bottom={padding.bottom ?? 0}
      data-frame={(frame?.pins ?? []).map((pin) => pin.name).join("|")}
    >
      <button type="button" onClick={onPan}>
        pan the map
      </button>
    </div>
  ),
}));

function stubWide(matches: boolean) {
  vi.stubGlobal(
    "matchMedia",
    vi.fn((query: string) => ({
      matches,
      media: query,
      addEventListener: vi.fn(),
      removeEventListener: vi.fn(),
    })),
  );
}
afterEach(() => {
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});

const trip = { place_widgets: [] } as never;
function renderWorkspace(readyCount = 0, sample = false) {
  return render(
    <Workspace
      name="Lisbon, May"
      sample={sample}
      mapTrip={trip}
      readyCount={readyCount}
      initialView="trip"
      canvas={<section aria-label="Your trip">canvas here</section>}
    />,
  );
}

// Positions for the panel (left, right) and the map frame (0 to 1000), which jsdom cannot lay out.
function mockBoxes(panelLeft: number, panelRight: number) {
  vi.spyOn(Element.prototype, "getBoundingClientRect").mockImplementation(function (this: Element) {
    const box = (left: number, right: number) =>
      ({ left, right, top: 0, bottom: 0, width: right - left, height: 0 }) as DOMRect;
    return this.hasAttribute("data-panel-body")
      ? box(panelLeft, panelRight)
      : this.hasAttribute("data-map-frame")
        ? box(0, 1000)
        : box(0, 0);
  });
}

describe("Workspace", () => {
  it("names the sample map's failure list after the sample trip, and a working trip's after the visitor", () => {
    const { unmount } = renderWorkspace(0, true);
    expect(screen.getByTestId("trip-map")).toHaveAttribute(
      "data-places-label",
      "Places in the sample trip",
    );
    unmount();
    renderWorkspace(0, false);
    expect(screen.getByTestId("trip-map")).not.toHaveAttribute("data-places-label");
  });

  it("renders the panel over the map", () => {
    renderWorkspace(8, true);
    expect(screen.getByTestId("trip-map")).toBeInTheDocument();
    expect(screen.getByText("canvas here")).toBeInTheDocument();
    // The name is drawn twice: in the phone header and as the panel's title.
    expect(screen.getAllByText("Lisbon, May", { selector: "p" })).toHaveLength(2);
    // One label for the phone header, one for the map controls; CSS shows exactly one per width.
    expect(screen.getAllByText("Sample trip")).toHaveLength(2);
    expect(screen.getByRole("log", { name: "Conversation with Layover" })).toBeInTheDocument();
  });

  it("a trip with no facts shows no ready badge", () => {
    renderWorkspace(0);
    expect(screen.getByRole("tab", { name: "Trip" })).toBeInTheDocument();
    expect(screen.queryByText(/ready/)).not.toBeInTheDocument();
  });

  it("a trip with facts shows how many are ready on the Trip tab", () => {
    renderWorkspace(8);
    expect(screen.getByRole("tab", { name: "Trip 8 ready" })).toBeInTheDocument();
  });

  it("renders both headers and switches them with CSS, so no width flashes the other's header", () => {
    renderWorkspace();
    // The phone header is display:none from 1280 px; the studio header is display:none below it.
    const banners = screen.getAllByRole("banner");
    expect(banners).toHaveLength(2);
    expect(banners.some((b) => b.classList.contains("trip:hidden"))).toBe(true);
    const studio = screen.getByRole("link", { name: "Plan" });
    expect(studio.closest("div.hidden")).toHaveClass("trip:contents");
  });

  it("keeps one h1 at every width, the same element, with the phone header's name only drawn", () => {
    renderWorkspace();
    expect(screen.getAllByRole("heading", { level: 1 })).toHaveLength(1);
    const h1 = screen.getByRole("heading", { level: 1 });
    expect(h1).toHaveTextContent("Lisbon, May");
    expect(h1).toHaveClass("sr-only");
    // The visible name in the phone header is hidden from assistive technology: no double reading.
    expect(document.querySelector("[data-trip-name]")).toHaveAttribute("aria-hidden", "true");
  });

  it("has Share trip once below 1280 px, and How it works only from it", () => {
    stubWide(false);
    renderWorkspace();
    expect(screen.getAllByRole("button", { name: "Share trip" })).toHaveLength(1);
    expect(screen.queryByRole("link", { name: "How it works" })).not.toBeInTheDocument();
  });

  it("from 1280 px the map controls carry How it works and the sample label", () => {
    stubWide(true);
    renderWorkspace(8, true);
    expect(screen.getByRole("link", { name: "How it works" })).toBeInTheDocument();
    expect(screen.getAllByText("Sample trip")).toHaveLength(2);
  });

  it("keeps the sample label outside the tab panels, so the Chat tab shows it too", () => {
    renderWorkspace(8, true);
    fireEvent.click(screen.getByRole("tab", { name: "Chat" }));
    const header = document.querySelector("div[data-sample-label]")!;
    expect(header).toHaveTextContent("Sample trip");
    expect(header.closest("#panel-trip")).toBeNull();
    expect(header.closest("#panel-chat")).toBeNull();
    // The map's copy is in the Trip panel, which the Chat tab hides, and is for 1280 px and wider.
    const mapLabel = document.querySelector("#panel-trip [data-sample-label]")!;
    expect(mapLabel).toHaveClass("hidden", "trip:contents");
  });

  it("has no sample label for a working trip", () => {
    renderWorkspace(0, false);
    expect(screen.queryByText("Sample trip")).not.toBeInTheDocument();
  });

  it("main is a real box, not display: contents, which WebKit drops as a landmark", () => {
    renderWorkspace();
    const main = screen.getByRole("main");
    expect(main).not.toHaveClass("trip:contents");
    expect(main).toHaveClass("trip:col-span-2", "trip:grid-cols-subgrid");
  });

  it("keeps the map clear of the panel while it is open, and uses the whole map when it is closed", () => {
    stubWide(true);
    mockBoxes(14, 430);
    renderWorkspace();
    // Working: panel right edge 430 (14 inset + 416 wide) + the 14 px left inset = 444 px.
    expect(screen.getByTestId("trip-map")).toHaveAttribute("data-padding-left", "444");
    fireEvent.click(screen.getByRole("button", { name: "Hide trip details" }));
    expect(screen.getByTestId("trip-map")).toHaveAttribute("data-padding-left", "0");
    fireEvent.click(screen.getByRole("button", { name: "Open your trip" }));
    expect(screen.getByTestId("trip-map")).toHaveAttribute("data-padding-left", "444");
  });

  it("measures the panel's clearance, so larger default text still keeps the pins clear", () => {
    stubWide(true);
    // Larger text makes the 26rem panel 520 px wide, with the same 14 px inset.
    mockBoxes(14, 534);
    renderWorkspace();
    // Working: panel right edge 534 + the 14 px inset on its left (14) = 548 px.
    expect(screen.getByTestId("trip-map")).toHaveAttribute("data-padding-left", "548");
  });

  it("puts the panel before the map's controls in the page's order, so the keyboard meets it first", () => {
    stubWide(true);
    renderWorkspace(8, true);
    const close = screen.getByRole("button", { name: "Hide trip details" });
    const how = screen.getByRole("link", { name: "How it works" });
    expect(close.compareDocumentPosition(how) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
  });

  it("opens on the view the page asks for", () => {
    renderWorkspace();
    expect(screen.getByRole("tab", { name: "Trip" })).toHaveAttribute("aria-selected", "true");
  });

  describe("the panel's brief", () => {
    // The brief widget each sample run shows (schemas/samples/chat).
    const briefOf = (run: string) =>
      (
        sampleRun(run).find(
          (event) =>
            event.type === "ACTIVITY_SNAPSHOT" &&
            (event as unknown as { activityType: string }).activityType === "brief_summary",
        ) as unknown as { content: never }
      ).content;

    function renderWorking(replies: Parameters<typeof fakeFetch>[0]) {
      const fake = fakeFetch(replies);
      render(
        <Workspace
          name="A new trip"
          sample={false}
          mapTrip={trip}
          readyCount={0}
          initialView="chat"
          initialBrief={briefOf("brief-first-message")}
          chat={{ tripId: "AbCdEfGhIjKlMnOpQrStUv", fetch: fake.fetch }}
        />,
      );
      return fake;
    }
    const panel = () => screen.getByRole("region", { name: "Your trip" });

    it("shows the brief the trip was opened with", () => {
      renderWorking([]);
      expect(within(panel()).getByText("Waiting for your OK")).toBeInTheDocument();
    });

    it("follows the chat: a brief confirmed in the chat is confirmed in the panel", async () => {
      renderWorking([{ events: sampleRun("brief-confirmed") }]);
      fireEvent.change(screen.getByLabelText("Message to Layover"), {
        target: { value: "Confirm" },
      });
      await act(async () => {
        fireEvent.click(screen.getByRole("button", { name: "Send" }));
      });
      expect(await within(panel()).findByText("Confirmed by you")).toBeInTheDocument();
      expect(within(panel()).queryByText("Waiting for your OK")).not.toBeInTheDocument();
    });

    it("its buttons do nothing the chat's do not: they are off in the panel", () => {
      renderWorking([]);
      for (const button of within(panel()).getAllByRole("button")) expect(button).toBeDisabled();
    });

    it("shows the empty panel for a trip with no brief yet", () => {
      render(
        <Workspace
          name="A new trip"
          sample={false}
          mapTrip={trip}
          readyCount={0}
          initialView="chat"
          initialBrief={null}
          chat={{ tripId: "AbCdEfGhIjKlMnOpQrStUv" }}
        />,
      );
      expect(
        within(panel()).getByText(/Your plan, prices and place facts appear here/),
      ).toBeInTheDocument();
    });
  });
});

describe("Workspace: the phone sheet", () => {
  const sheetFrame = () => document.querySelector("[data-sheet-frame]")!;

  it("starts the sheet at half and tells the frame, so the map's credit can sit above it", () => {
    stubWide(false);
    renderWorkspace(8);
    expect(sheetFrame()).toHaveAttribute("data-sheet", "half");
  });

  it("peek shows the trip and its ready facts; Open your trip opens it to half", () => {
    stubWide(false);
    renderWorkspace(8);
    fireEvent.click(screen.getByRole("button", { name: "Show less" }));
    expect(sheetFrame()).toHaveAttribute("data-sheet", "peek");
    expect(screen.getByText("8 facts ready · Tap to view details")).toBeInTheDocument();
    fireEvent.click(screen.getAllByRole("button", { name: "Open your trip" }).at(-1)!);
    expect(sheetFrame()).toHaveAttribute("data-sheet", "half");
  });

  it("the peek bar of a trip with no facts names only the trip", () => {
    stubWide(false);
    renderWorkspace(0);
    fireEvent.click(screen.getByRole("button", { name: "Show less" }));
    expect(screen.queryByText(/facts? ready/)).not.toBeInTheDocument();
  });

  it("keeps the map clear of the sheet on a phone, by the sheet's measured height", () => {
    vi.useFakeTimers();
    try {
      stubWide(false);
      vi.spyOn(Element.prototype, "getBoundingClientRect").mockImplementation(function (
        this: Element,
      ) {
        const height = this.hasAttribute("data-panel-body") ? 380 : 0;
        return { left: 0, right: 0, top: 0, bottom: height, width: 0, height } as DOMRect;
      });
      renderWorkspace(8);
      act(() => void vi.advanceTimersByTime(400));
      expect(screen.getByTestId("trip-map")).toHaveAttribute("data-padding-bottom", "380");
      expect(screen.getByTestId("trip-map")).toHaveAttribute("data-padding-left", "0");
    } finally {
      vi.useRealTimers();
    }
  });
});

describe("Workspace: the map follows the panel", () => {
  const map = {
    place_widgets: [
      {
        kind: "map",
        state: "filled",
        sources: [],
        centre: { name: "Lisbon centre", lat: 38.708, lon: -9.139 },
        hotel: { name: "Sample Hotel Alfama", lat: 38.71177, lon: -9.12838 },
      },
    ],
  } as never;

  // Stands in for the panel's index: it reports sections the way Canvas does.
  function Reporter() {
    const report = useContext(SectionReportContext);
    return (
      <>
        <button onClick={() => report?.("stay", "scroll")}>scroll to stay</button>
        <button onClick={() => report?.("place", "select")}>pick place</button>
        <button onClick={() => report?.("stay", "scroll")}>scroll to stay again</button>
      </>
    );
  }
  function renderFollowing() {
    return render(
      <Workspace
        name="Lisbon, May"
        sample
        mapTrip={map}
        readyCount={8}
        initialView="trip"
        canvas={<Reporter />}
      />,
    );
  }
  const framed = () => screen.getByTestId("trip-map").getAttribute("data-frame");

  it("frames every pin until the traveller reads a section", () => {
    renderFollowing();
    expect(framed()).toBe("");
  });

  it("follows the section the traveller scrolls to", () => {
    renderFollowing();
    fireEvent.click(screen.getByRole("button", { name: "scroll to stay" }));
    expect(framed()).toBe("Sample Hotel Alfama");
  });

  it("a pan by hand pauses following until the next pick", () => {
    renderFollowing();
    fireEvent.click(screen.getByRole("button", { name: "pan the map" }));
    fireEvent.click(screen.getByRole("button", { name: "scroll to stay" }));
    expect(framed()).toBe("");
    fireEvent.click(screen.getByRole("button", { name: "pick place" }));
    expect(framed()).toBe("Lisbon centre");
    fireEvent.click(screen.getByRole("button", { name: "scroll to stay again" }));
    expect(framed()).toBe("Sample Hotel Alfama");
  });
});

describe("Workspace: Add to trip", () => {
  const TRIP_ID = "AbCdEfGhIjKlMnOpQrStUv";
  const daylight = {
    kind: "daylight",
    about: { id: LISBON.id, country: LISBON.country },
    state: "filled",
    place: "Lisbon",
    day: "2027-05-15",
    dates_set: false,
    sunrise: "06:20:00",
    sunset: "20:40:00",
    day_length_minutes: 860,
    sources: [{ status: "cached", source: "astral (Python library)" }],
  } as never;

  function renderPinned(
    place: TripPlace | undefined,
    pinned = [{ message_seq: 2, widget_index: 0, widget: daylight }],
  ) {
    render(
      <Workspace
        name="Lisbon, May"
        sample={false}
        mapTrip={trip}
        readyCount={0}
        initialPlace={place}
        initialView="chat"
        initialPinned={pinned}
        chat={{
          tripId: TRIP_ID,
          initialMessages: [
            {
              id: "saved-2",
              role: "layover",
              seq: 2,
              parts: [{ type: "widget", id: "saved-2-0", widget: daylight }],
            },
          ],
        }}
      />,
    );
  }

  it("with no place chosen, the chat offers nothing", () => {
    renderPinned(undefined);
    expect(screen.queryByText("Already in your trip")).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "View" })).not.toBeInTheDocument();
  });

  it("View on a phone opens the Trip tab and focuses the pinned card", () => {
    stubWide(false);
    renderPinned(LISBON);
    expect(screen.getByRole("tab", { name: "Chat" })).toHaveAttribute("aria-selected", "true");
    fireEvent.click(screen.getByRole("button", { name: "View" }));
    expect(screen.getByRole("tab", { name: "Trip" })).toHaveAttribute("aria-selected", "true");
    expect(document.getElementById("pinned-2-0")).toHaveFocus();
  });

  it("View on a wide screen focuses the pinned card in the panel, opening the panel if hidden", () => {
    stubWide(true);
    renderPinned(LISBON);
    fireEvent.click(screen.getByRole("button", { name: "Hide trip details" }));
    fireEvent.click(screen.getByRole("button", { name: "View" }));
    expect(screen.getByRole("button", { name: "Hide trip details" })).toBeInTheDocument();
    expect(document.getElementById("pinned-2-0")).toHaveFocus();
  });

  it("a card added from the chat shows in the panel at once, and View focuses it", async () => {
    stubWide(true);
    const pin = {
      message_seq: 2,
      widget_index: 0,
      kind: "daylight",
      pinned_at: "2026-12-15T09:00:00Z",
    };
    const facts = fakeFacts();
    const send = vi.fn(async (url: string, init?: RequestInit) =>
      url.endsWith("/pinned")
        ? new Response(JSON.stringify([{ ...pin, place_id: LISBON.id }]), { status: 200 })
        : facts.fetch(url, init),
    );
    vi.stubGlobal("fetch", send);
    renderPinned(LISBON, []);
    const panel = screen.getByRole("region", { name: "Your trip" });
    expect(
      within(panel).queryByRole("heading", { name: "Added from the chat" }),
    ).not.toBeInTheDocument();
    await act(async () => {
      fireEvent.click(screen.getByRole("button", { name: "Add to trip" }));
    });
    expect(send).toHaveBeenCalledWith(`/api/v1/trips/${TRIP_ID}/pinned`, expect.anything());
    expect(within(panel).getByRole("heading", { name: "Added from the chat" })).toBeInTheDocument();
    expect(document.getElementById("pinned-2-0")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "View" }));
    expect(document.getElementById("pinned-2-0")).toHaveFocus();
  });
});

// Step 3: the panel of a working trip with a place (spec 6f).
describe("Workspace: a trip's place", () => {
  const TRIP_ID = "AbCdEfGhIjKlMnOpQrStUv";
  let server: ReturnType<typeof fakeFacts>;
  beforeEach(() => {
    server = fakeFacts();
    vi.stubGlobal("fetch", server.fetch);
  });

  const brief = (when: string | null) =>
    ({
      kind: "brief_summary",
      state: "filled",
      brief_state: "confirmed",
      sources: [],
      when,
    }) as never;

  function renderPlace({
    place = LISBON,
    facts = [] as never[],
    monthKey = "2027-05" as string | null,
    when = "May 2027" as string | null,
    passedKey = null as string | null,
    replies = [] as Parameters<typeof fakeFetch>[0],
    chatFetch = undefined as ReturnType<typeof fakeFetch>["fetch"] | undefined,
  } = {}) {
    const chat = chatFetch ? { fetch: chatFetch } : fakeFetch(replies);
    render(
      <Workspace
        name={place.name}
        sample={false}
        mapTrip={trip}
        readyCount={0}
        initialView="chat"
        initialBrief={brief(when)}
        initialPlace={place}
        initialFacts={facts}
        initialMonthKey={monthKey}
        initialPassedKey={passedKey}
        chat={{ tripId: TRIP_ID, fetch: chat.fetch }}
      />,
    );
  }
  const panel = () => screen.getByRole("region", { name: "Your trip" });
  const stream = async (...events: object[]) => {
    await waitFor(() => expect(server.streams.length).toBeGreaterThan(0));
    await act(async () => server.streams.at(-1)!.send(...events));
  };
  const start = (...kinds: string[]) => ({
    type: "start",
    place_id: LISBON.id,
    month_key: "2027-05",
    kinds,
  });
  const fact = (widget: object) => ({ type: "fact", place_id: LISBON.id, widget });
  const done = { type: "done", place_id: LISBON.id };

  it("fills the place's section and announces the new cards once, as a count", async () => {
    renderPlace();
    expect(within(panel()).getByRole("heading", { name: "Lisbon" })).toBeInTheDocument();
    await stream(start("money", "daylight"));
    await waitFor(() => expect(within(panel()).getByText("Loading Money")).toBeInTheDocument());
    // Loading cards are not announced one by one.
    expect(within(panel()).queryByRole("status")).not.toBeInTheDocument();
    await stream(fact(card("money")), fact(card("daylight")), done);
    expect(await screen.findByText("2 new cards in your trip.")).toHaveAttribute("role", "status");
    expect(screen.getByRole("tab", { name: "Trip 2 new" })).toBeInTheDocument();
    fireEvent.click(screen.getByRole("tab", { name: "Trip 2 new" }));
    expect(screen.getByRole("tab", { name: "Trip" })).toBeInTheDocument();
  });

  it("asks when the traveller would go, with no month", () => {
    renderPlace({ monthKey: null, when: null });
    expect(
      within(panel()).getByText(
        "Tell Layover when you would go to see the weather, daylight and holidays.",
      ),
    ).toBeInTheDocument();
  });

  it.each([
    ["December 2026", "2026-12", "December 2026"],
    ["12 May 2026", "2026-05", "May 2026"],
  ])("says that the month of %s has passed", (when, passedKey, named) => {
    renderPlace({ monthKey: null, when, passedKey });
    expect(
      within(panel()).getByText(
        `${named} has passed. Name a new month to see the weather, daylight and holidays.`,
      ),
    ).toBeInTheDocument();
    expect(within(panel()).queryByText(/which month/)).not.toBeInTheDocument();
  });

  it("asks when the traveller would go for a day already past in this month", () => {
    renderPlace({ monthKey: null, when: "12 December 2026", passedKey: "2026-12-12" });
    expect(
      within(panel()).getByText(
        "Tell Layover when you would go to see the weather, daylight and holidays.",
      ),
    ).toBeInTheDocument();
    expect(within(panel()).queryByText(/has passed|which month/)).not.toBeInTheDocument();
  });

  it("says which words it can't tell a month from, and what to do", () => {
    renderPlace({ monthKey: null, when: "sometime warm" });
    expect(
      within(panel()).getByText(
        "Layover can't tell which month “sometime warm” is. Name a month to see the weather, daylight and holidays.",
      ),
    ).toBeInTheDocument();
  });

  it("says nothing about the month once there is one", () => {
    renderPlace();
    expect(within(panel()).queryByText(/when you would go|which month/)).not.toBeInTheDocument();
  });

  it("says when the place is not on the map", () => {
    renderPlace({ place: { ...LISBON, position: null } });
    expect(within(panel()).getByText("Lisbon is not on the map.")).toBeInTheDocument();
  });

  it("offers Try again after a dropped stream, keeping the finished cards", async () => {
    renderPlace();
    await stream(start("money", "daylight"), fact(card("money")));
    await act(async () => server.streams[0]!.drop());
    expect(
      await within(panel()).findByText("Layover could not finish getting this place's facts."),
    ).toBeInTheDocument();
    expect(within(panel()).getByRole("heading", { name: "Money" })).toBeInTheDocument();
    server.state.trip = { place: LISBON, facts: [card("money")] };
    // The panel's button is told apart from a card's own "Try again".
    fireEvent.click(
      within(panel()).getByRole("button", { name: "Try again to get all the facts" }),
    );
    await waitFor(() => expect(server.streams).toHaveLength(2));
    expect(within(panel()).getByRole("heading", { name: "Lisbon" })).toHaveFocus();
  });

  it("a sea card arriving does not remount the other rows", async () => {
    renderPlace();
    await stream(start("daylight"), fact(card("daylight")));
    const details = await within(panel()).findByRole("button", { name: /details/i });
    fireEvent.click(details);
    details.focus();
    await stream(fact(card("sea_conditions")), done);
    await within(panel()).findByRole("heading", { name: /^Sea/ });
    expect(details).toBeInTheDocument();
    expect(details).toHaveAttribute("aria-expanded", "true");
    expect(details).toHaveFocus();
  });

  it("takes on a month another tab set, when a card is retried", async () => {
    renderPlace();
    await stream(
      start("money"),
      fact(card("money", LISBON, { state: "error", sources: [] })),
      done,
    );
    await act(async () => server.streams[0]!.close());
    server.state.trip = {
      place: LISBON,
      name: "Lisbon, June 2027",
      month_key: "2027-06",
      facts: [],
    };
    fireEvent.click(await within(panel()).findByRole("button", { name: "Try again" }));
    await waitFor(() =>
      expect(screen.getByRole("heading", { level: 1 })).toHaveTextContent("Lisbon, June 2027"),
    );
  });

  it("takes on the brief with the month, so the note quotes the trip's words", async () => {
    renderPlace();
    await stream(
      start("money"),
      fact(card("money", LISBON, { state: "error", sources: [] })),
      done,
    );
    await act(async () => server.streams[0]!.close());
    server.state.trip = {
      place: LISBON,
      month_key: null,
      brief: brief("sometime warm"),
      facts: [],
    };
    fireEvent.click(await within(panel()).findByRole("button", { name: "Try again" }));
    expect(
      await within(panel()).findByText(
        "Layover can't tell which month “sometime warm” is. Name a month to see the weather, daylight and holidays.",
      ),
    ).toBeInTheDocument();
  });

  it("keeps focus on the map card's heading through failed, loading and filled", async () => {
    renderPlace();
    const centre = { name: "Lisbon", lat: 38.708, lon: -9.139, url: "https://example.com/map" };
    const good = card("map", LISBON, { centre, hotel: null, stops: [] });
    await stream(start("map"), fact({ ...good, state: "error", centre: null, sources: [] }), done);
    await act(async () => server.streams[0]!.close());
    const heading = () => within(panel()).getByRole("heading", { name: "Places on the map" });
    const failed = await within(panel()).findByText("The map could not load. No places are shown.");
    expect(failed).toBeInTheDocument();
    const before = heading();
    fireEvent.click(within(panel()).getByRole("button", { name: "Try again" }));
    expect(before).toHaveFocus();
    await within(panel()).findByText("Loading the places on the map");
    expect(before).toHaveFocus();
    await waitFor(() => expect(server.streams).toHaveLength(2));
    await act(async () => server.streams[1]!.send(start("map"), fact(good), done));
    await within(panel()).findByRole("list", { name: "Places on the map" });
    expect(before).toHaveFocus();
    expect(before).toBeInTheDocument();
  });

  it("retries one failed card", async () => {
    renderPlace();
    await stream(
      start("money"),
      fact(card("money", LISBON, { state: "error", sources: [] })),
      done,
    );
    await act(async () => server.streams[0]!.close());
    const retry = await within(panel()).findByRole("button", { name: "Try again" });
    // Several cards can offer it, so each says which card it is for.
    expect(retry).toHaveAccessibleDescription("Money");
    fireEvent.click(retry);
    await waitFor(() => expect(server.streams[1]?.body).toEqual({ retry: "money" }));
    expect(within(panel()).getByRole("heading", { name: "Money" })).toHaveFocus();
  });

  it("View on an answer the panel already holds focuses that card", async () => {
    stubWide(false);
    const money = card("money");
    const chat = fakeFetch([]);
    render(
      <Workspace
        name="Lisbon"
        sample={false}
        mapTrip={trip}
        readyCount={0}
        initialView="chat"
        initialPlace={LISBON}
        initialFacts={[money]}
        initialMonthKey="2027-05"
        chat={{
          tripId: TRIP_ID,
          fetch: chat.fetch,
          initialMessages: [
            {
              id: "saved-2",
              role: "layover",
              seq: 2,
              parts: [{ type: "widget", id: "saved-2-0", widget: money }],
            },
          ],
        }}
      />,
    );
    fireEvent.click(screen.getByRole("button", { name: "View" }));
    expect(document.getElementById("fact-money")).toHaveFocus();
  });

  it("a trip_update changes the title, the place and its cards without a page load", async () => {
    renderPlace({
      facts: [card("money")] as never[],
      replies: [
        {
          events: [
            { type: "RUN_STARTED", threadId: TRIP_ID, runId: "r1" },
            {
              type: "CUSTOM",
              name: "trip_update",
              value: {
                place: PORTO,
                name: "Porto, May 2027",
                monthKey: "2027-05",
                passedKey: null,
              },
            },
            { type: "RUN_FINISHED", threadId: TRIP_ID, runId: "r1" },
          ] as never,
        },
      ],
    });
    // The read after the change says what the update said, as the saved trip does.
    server.state.trip = { place: PORTO, name: "Porto, May 2027", facts: [] };
    fireEvent.change(screen.getByLabelText("Message to Layover"), {
      target: { value: "Yes, change to Porto" },
    });
    await act(async () => {
      fireEvent.click(screen.getByRole("button", { name: "Send" }));
    });
    await waitFor(() =>
      expect(screen.getByRole("heading", { level: 1 })).toHaveTextContent("Porto, May 2027"),
    );
    expect(within(panel()).getByRole("heading", { name: "Porto" })).toBeInTheDocument();
    // Lisbon's money card is gone; Porto's is on its way.
    expect(within(panel()).getByText("Loading Money")).toBeInTheDocument();
  });

  // Jerusalem is one ID under Israel and under Palestine (owner, 24 Dec 2026).
  it("a trip_update to the other listing changes the panel, and a new card can be added", async () => {
    const israel = { ...LISBON, id: "Q1218", name: "Jerusalem", country: "Israel" };
    const palestine = { ...israel, country: "Palestine" };
    const value = { place: palestine, name: "Jerusalem", monthKey: "2027-05", passedKey: null };
    const events = [
      { type: "RUN_STARTED", threadId: TRIP_ID, runId: "r1" },
      { type: "CUSTOM", name: "trip_update", value },
      {
        type: "ACTIVITY_SNAPSHOT",
        messageId: "card-1",
        activityType: "daylight",
        content: card("daylight", palestine),
      },
      { type: "CUSTOM", name: "reply_saved", value: { messageSeq: 4 } },
      { type: "RUN_FINISHED", threadId: TRIP_ID, runId: "r1" },
    ];
    renderPlace({
      place: israel,
      facts: [card("money", israel)] as never[],
      replies: [{ events: events as never }],
    });
    server.state.trip = { place: palestine, name: "Jerusalem", facts: [] };
    fireEvent.change(screen.getByLabelText("Message to Layover"), {
      target: { value: "Yes, change to Jerusalem, Palestine" },
    });
    await act(async () => {
      fireEvent.click(screen.getByRole("button", { name: "Send" }));
    });
    // Israel's money card is gone; the other listing's is on its way.
    await waitFor(() => expect(within(panel()).getByText("Loading Money")).toBeInTheDocument());
    expect(await screen.findByRole("button", { name: "Add to trip" })).toBeInTheDocument();
  });

  // The panel's brief has one source, the saved trip: it is read again after every saved reply.
  const saved = (messageSeq: number) => ({
    type: "CUSTOM",
    name: "reply_saved",
    value: { messageSeq },
  });
  const moved = (
    monthKey: string | null,
    name = "Lisbon, June 2027",
    place: object = LISBON,
    passedKey: string | null = null,
  ) => ({
    type: "CUSTOM",
    name: "trip_update",
    value: { place, name, monthKey, passedKey },
  });
  const shown = (content: object) => ({
    type: "ACTIVITY_SNAPSHOT",
    messageId: `card-${Math.random()}`,
    activityType: "brief_summary",
    content,
  });
  const reply = (...events: object[]) => ({
    events: [
      { type: "RUN_STARTED", threadId: TRIP_ID, runId: "r1" },
      ...events,
      { type: "RUN_FINISHED", threadId: TRIP_ID, runId: "r1" },
    ] as never,
  });
  const say = async (text: string) => {
    fireEvent.change(screen.getByLabelText("Message to Layover"), { target: { value: text } });
    await act(async () => {
      fireEvent.click(screen.getByRole("button", { name: "Send" }));
    });
  };
  const nights = (count: number, when = "May 2027") => ({
    ...(brief(when) as object),
    nights: count,
  });
  // A chip of the panel's brief ("May 2027 · 6 nights").
  const inBrief = (text: string) => {
    const section = document.getElementById("brief");
    return section ? within(section).queryByText(new RegExp(text)) : null;
  };
  const findInBrief = (text: string) => waitFor(() => expect(inBrief(text)).toBeInTheDocument());
  const saveTrip = {
    place: LISBON,
    name: "Lisbon",
    month_key: "2027-05",
    facts: [],
    messages: [],
    pinned: [],
  };
  // Holds back the next reads of the trip, each until the test answers it.
  const holdReads = (count: number) => {
    const answers: ((body: object, status?: number) => void)[] = [];
    const real = server.fetch.getMockImplementation()!;
    server.fetch.mockImplementation((url, init) => {
      if (init?.method === "POST" || answers.length >= count) return real(url, init);
      server.reads.push(String(url));
      return new Promise<Response>((resolve) =>
        answers.push((body, status = 200) =>
          resolve(new Response(JSON.stringify({ ...saveTrip, ...body }), { status })),
        ),
      );
    });
    return answers;
  };
  const tripReads = () => server.reads.filter((url) => url === `/api/v1/trips/${TRIP_ID}`);

  // A reload: the history holds an older brief card, and the saved trip has moved on.
  it.each([
    ["September 2027", { when: "September 2027", nights: 4 }],
    ["6 nights", { when: "May 2027", nights: 6 }],
  ])("after a reload, shows the saved brief (%s), not a card from the history", (text, fields) => {
    render(
      <Workspace
        name="Porto"
        sample={false}
        mapTrip={trip}
        readyCount={0}
        initialView="chat"
        initialBrief={{ ...(brief("May 2027") as object), ...fields } as never}
        initialPlace={PORTO}
        chat={{
          tripId: TRIP_ID,
          initialMessages: [
            {
              id: "saved-2",
              role: "layover",
              seq: 2,
              parts: [{ type: "widget", id: "saved-2-0", widget: nights(4) as never }],
            },
          ],
        }}
      />,
    );
    expect(inBrief(text)).toBeInTheDocument();
  });

  it("reads the saved brief after a saved reply that holds no card and changes no place", async () => {
    renderPlace({ replies: [reply(saved(4))] });
    server.state.trip = { place: LISBON, facts: [], brief: nights(6) };
    await say("Change to Porto for 6 nights");
    await findInBrief("6 nights");
    expect(tripReads()).toHaveLength(1);
  });

  it("reads the trip once when the month changes too, and keeps the focus and the typing", async () => {
    renderPlace({ replies: [reply(saved(4), moved("2027-06"))] });
    server.state.trip = { place: LISBON, facts: [], month_key: "2027-06", brief: brief("June") };
    await say("Go in June instead");
    const composer = screen.getByLabelText("Message to Layover");
    composer.focus();
    fireEvent.change(composer, { target: { value: "and for two" } });
    await findInBrief("June");
    await waitFor(() => expect(server.streams.length).toBeGreaterThan(0));
    expect(inBrief("May 2027")).not.toBeInTheDocument();
    expect(composer).toHaveFocus();
    expect(composer).toHaveValue("and for two");
    expect(tripReads()).toHaveLength(1);
  });

  it("says the month has passed when a reply's update says so", async () => {
    server.state.trip = {
      place: LISBON,
      facts: [],
      month_key: null,
      passed_key: "2026-11",
      brief: brief("November 2026"),
    };
    renderPlace({
      replies: [reply(moved(null, "Lisbon", LISBON, "2026-11"), saved(2))],
    });
    await say("November 2026 instead");
    expect(
      await within(panel()).findByText(
        "November 2026 has passed. Name a new month to see the weather, daylight and holidays.",
      ),
    ).toBeInTheDocument();
  });

  it("quotes the saved brief's words in the month note after a saved reply", async () => {
    renderPlace({ replies: [reply(saved(4), moved(null))] });
    server.state.trip = {
      place: LISBON,
      facts: [],
      month_key: null,
      brief: brief("sometime warm"),
    };
    await say("Sometime warm instead");
    expect(
      await within(panel()).findByText(
        "Layover can't tell which month “sometime warm” is. Name a month to see the weather, daylight and holidays.",
      ),
    ).toBeInTheDocument();
  });

  it.each([
    ["the brief loses its month", { ...(brief(null) as object), nights: 4 }, true],
    ["the month was its only field", null, false],
  ])("after a cleared month (%s), the panel says what is saved", async (_, next, kept) => {
    renderPlace({ replies: [reply(saved(4), moved(null, "Lisbon"))] });
    server.state.trip = { place: LISBON, facts: [], month_key: null, brief: next };
    await say("yes, maybe not May");
    await waitFor(() => expect(inBrief("May 2027")).not.toBeInTheDocument());
    expect(within(panel()).queryByRole("heading", { name: "Brief" }) !== null).toBe(kept);
  });

  it("shows a live card at once, and settles it with the read", async () => {
    const answers = holdReads(1);
    renderPlace({ replies: [reply(saved(4), shown(nights(5)))] });
    await say("Five nights");
    await findInBrief("5 nights");
    await act(async () => answers[0]!({ brief: nights(6) }));
    await findInBrief("6 nights");
  });

  it("keeps a read that came back over a card of the same reply that arrives after it", async () => {
    let finish!: () => void;
    const encoder = new TextEncoder();
    const event = (value: object) => encoder.encode(`data: ${JSON.stringify(value)}\n\n`);
    const slow = async () =>
      new Response(
        new ReadableStream<Uint8Array>({
          start(stream) {
            stream.enqueue(event({ type: "RUN_STARTED", threadId: TRIP_ID, runId: "r1" }));
            stream.enqueue(event(saved(4)));
            finish = () => {
              stream.enqueue(event(shown(nights(5))));
              stream.enqueue(event({ type: "RUN_FINISHED", threadId: TRIP_ID, runId: "r1" }));
              stream.close();
            };
          },
        }),
        { status: 200, headers: { "content-type": "text/event-stream" } },
      );
    server.state.trip = { place: LISBON, facts: [], brief: nights(6) };
    renderPlace({ chatFetch: slow });
    await say("Five nights");
    await findInBrief("6 nights");
    await act(async () => finish());
    expect(inBrief("6 nights")).toBeInTheDocument();
  });

  it("keeps the newer of two quick replies when the older read comes back last", async () => {
    const answers = holdReads(2);
    renderPlace({ replies: [reply(saved(4)), reply(saved(6))] });
    await say("Five nights");
    await say("No, six");
    await act(async () => answers[1]!({ brief: nights(6) }));
    await act(async () => answers[0]!({ brief: nights(5) }));
    await findInBrief("6 nights");
    expect(inBrief("5 nights")).not.toBeInTheDocument();
  });

  const porto = {
    place: PORTO,
    name: "Porto, June 2027",
    month_key: "2027-06",
    brief: brief("June"),
  };
  const title = () => screen.getByRole("heading", { level: 1 });

  // The connection drops after reply_saved, before trip_update: the read carries the whole trip.
  it("applies the place, name, month and cards of the read, with no trip_update", async () => {
    renderPlace({ replies: [reply(saved(4))] });
    server.state.trip = { ...porto, facts: [card("money", PORTO)] };
    await say("Yes, change to Porto in June");
    await waitFor(() => expect(title()).toHaveTextContent("Porto, June 2027"));
    expect(within(panel()).getByRole("heading", { name: "Porto" })).toBeInTheDocument();
    expect(await within(panel()).findByRole("heading", { name: "Money" })).toBeInTheDocument();
    expect(within(panel()).queryByRole("heading", { name: "Lisbon" })).not.toBeInTheDocument();
    await findInBrief("June");
    // One read, and one run for the new place.
    await waitFor(() => expect(server.streams.length).toBeGreaterThan(1));
    expect(tripReads()).toHaveLength(1);
    expect(server.streams).toHaveLength(2);
  });

  it("starts nothing for a read that changes nothing", async () => {
    renderPlace({ replies: [reply(saved(4))] });
    server.state.trip = { place: { ...LISBON }, name: "Lisbon", brief: brief("May 2027") };
    await waitFor(() => expect(server.streams).toHaveLength(1));
    await say("Thanks");
    expect(tripReads()).toHaveLength(1);
    expect(server.streams).toHaveLength(1);
  });

  it("never puts an older read over a newer trip_update", async () => {
    const answers = holdReads(2);
    renderPlace({
      replies: [reply(saved(4)), reply(saved(6), moved("2027-06", "Lisbon, June 2027"))],
    });
    await say("Six nights");
    await say("Go in June instead");
    await act(async () => answers[0]!({ name: "Lisbon", month_key: "2027-05" }));
    expect(title()).toHaveTextContent("Lisbon, June 2027");
  });

  it("keeps a card the run brought over an older one a slow read holds", async () => {
    const answers = holdReads(1);
    renderPlace({ replies: [reply(saved(4))] });
    await say("Six nights");
    const failed = card("money", LISBON, { state: "error", sources: [] });
    await stream(start("money"), fact(card("money")), done);
    await within(panel()).findByRole("heading", { name: "Money" });
    await act(async () => answers[0]!({ name: "Lisbon", month_key: "2027-05", facts: [failed] }));
    expect(within(panel()).queryByRole("button", { name: "Try again" })).not.toBeInTheDocument();
  });

  // The place and month are unchanged, so no run asks for the card: it comes with the page's read.
  it("shows a card a reply's read brings, and announces it", async () => {
    renderPlace({ replies: [reply(saved(4))] });
    await stream(start(), done);
    await act(async () => server.streams[0]!.close());
    await waitFor(() => expect(tripReads()).toHaveLength(1));
    server.state.trip = { place: LISBON, name: "Lisbon", facts: [card("money")] };
    await say("Thanks");
    expect(await within(panel()).findByRole("heading", { name: "Money" })).toBeInTheDocument();
    expect(await screen.findByText("1 new card in your trip.")).toHaveAttribute("role", "status");
  });

  it("leaves a loading card to the run that is bringing it, whatever a read holds", async () => {
    renderPlace({ replies: [reply(saved(4))] });
    await stream(start("money"));
    await within(panel()).findByText("Loading Money");
    const old = card("money", LISBON, { state: "error", sources: [] });
    server.state.trip = { place: LISBON, name: "Lisbon", facts: [old] };
    await say("Thanks");
    await waitFor(() => expect(tripReads()).toHaveLength(1));
    expect(within(panel()).getByText("Loading Money")).toBeInTheDocument();
    expect(within(panel()).queryByRole("button", { name: "Try again" })).not.toBeInTheDocument();
  });

  it("shows a card another tab added", async () => {
    renderPlace({ replies: [reply(saved(4))] });
    server.state.trip = {
      place: LISBON,
      messages: [{ seq: 2, role: "layover", text: "", widgets: [card("daylight")] }],
      pinned: [{ message_seq: 2, widget_index: 0, place_id: LISBON.id }],
    };
    await say("Thanks");
    expect(
      await within(panel()).findByRole("heading", { name: "Added from the chat" }),
    ).toBeInTheDocument();
  });

  it("drops the place's section when the saved trip has no place", async () => {
    renderPlace({ replies: [reply(saved(4))] });
    server.state.trip = { place: null, name: "A new trip", month_key: null, brief: null };
    await say("Start again");
    await waitFor(() => expect(title()).toHaveTextContent("A new trip"));
    expect(within(panel()).queryByRole("heading", { name: "Lisbon" })).not.toBeInTheDocument();
  });

  it("tries a failed read again, so the title and the brief do not stay apart", async () => {
    const answers = holdReads(1);
    renderPlace({ replies: [reply(saved(4), moved("2027-06"))] });
    server.state.trip = { place: LISBON, facts: [], month_key: "2027-06", brief: brief("June") };
    await say("Go in June instead");
    expect(screen.getByRole("heading", { level: 1 })).toHaveTextContent("Lisbon, June 2027");
    await act(async () => answers[0]!({}, 503));
    await findInBrief("June");
  });

  it("tries again after a wait when the only read fails", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    const answers = holdReads(1);
    renderPlace({ replies: [reply(saved(4))] });
    server.state.trip = { place: LISBON, facts: [], brief: nights(6) };
    await say("Six nights");
    await act(async () => answers[0]!({}, 503));
    await act(async () => void (await vi.advanceTimersByTimeAsync(FACTS_WAIT_MS)));
    await findInBrief("6 nights");
    vi.useRealTimers();
  });
});
