import { fireEvent, render, screen, within } from "@testing-library/react";

import { getSampleTrip } from "@/lib/samples";
import { getWorkingTrip } from "@/lib/workingTrip";

import TripPage, { generateMetadata } from "./page";
import { cachedAges } from "@/components/widgets/testing";

vi.mock("@/lib/workingTrip", () => ({ getWorkingTrip: vi.fn() }));

vi.mock("@/lib/samples", async (original) => ({
  ...(await original<object>()),
  getSampleTrip: vi.fn((await original<typeof import("@/lib/samples")>()).getSampleTrip),
}));

async function open(tripId: string) {
  return render(await TripPage({ params: Promise.resolve({ tripId }) }));
}

describe("/trip/{trip_id}", () => {
  it("shows the sample trip with the Sample trip label and one h1", async () => {
    await open("sample-lisbon");
    expect(screen.getAllByRole("heading", { level: 1 })).toHaveLength(1);
    expect(screen.getByRole("heading", { level: 1 })).toHaveTextContent("Lisbon, May");
    expect(screen.getAllByText("Sample trip").length).toBeGreaterThan(0);
  });

  it("shows the canvas sections in journey order, each in the section index", async () => {
    await open("sample-lisbon");
    const index = screen.getByRole("navigation", { name: "Sections of the trip" });
    expect(
      within(index)
        .getAllByRole("link")
        .map((a) => a.textContent),
    ).toEqual(["Brief", "Compare", "Lisbon", "Stay", "Days", "Booking"]);
    const canvas = screen.getByRole("region", { name: "Your trip" });
    for (const id of ["brief", "compare", "place", "stay", "days", "booking"]) {
      expect(canvas.querySelector(`section#${id}`)).not.toBeNull();
    }
  });

  it("puts the place's facts in the order of the information architecture", async () => {
    await open("sample-lisbon");
    const place = screen.getByRole("region", { name: "Your trip" }).querySelector("section#place");
    const titles = within(place as HTMLElement)
      .getAllByRole("heading", { level: 3 })
      .map((h) => h.textContent);
    // fare_card, cost_estimate, advice_card, climate_chart, money, sea_conditions, daylight, place_intro
    expect(titles.indexOf("Flights")).toBeLessThan(titles.indexOf("Cost estimate"));
    expect(titles.indexOf("Cost estimate")).toBeLessThan(titles.indexOf("Travel advice"));
  });

  it("keeps the working trip's actions, because it is not shared", async () => {
    await open("sample-lisbon");
    expect(screen.getByRole("button", { name: "Share trip" })).toBeInTheDocument();
  });

  it("switches between the Trip and Chat tabs on a phone", async () => {
    await open("sample-lisbon");
    const tab = screen.getByRole("tab", { name: "Chat" });
    expect(tab).toHaveAttribute("aria-selected", "false");
    fireEvent.click(tab);
    expect(tab).toHaveAttribute("aria-selected", "true");
    expect(document.getElementById("panel-trip")).toHaveClass("hidden");
  });

  it("shows the facts ready on the Trip tab, not counting the map", async () => {
    await open("sample-lisbon");
    // Eight place facts are filled (the map is a ninth widget but not a fact).
    expect(screen.getByRole("tab", { name: "Trip 8 ready" })).toBeInTheDocument();
  });

  it("puts the map's places in the place section, still listed with links", async () => {
    await open("sample-lisbon");
    const place = screen.getByRole("region", { name: "Your trip" }).querySelector("section#place");
    const list = within(place as HTMLElement).getByRole("list", { name: "Places on the map" });
    expect(within(list).getAllByRole("listitem")).toHaveLength(2);
  });

  it("the sample trip measures ages from the sample date", async () => {
    await open("sample-lisbon");
    // The fare is cached from 15 Nov 2026; the sample's own date is 18 Nov 2026: 3 days, whatever the clock says.
    expect(cachedAges(screen)).toContain("3 days old");
  });

  it("rejects any other id as not found", async () => {
    await expect(TripPage({ params: Promise.resolve({ tripId: "abc" }) })).rejects.toMatchObject({
      digest: "NEXT_HTTP_ERROR_FALLBACK;404",
    });
  });

  it("titles the page from the trip name, with Layover last", async () => {
    expect(
      await generateMetadata({ params: Promise.resolve({ tripId: "sample-lisbon" }) }),
    ).toEqual({
      title: "Lisbon, May",
    });
  });

  it("opens on the Trip tab, because there is a trip to show", async () => {
    await open("sample-lisbon");
    // The tab's name carries the ready badge ("Trip 8 ready"), so it is matched by its start.
    expect(screen.getByRole("tab", { name: /^Trip/ })).toHaveAttribute("aria-selected", "true");
    expect(document.getElementById("panel-chat")).toHaveClass("hidden");
  });

  it("fails when the API cannot give the sample trip, so the error page shows", async () => {
    vi.mocked(getSampleTrip).mockRejectedValueOnce(new Error("The sample trip could not be read."));
    await expect(open("sample-lisbon")).rejects.toThrow("could not be read");
  });
});

describe("/trip/{trip_id} for a working trip", () => {
  const ID = "AbCdEfGhIjKlMnOpQrStUv";
  const brief = {
    kind: "brief_summary",
    state: "filled",
    trip_name: "Warm break, May",
    origin: "Manchester (MAN)",
    when: "May 2027",
    nights: 5,
    adults: 2,
    budget: { amount_minor: 80000, currency: "GBP" },
    feel: "Warm, relaxed, good food",
    brief_state: "waiting",
    sources: [],
  };

  afterEach(() => vi.mocked(getWorkingTrip).mockReset());

  it("shows the saved messages and the brief, with the chat connected, and one h1", async () => {
    vi.mocked(getWorkingTrip).mockResolvedValue({
      id: ID,
      messages: [
        {
          seq: 1,
          role: "traveller",
          text: "Somewhere warm in May",
          widgets: [],
          created_at: "2026-11-30T09:00:00Z",
        },
        {
          seq: 2,
          role: "layover",
          text: "Is that right?",
          widgets: [brief as never],
          created_at: "2026-11-30T09:00:01Z",
        },
      ],
      brief: brief as never,
      departure: null,
      place: null,
      name: null,
      month_key: null,
      passed_month: null,
      facts: [],
      pinned: [],
    });
    await open(ID);
    expect(screen.getAllByRole("heading", { level: 1 })).toHaveLength(1);
    expect(screen.getByRole("heading", { level: 1 })).toHaveTextContent("Warm break, May");
    const log = screen.getByRole("log", { name: "Conversation with Layover" });
    expect(within(log).getByText("Somewhere warm in May")).toBeInTheDocument();
    expect(within(log).getByText("Is that right?")).toBeInTheDocument();
    expect(within(log).getByRole("button", { name: "Confirm brief" })).toBeEnabled();
    expect(screen.queryByText("Sample trip")).not.toBeInTheDocument();
  });

  it("shows a pinned card in the panel, and offers nothing in the chat while no place is chosen", async () => {
    const { sampleOf } = await import("@/components/widgets/testing");
    const daylight = await sampleOf("daylight", "filled");
    vi.mocked(getWorkingTrip).mockResolvedValue({
      id: ID,
      messages: [
        {
          seq: 1,
          role: "traveller",
          text: "Daylight and the weather?",
          widgets: [],
          created_at: "2026-11-30T09:00:00Z",
        },
        {
          seq: 2,
          role: "layover",
          text: "Here you go.",
          widgets: [daylight, daylight],
          created_at: "2026-11-30T09:00:01Z",
        },
      ],
      brief: null,
      departure: null,
      place: null,
      name: null,
      month_key: null,
      passed_month: null,
      facts: [],
      pinned: [
        { message_seq: 2, widget_index: 0, kind: "daylight", pinned_at: "2026-12-15T09:00:00Z" },
      ],
    });
    await open(ID);
    const log = screen.getByRole("log", { name: "Conversation with Layover" });
    // A working trip has no chosen place yet (#369): the chat offers nothing, whatever is pinned.
    expect(within(log).queryByText("Already in your trip")).not.toBeInTheDocument();
    expect(within(log).queryByRole("button", { name: "Add to trip" })).not.toBeInTheDocument();
    const panel = screen.getByRole("region", { name: "Your trip" });
    expect(within(panel).getByRole("heading", { name: "Added from the chat" })).toBeInTheDocument();
    expect(panel.querySelectorAll("[data-pinned-cards] [data-widget]")).toHaveLength(1);
  });

  it("shows an unloadable widget from the API with the owner's line, and the rest of the reply", async () => {
    // The shape `GET /v1/trips/{id}` returns for a stored card that no longer validates (#267).
    const unloadable = {
      kind: "unloadable",
      state: "error",
      original_kind: "daylight",
      sources: [{ status: "unavailable", source: "Layover" }],
    };
    vi.mocked(getWorkingTrip).mockResolvedValue({
      id: ID,
      messages: [
        {
          seq: 1,
          role: "layover",
          text: "Here is Lisbon.",
          widgets: [unloadable as never],
          created_at: "2026-11-30T09:00:01Z",
        },
      ],
      brief: null,
      departure: null,
      place: null,
      name: null,
      month_key: null,
      passed_month: null,
      facts: [],
      pinned: [],
    });
    await open(ID);
    const log = screen.getByRole("log", { name: "Conversation with Layover" });
    expect(within(log).getByText("Here is Lisbon.")).toBeInTheDocument();
    expect(within(log).getByRole("heading", { name: "Daylight" })).toBeInTheDocument();
    expect(
      within(log).getByText(
        "Layover could not show this part of your trip. The rest is unchanged.",
      ),
    ).toBeInTheDocument();
  });

  it("a working trip with a brief shows the Brief section over the map", async () => {
    vi.mocked(getWorkingTrip).mockResolvedValue({
      id: ID,
      messages: [],
      brief: brief as never,
      departure: null,
      place: null,
      name: null,
      month_key: null,
      passed_month: null,
      facts: [],
      pinned: [],
    });
    await open(ID);
    const canvas = screen.getByRole("region", { name: "Your trip" });
    expect(canvas.querySelector("section#brief")).not.toBeNull();
    expect(
      within(screen.getByRole("navigation", { name: "Sections of the trip" }))
        .getAllByRole("link")
        .map((a) => a.textContent),
    ).toEqual(["Brief"]);
    // No facts yet: no "0 ready" badge, and the chat tab is where the trip opens.
    expect(screen.queryByText(/ready/)).not.toBeInTheDocument();
    expect(screen.getByRole("tab", { name: "Chat" })).toHaveAttribute("aria-selected", "true");
    expect(screen.getByLabelText("Message to Layover")).toBeInTheDocument();
  });

  it("names a trip with no brief yet 'A new trip'", async () => {
    vi.mocked(getWorkingTrip).mockResolvedValue({
      id: ID,
      messages: [],
      brief: null,
      departure: null,
      place: null,
      name: null,
      month_key: null,
      passed_month: null,
      facts: [],
      pinned: [],
    });
    await open(ID);
    expect(screen.getByRole("heading", { level: 1 })).toHaveTextContent("A new trip");
    expect(await generateMetadata({ params: Promise.resolve({ tripId: ID }) })).toEqual({
      title: "A new trip",
    });
  });

  it("is not found when the backend has no such trip", async () => {
    vi.mocked(getWorkingTrip).mockResolvedValue(null);
    await expect(open(ID)).rejects.toMatchObject({ digest: "NEXT_HTTP_ERROR_FALLBACK;404" });
  });

  it("fails, so the error page shows, when the backend can't give the trip", async () => {
    vi.mocked(getWorkingTrip).mockRejectedValue(new Error("The trip could not be read"));
    await expect(open(ID)).rejects.toThrow("could not be read");
  });
});
