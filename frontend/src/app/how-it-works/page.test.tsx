import { cleanup, render, screen, within } from "@testing-library/react";
import { connection } from "next/server";

import { getSampleTrip } from "@/lib/samples";
import { expectNoEmDash } from "@/test/copy";

import exponents from "@/components/widgets/currencyExponents.json";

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
    expect(
      screen.getByText(/confirm your brief before Layover plans your trip\./),
    ).toBeInTheDocument();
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

  // The words and links are the licences' own, as docs/references/data-sources.md records them
  // (the Open-Meteo lines from #432's "Open-Meteo credits").
  async function entry(name: string) {
    const { container } = await open();
    const drawer = container.querySelector("details")!;
    return within(drawer).getByRole("heading", { level: 3, name }).closest("li")!;
  }
  const links = (item: HTMLElement) =>
    within(item)
      .getAllByRole("link", { hidden: true })
      .map((link) => [link.textContent, link.getAttribute("href")]);

  it("credits Open-Meteo for the weather, with the licence, Copernicus and the change made", async () => {
    const item = await entry("Open-Meteo");
    expect(item.textContent).toContain(
      "Generated using Copernicus Climate Change Service information 2022.",
    );
    expect(item.textContent).toContain("Layover works out the monthly averages from daily values.");
    expect(links(item)).toEqual(
      expect.arrayContaining([
        ["Weather data by Open-Meteo.com", "https://open-meteo.com/"],
        ["CC BY 4.0", "https://creativecommons.org/licenses/by/4.0/"],
        ["ERA5", "https://doi.org/10.24381/cds.adbb2d47"],
        ["ERA5-Land", "https://doi.org/10.24381/CDS.E2161BAC"],
      ]),
    );
  });

  it("credits Copernicus Marine for the sea temperature", async () => {
    const item = await entry("Open-Meteo Marine");
    expect(item.textContent).toContain(
      "generated using E.U. Copernicus Marine Service Information",
    );
    expect(item.textContent).toContain(
      "Layover works out the monthly averages from hourly values.",
    );
    expect(links(item)).toEqual(
      expect.arrayContaining([
        ["CC BY 4.0", "https://creativecommons.org/licenses/by/4.0/"],
        ["Copernicus Marine product 00017", "https://doi.org/10.48670/moi-00017"],
        ["Copernicus Marine product 00016", "https://doi.org/10.48670/moi-00016"],
      ]),
    );
  });

  it("names the calculations on Layover's server, with the zone map's credit", async () => {
    expect((await entry("astral")).textContent).toContain("Nothing is sent. Apache-2.0.");
  });

  it("credits OpenStreetMap under the ODbL for the zone map", async () => {
    const item = await entry("timezonefinder");
    expect(item.textContent).toContain(
      "The zone map is © OpenStreetMap contributors, under the Open Database License, built by timezone-boundary-builder.",
    );
    expect(links(item)).toContainEqual([
      "OpenStreetMap copyright and licence",
      "https://www.openstreetmap.org/copyright",
    ]);
  });

  it("says where the clock rules come from", async () => {
    expect((await entry("IANA time zone database")).textContent).toContain("tzdata");
  });

  it("shows Unicode's notice for the decimal places, as the data file holds it", async () => {
    const item = await entry("Unicode CLDR");
    // Every word as the file holds it; only the line breaks inside a paragraph are let go.
    const words = (text: string) => text.split(/\s+/).filter(Boolean).join(" ");
    const shown = [...item.querySelector("details")!.querySelectorAll("p")]
      .map((p) => p.textContent)
      .join(" ");
    expect(words(shown)).toBe(words(exponents.licence_notice));
    // No line is broken by hand, so the text fits any width.
    expect(shown).not.toContain("\n");
  });

  it("says how a rate is worked out, and cites the European Central Bank", async () => {
    const item = await entry("Frankfurter");
    expect(item.textContent).toContain("European Central Bank");
    expect(item.textContent).toContain(
      "Any other Frankfurter rate is shown as “Worked out by Frankfurter, not an official rate”.",
    );
  });

  it("gives Wikivoyage's and Wikipedia's text licence", async () => {
    for (const name of ["Wikivoyage", "Wikipedia and Wikidata"]) {
      const item = await entry(name);
      expect(links(item)).toContainEqual([
        "CC BY-SA 4.0",
        "https://creativecommons.org/licenses/by-sa/4.0/",
      ]);
      cleanup();
    }
  });

  it("lists the two governments whose pound is at par with sterling", async () => {
    const item = await entry("Gibraltar and Falkland Islands governments");
    expect(item.textContent).toContain("worth one pound sterling");
    expect(links(item)).toEqual(
      expect.arrayContaining([
        [
          "Gibraltar, Currency Notes Act 2011",
          "https://www.gibraltarlaws.gov.gi/legislations/currency-notes-act-2011-2665/download",
        ],
        ["Falkland Islands Government", "https://www.gov.fk/finance/currency/"],
      ]),
    );
  });

  it("says Wikidata also says which Wikivoyage guide is about a place", async () => {
    expect((await entry("Wikipedia and Wikidata")).textContent).toContain(
      "which Wikivoyage guide is about a place",
    );
  });

  it("says Wikivoyage is quoted without its footnote marks", async () => {
    expect((await entry("Wikivoyage")).textContent).toContain("quoted, without its footnote marks");
  });

  it("tells the time zone data's licence from the tzdata package's", async () => {
    expect((await entry("IANA time zone database")).textContent).toContain(
      "The time zone data is public domain. The tzdata package is Apache-2.0.",
    );
  });

  it("marks the notice's disclosure with a chevron", async () => {
    const item = await entry("Unicode CLDR");
    const summary = item.querySelector("summary")!;
    expect(summary).toHaveTextContent("Unicode’s notice");
    expect(summary.querySelector("svg.lucide-chevron-down")).not.toBeNull();
  });

  it("says over which days the terms were checked", async () => {
    const { container } = await open();
    expect(container.textContent).toContain("checked between 19 Nov and 25 Dec 2026");
  });

  it("no longer names sunrise-sunset.org as a source", async () => {
    const { container } = await open();
    expect(container.textContent).not.toContain("sunrise-sunset");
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
    expect(screen.getByText(/evaluation results are not shown here yet/)).toBeInTheDocument();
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

  it("says evaluation results are not shown here yet and invents none", async () => {
    const { container } = await open();
    expect(
      screen.getByText(/Layover's evaluation results are not shown here yet\./),
    ).toBeInTheDocument();
    expect(container.textContent).not.toMatch(/No evaluation results/);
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
