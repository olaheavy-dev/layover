import { render, screen, within } from "@testing-library/react";

import { sampleOf, TEST_NOW } from "../widgets/testing";
import { PlaceHero } from "./PlaceHero";

beforeAll(() => {
  vi.useFakeTimers({ toFake: ["Date"] });
  vi.setSystemTime(TEST_NOW);
});
afterAll(() => vi.useRealTimers());

// Source: schemas/samples/widgets/place_intro (Lisbon; hero line and Wikivoyage label, cached 14 Nov
// 2026, 4 days old at TEST_NOW); the sample trip's photo is João Reguengos's, Unsplash Licence.
describe("PlaceHero", () => {
  it("shows the hero line with its Wikivoyage label", async () => {
    render(<PlaceHero intro={await sampleOf("place_intro", "filled")} place="Lisbon" />);
    expect(screen.getByRole("heading", { level: 2, name: "Lisbon" })).toBeInTheDocument();
    expect(screen.getByText("Portugal’s capital, on the river Tagus.")).toBeInTheDocument();
    expect(screen.getByText("Wikivoyage, Lisbon")).toBeInTheDocument();
    expect(screen.getByText("Cached, 4 days old")).toBeInTheDocument();
  });

  it("with no intro shows the name only", () => {
    const { container } = render(<PlaceHero intro={null} place="Lisbon" />);
    expect(screen.getByRole("heading", { level: 2, name: "Lisbon" })).toBeInTheDocument();
    expect(container.querySelector("blockquote, q")).toBeNull();
    expect(screen.queryByText(/Cached|Live/)).not.toBeInTheDocument();
    expect(screen.queryByRole("img")).not.toBeInTheDocument();
  });

  it("shows the photo with its credit when the intro has one", async () => {
    render(<PlaceHero intro={await sampleOf("place_intro", "filled")} place="Lisbon" />);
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
    const { container } = render(<PlaceHero intro={intro} place="Lisbon" />);
    expect(screen.queryByRole("img")).not.toBeInTheDocument();
    expect(container.querySelector("img")).toBeNull();
    expect(screen.queryByText(/^Photo:/)).not.toBeInTheDocument();
    expect(screen.getByText("Portugal’s capital, on the river Tagus.")).toBeInTheDocument();
  });

  it("links Explore Lisbon to /explore", async () => {
    render(<PlaceHero intro={await sampleOf("place_intro", "filled")} place="Lisbon" />);
    expect(screen.getByRole("link", { name: /^Explore Lisbon/ })).toHaveAttribute(
      "href",
      "/explore",
    );
  });

  it("an intro that could not load says so and shows no hero line", async () => {
    render(<PlaceHero intro={await sampleOf("place_intro", "error")} place="Lisbon" />);
    expect(screen.getByText(/could not read the Wikivoyage guide/)).toBeInTheDocument();
    expect(screen.queryByText("Portugal’s capital, on the river Tagus.")).not.toBeInTheDocument();
  });

  it("an intro that is not known says what is missing, never an empty quote", async () => {
    const intro = await sampleOf("place_intro", "not_known");
    const { container } = render(<PlaceHero intro={intro} place="Lisbon" />);
    expect(screen.getByText(/Not known/)).toBeInTheDocument();
    expect(container.querySelector("blockquote")).toBeNull();
  });

  it("says Wikipedia was used when Wikivoyage has no guide", async () => {
    render(<PlaceHero intro={await sampleOf("place_intro", "fallback")} place="Lisbon" />);
    expect(screen.getByText(/so Layover used Wikipedia/)).toBeInTheDocument();
  });
});
