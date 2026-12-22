import { render, screen, within } from "@testing-library/react";
import { connection } from "next/server";

import { getSampleTrip } from "@/lib/samples";
import { expectNoEmDash } from "@/test/copy";

import { SOURCES } from "./content";
import HowItWorks from "./page";

vi.mock("@/lib/samples", async (original) => ({
  ...(await original<object>()),
  getSampleTrip: vi.fn((await original<typeof import("@/lib/samples")>()).getSampleTrip),
}));
// `connection()` needs a real request; the test only checks that the page asks for one.
vi.mock("next/server", async (original) => ({
  ...(await original<object>()),
  connection: vi.fn(async () => {}),
}));
// maplibre-gl draws with WebGL, which jsdom does not have: the map's own tests are TripMap.test.tsx.
vi.mock("@/components/map/TripMap", () => ({
  TripMap: ({ variant, placesLabel }: { variant?: string; placesLabel?: string }) => (
    <div data-testid="trip-map" data-variant={variant} data-places-label={placesLabel} />
  ),
}));

async function open() {
  return render(await HowItWorks());
}

describe("/how-it-works", () => {
  it("has one h1, the approved headline", async () => {
    await open();
    expect(screen.getAllByRole("heading", { level: 1 })).toHaveLength(1);
    expect(screen.getByRole("heading", { level: 1 })).toHaveTextContent(
      "Plan a trip with figures you can actually check.",
    );
    expect(screen.getByTestId("trip-map")).toHaveAttribute("data-variant", "banner");
  });

  it("does not link to itself in the top bar, and still offers Plan a trip", async () => {
    await open();
    const bar = within(screen.getByRole("banner"));
    expect(bar.queryByRole("link", { name: "How it works" })).not.toBeInTheDocument();
    expect(bar.getByRole("link", { name: "Plan a trip" })).toHaveAttribute("href", "/");
  });

  it("explains the brief, the comparison and Not known", async () => {
    await open();
    expect(screen.getByText(/confirm your brief before anything is searched/)).toBeInTheDocument();
    expect(
      screen.getByText(/Totals, currency conversions, and budget checks run in tested code/),
    ).toBeInTheDocument();
    expect(screen.getByText(/Layover says “Not known” instead of £0/)).toBeInTheDocument();
    const states = within(screen.getByRole("list", { name: "What a figure's label can say" }));
    expect(states.getAllByRole("listitem").map((item) => item.textContent)).toEqual([
      "Live",
      "Cached, with age",
      "Not known (never £0)",
    ]);
  });

  it("shows the six promises and no explanation lines", async () => {
    await open();
    expect(
      within(screen.getByRole("list", { name: "The six promises" })).getAllByRole("listitem"),
    ).toHaveLength(6);
    expect(screen.queryByText(/comes from a named source/)).not.toBeInTheDocument();
  });

  it("lists every source with its link, Gives and Terms in the drawer", async () => {
    const { container } = await open();
    const drawer = container.querySelector("details")!;
    expect(drawer).not.toHaveAttribute("open");
    expect(within(drawer).getAllByRole("heading", { level: 3 })).toHaveLength(SOURCES.length);
    expect(
      within(drawer).getByRole("link", { name: /Travelpayouts: Aviasales Data API/ }),
    ).toHaveAttribute("href", "https://support.travelpayouts.com/hc/en-us/articles/203956163");
    expect(
      screen.getByText(`See all ${SOURCES.length} data sources & licences`),
    ).toBeInTheDocument();
    expect(screen.getByText(`${SOURCES.length} licensed sources`)).toBeInTheDocument();
  });

  it("names the sample map's failure list after the sample trip", async () => {
    await open();
    expect(screen.getByTestId("trip-map")).toHaveAttribute(
      "data-places-label",
      "Places in the sample trip",
    );
  });

  it("lists every source whose data travellers see", async () => {
    // Checked against docs/references/data-sources.md (20 Dec 2026). Wikidata is the second half
    // of the "Wikipedia and Wikidata" row. Every shown source is listed except ISO 4217. Not listed:
    // Overpass.ch (not shown: development recordings only, never the running app) and ISO 4217 (the SIX terms
    // in data-sources.md are an unconfirmed summary until the owner's browser check, so there is no
    // licence line to quote yet; add the row once the owner confirms the wording).
    const { container } = await open();
    const drawer = container.querySelector("details")!;
    const headings = within(drawer)
      .getAllByRole("heading", { level: 3 })
      .map((heading) => heading.textContent ?? "");
    for (const shown of [
      "OpenStreetMap, through Overpass",
      "Food Standards Agency food hygiene ratings",
      "Wikipedia and Wikidata",
    ]) {
      expect(headings.some((text) => text.includes(shown))).toBe(true);
    }
    for (const hidden of ["Overpass.ch", "ISO 4217"]) {
      expect(headings.some((text) => text.includes(hidden))).toBe(false);
    }
    expect(headings).toHaveLength(SOURCES.length);
    expect(screen.getByText(`${SOURCES.length} licensed sources`)).toBeInTheDocument();
  });

  it("lists the libraries that calculate a place's facts, with the zone map's credit", async () => {
    const { container } = await open();
    const drawer = container.querySelector("details")!;
    for (const name of ["astral", "timezonefinder"]) {
      expect(within(drawer).getByRole("heading", { level: 3, name })).toBeInTheDocument();
    }
    // The ODbL asks for this credit on this page (docs/references/data-sources.md, timezonefinder).
    expect(drawer.textContent).toContain("© OpenStreetMap contributors");
  });

  it("labels every sample figure Sample trip", async () => {
    // The ledger and the comparison strip each sit in a card with the shipped label as its corner
    // badge (owner's answer C1).
    await open();
    expect(screen.getAllByText("Sample trip")).toHaveLength(2);
    for (const name of ["A sample fare and weather", "A sample comparison of places"]) {
      const section = screen.getByRole("region", { name });
      expect(
        within(section.closest("[data-sample-card]") as HTMLElement).getByText("Sample trip"),
      ).toBeInTheDocument();
      expect(within(section).getAllByText(/£|°C/).length).toBeGreaterThan(0);
    }
  });

  it("still renders when the sample trip can't be read", async () => {
    vi.mocked(getSampleTrip).mockRejectedValueOnce(new Error("The API is down"));
    const { container } = await open();
    expect(screen.getByRole("heading", { level: 1 })).toBeInTheDocument();
    expect(screen.queryByTestId("trip-map")).not.toBeInTheDocument();
    expect(screen.getAllByText("Not known").length).toBeGreaterThanOrEqual(3);
    expect(container.textContent).not.toMatch(/£[1-9]|\d°C/);
    // One "Not known" message is enough: no empty photo box and no extra line under the status pills.
    expect(screen.queryByText(/The sample trip/)).not.toBeInTheDocument();
    expect(screen.queryByRole("img")).not.toBeInTheDocument();
    expect(screen.getByText(/No evaluation results yet/)).toBeInTheDocument();
  });

  it("is read at request time, before the sample, and not baked in at build", async () => {
    // A failed read is caught (the page then shows Not known), so the request-time mark must come
    // first, or a failed read during `next build` would be kept for every visitor.
    vi.mocked(connection).mockClear();
    vi.mocked(getSampleTrip).mockClear();
    await open();
    expect(connection).toHaveBeenCalledTimes(1);
    expect(vi.mocked(connection).mock.invocationCallOrder[0]).toBeLessThan(
      vi.mocked(getSampleTrip).mock.invocationCallOrder[0]!,
    );
  });

  it("goes h1, then h2, then h3, with no level skipped", async () => {
    const { container } = await open();
    const levels = [...container.querySelectorAll("h1, h2, h3, h4")].map((h) =>
      Number(h.tagName[1]),
    );
    expect(levels[0]).toBe(1);
    levels.forEach((level, index) => {
      if (index > 0) expect(level - levels[index - 1]!).toBeLessThanOrEqual(1);
    });
  });

  it("shows no photo without its credit", async () => {
    const trip = await getSampleTrip();
    const widgets = trip.place_widgets.map((widget) =>
      widget.kind === "place_intro" && widget.photo
        ? { ...widget, photo: { ...widget.photo, credit_url: "" } }
        : widget,
    );
    vi.mocked(getSampleTrip).mockResolvedValueOnce({ ...trip, place_widgets: widgets });
    await open();
    expect(screen.queryByRole("img")).not.toBeInTheDocument();
    expect(
      screen.getByRole("region", { name: "A sample comparison of places" }),
    ).toBeInTheDocument();
  });

  it("marks the status pills with the marks the labels use", async () => {
    await open();
    const pills = within(
      screen.getByRole("list", { name: "What a figure's label can say" }),
    ).getAllByRole("listitem");
    expect(pills[0]!.querySelector("svg.lucide-circle")).not.toBeNull();
    expect(pills[1]!.querySelector("svg.lucide-contrast")).not.toBeNull();
    expect(pills[2]!.querySelector("svg")).toBeNull();
  });

  it("has no link to Layover's GitHub", async () => {
    const { container } = await open();
    const hrefs = [...container.querySelectorAll("a")].map((a) => a.getAttribute("href") ?? "");
    // Compare each link's host, not a substring of its text (CodeQL: an unanchored URL pattern).
    const hosts = hrefs.map((href) => new URL(href, "https://layover.invalid").hostname);
    expect(hosts.filter((host) => host === "github.com" || host.endsWith(".github.com"))).toEqual(
      [],
    );
    expect(screen.queryByRole("link", { name: /GitHub/ })).not.toBeInTheDocument();
  });

  it("has no em-dash and never says a destination is safe", async () => {
    const { container } = await open();
    expectNoEmDash(container);
    expect(container.textContent).not.toMatch(/\b(safe|safer|safest|safely|unsafe)\b/i);
  });

  it("the closing links go to Explore and planning", async () => {
    await open();
    expect(screen.getByRole("link", { name: "Explore places" })).toHaveAttribute(
      "href",
      "/explore",
    );
    expect(screen.getByRole("link", { name: "Start planning" })).toHaveAttribute("href", "/");
  });

  it("says there are no evaluation results yet and invents none", async () => {
    const { container } = await open();
    expect(screen.getByText(/No evaluation results yet/)).toBeInTheDocument();
    expect(container.textContent).not.toMatch(/\d+(\.\d+)?\s*%/);
  });

  it("says booking is sandbox only", async () => {
    await open();
    expect(screen.getByText("Sandbox booking only")).toBeInTheDocument();
    expect(screen.getByText(/Booking runs in sandbox mode only/)).toBeInTheDocument();
  });

  it("credits the Lisbon photo from the sample", async () => {
    await open();
    expect(screen.getByRole("img", { name: /Red roofs of Alfama/ })).toHaveAttribute(
      "src",
      "/samples/lisbon.jpg",
    );
    expect(screen.getByRole("link", { name: "João Reguengos" })).toHaveAttribute(
      "href",
      "https://unsplash.com/@yey_eye",
    );
  });
});
