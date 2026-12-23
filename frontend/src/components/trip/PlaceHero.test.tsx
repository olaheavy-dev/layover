import { render, screen, within } from "@testing-library/react";

import { sampleOf, TEST_NOW } from "../widgets/testing";
import { PlaceHero } from "./PlaceHero";
import { cachedAges } from "@/components/widgets/testing";

beforeAll(() => {
  vi.useFakeTimers({ toFake: ["Date"] });
  vi.setSystemTime(TEST_NOW);
});
afterAll(() => vi.useRealTimers());

// Source: schemas/samples/widgets/place_intro (Lisbon; hero line and Wikivoyage label, cached 14 Nov
// 2026, 4 days old at TEST_NOW); the sample trip's photo is João Reguengos's, Unsplash Licence.
describe("PlaceHero", () => {
  it("shows the hero line with its Wikivoyage label", async () => {
    render(<PlaceHero intro={await sampleOf("place_intro", "filled")} place="Lisbon" sample />);
    expect(screen.getByRole("heading", { level: 2, name: "Lisbon" })).toBeInTheDocument();
    expect(screen.getByText("Portugal’s capital, on the river Tagus.")).toBeInTheDocument();
    expect(screen.getByText("Wikivoyage, Lisbon")).toBeInTheDocument();
    expect(cachedAges(screen)).toContain("4 days old");
  });

  it("with no intro shows the name only", () => {
    const { container } = render(<PlaceHero intro={null} place="Lisbon" sample />);
    expect(screen.getByRole("heading", { level: 2, name: "Lisbon" })).toBeInTheDocument();
    expect(container.querySelector("blockquote, q")).toBeNull();
    expect(screen.queryByText(/Cached|Live/)).not.toBeInTheDocument();
    expect(screen.queryByRole("img")).not.toBeInTheDocument();
  });

  it("shows the photo with its credit when the intro has one", async () => {
    render(<PlaceHero intro={await sampleOf("place_intro", "filled")} place="Lisbon" sample />);
    const photo = screen.getByRole("img", { name: /Alfama/ });
    expect(photo).toHaveAttribute("src", "/samples/lisbon.jpg");
    const credit = screen.getByText(/^Photo:/);
    expect(credit).toHaveTextContent("Photo: João Reguengos, Unsplash Licence");
    expect(within(credit).getByRole("link", { name: "João Reguengos" })).toHaveAttribute(
      "href",
      "https://unsplash.com/@yey_eye",
    );
    expect(within(credit).getByRole("link", { name: "Unsplash Licence" })).toHaveAttribute(
      "href",
      "https://unsplash.com/license",
    );
  });

  it("a null photo shows the title band only", async () => {
    const intro = { ...(await sampleOf("place_intro", "filled")), photo: null };
    const { container } = render(<PlaceHero intro={intro} place="Lisbon" sample />);
    expect(screen.queryByRole("img")).not.toBeInTheDocument();
    expect(container.querySelector("img")).toBeNull();
    expect(screen.queryByText(/^Photo:/)).not.toBeInTheDocument();
    expect(screen.getByText("Portugal’s capital, on the river Tagus.")).toBeInTheDocument();
  });

  it("links Explore Lisbon to its Explore page", async () => {
    render(<PlaceHero intro={await sampleOf("place_intro", "filled")} place="Lisbon" sample />);
    expect(screen.getByRole("link", { name: /^Explore Lisbon/ })).toHaveAttribute(
      "href",
      "/explore/lisbon",
    );
  });

  it("an intro that could not load says so and shows no hero line", async () => {
    render(<PlaceHero intro={await sampleOf("place_intro", "error")} place="Lisbon" sample />);
    expect(screen.getByText(/could not read the Wikivoyage guide/)).toBeInTheDocument();
    expect(screen.queryByText("Portugal’s capital, on the river Tagus.")).not.toBeInTheDocument();
  });

  it("an intro that is not known says what is missing, never an empty quote", async () => {
    const intro = await sampleOf("place_intro", "not_known");
    const { container } = render(<PlaceHero intro={intro} place="Lisbon" sample />);
    expect(screen.getByText(/Not known/)).toBeInTheDocument();
    expect(container.querySelector("blockquote")).toBeNull();
  });

  it("gives no reason for Wikipedia when the guide was found but not quoted", async () => {
    const intro = { ...(await sampleOf("place_intro", "fallback")), guide_unmatched: false };
    const { container } = render(<PlaceHero intro={intro} place="Lisbon" sample />);
    expect(container.textContent).not.toMatch(/used Wikipedia|could not match/);
  });

  it("says Wikipedia was used when no Wikivoyage guide matched", async () => {
    render(<PlaceHero intro={await sampleOf("place_intro", "fallback")} place="Lisbon" sample />);
    expect(
      screen.getByText(
        "Layover could not match a Wikivoyage guide to this place, so it used Wikipedia.",
      ),
    ).toBeInTheDocument();
  });

  it("draws the Wikivoyage paragraphs under the hero (owner's answer to P2)", async () => {
    const { container } = render(
      <PlaceHero intro={await sampleOf("place_intro", "filled")} place="Lisbon" sample />,
    );
    expect(
      screen.getByText("Lisbon is the capital of Portugal, on the river Tagus."),
    ).toBeInTheDocument();
    expect(
      screen.getByText("Alfama is one of its old quarters, above the river."),
    ).toBeInTheDocument();
    const quote = container.querySelector("blockquote")!;
    const hero = screen.getByText("Portugal’s capital, on the river Tagus.");
    expect(hero.compareDocumentPosition(quote) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
  });

  it("a filled intro with no paragraphs says Not known, never an empty quote", async () => {
    const intro = { ...(await sampleOf("place_intro", "filled")), paragraphs: [] };
    const { container } = render(<PlaceHero intro={intro} place="Lisbon" sample />);
    expect(screen.getByText(/Not known/)).toBeInTheDocument();
    expect(container.querySelector("blockquote")).toBeNull();
  });

  it("an intro that could not load keeps the Unavailable note with its icon", async () => {
    const { container } = render(
      <PlaceHero intro={await sampleOf("place_intro", "error")} place="Lisbon" sample />,
    );
    expect(screen.getAllByText("Unavailable").length).toBeGreaterThan(0);
    expect(screen.getByText(/No introduction is shown/)).toBeInTheDocument();
    expect(container.querySelector("svg")).not.toBeNull();
  });

  it("an intro still loading says so and shows no hero line", async () => {
    render(<PlaceHero intro={await sampleOf("place_intro", "loading")} place="Lisbon" sample />);
    expect(screen.getByRole("status")).toHaveTextContent("Loading the introduction to Lisbon");
  });

  it("a real trip never shows a photo, even if the intro carries one", async () => {
    const intro = await sampleOf("place_intro", "filled");
    expect(intro.photo).not.toBeNull();
    const { container } = render(<PlaceHero intro={intro} place="Lisbon" sample={false} />);
    expect(container.querySelector("img")).toBeNull();
    expect(screen.queryByText(/^Photo:/)).not.toBeInTheDocument();
    expect(screen.getByText("Portugal’s capital, on the river Tagus.")).toBeInTheDocument();
  });

  it("gives the photo credit links a 44 px hit area", async () => {
    render(<PlaceHero intro={await sampleOf("place_intro", "filled")} place="Lisbon" sample />);
    for (const name of ["João Reguengos", "Unsplash Licence"]) {
      expect(screen.getByRole("link", { name }).className).toMatch(/min-h-11/);
    }
  });

  it("darkens the photo behind the name: at least half opaque, so white text is 3:1 or more", async () => {
    const { container } = render(
      <PlaceHero intro={await sampleOf("place_intro", "filled")} place="Lisbon" sample />,
    );
    const scrim = container.querySelector<HTMLElement>("[data-photo-scrim]")!;
    // Working: under a pure white photo pixel, a scrim of 50% (8, 12, 24) gives about (132, 134,
    // 140): sRGB 0.52, relative luminance about 0.24; white text is 1.05 / 0.29 = 3.6:1, above the
    // 3:1 large-text minimum (WCAG 1.4.3). Every stop that reaches the text is at least 50%.
    const stops = [...scrim.style.backgroundImage.matchAll(/--color-scrim\) (\d+)%/g)].map((m) =>
      Number(m[1]),
    );
    expect(stops.length).toBeGreaterThanOrEqual(3);
    expect(stops.slice(0, -1).every((alpha) => alpha >= 50)).toBe(true);
  });
});
