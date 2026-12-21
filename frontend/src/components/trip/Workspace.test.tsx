import { act, fireEvent, render, screen, within } from "@testing-library/react";
import { useContext } from "react";

import { SectionReportContext } from "@/components/map/follow";

import { fakeFetch, sampleRun } from "@/lib/chat/testing";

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
    state: "filled",
    place: "Lisbon",
    day: "2027-05-15",
    dates_set: false,
    sunrise: "06:20:00",
    sunset: "20:40:00",
    day_length_minutes: 860,
    sources: [{ status: "live", source: "sunrise-sunset.org" }],
  } as never;

  function renderPinned(
    place: string | undefined,
    pinned = [{ message_seq: 2, widget_index: 0, widget: daylight }],
  ) {
    render(
      <Workspace
        name="Lisbon, May"
        sample={false}
        mapTrip={trip}
        readyCount={0}
        place={place}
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
    renderPinned("Lisbon");
    expect(screen.getByRole("tab", { name: "Chat" })).toHaveAttribute("aria-selected", "true");
    fireEvent.click(screen.getByRole("button", { name: "View" }));
    expect(screen.getByRole("tab", { name: "Trip" })).toHaveAttribute("aria-selected", "true");
    expect(document.getElementById("pinned-2-0")).toHaveFocus();
  });

  it("View on a wide screen focuses the pinned card in the panel, opening the panel if hidden", () => {
    stubWide(true);
    renderPinned("Lisbon");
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
    const send = vi.fn(async () => new Response(JSON.stringify([pin]), { status: 200 }));
    vi.stubGlobal("fetch", send);
    renderPinned("Lisbon", []);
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
