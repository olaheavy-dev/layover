import { render, screen, within } from "@testing-library/react";

import Privacy, { metadata } from "./page";

const text = () => document.body.textContent ?? "";

describe("Privacy", () => {
  it("has one h1 and the three sections", () => {
    render(<Privacy />);
    expect(screen.getAllByRole("heading", { level: 1 })).toHaveLength(1);
    expect(screen.getByRole("heading", { level: 1 })).toHaveTextContent("Privacy");
    expect(metadata.title).toBe("Privacy");
    for (const id of ["kept", "near-me", "services"]) {
      const section = document.getElementById(id);
      expect(section?.tagName).toBe("SECTION");
      expect(within(section as HTMLElement).getByRole("heading", { level: 2 })).toBeInTheDocument();
    }
  });

  it("marks no header item as the current page", () => {
    render(<Privacy />);
    expect(document.querySelector("[aria-current='page']")).toBeNull();
  });

  it("names OpenFreeMap, the web search provider and the language model provider", () => {
    render(<Privacy />);
    const services = document.getElementById("services") as HTMLElement;
    const words = services.textContent ?? "";
    expect(words).toContain("The maps come from OpenFreeMap");
    expect(words).toContain("OpenFreeMap receives your IP address");
    expect(words).toContain("searches the web through Tavily");
    expect(words).toContain("Your messages go to Anthropic");
    expect(
      within(services).getByRole("link", { name: /OpenFreeMap's privacy page/ }),
    ).toHaveAttribute("href", "https://openfreemap.org/privacy/");
  });

  it("says how Near me uses the location", () => {
    render(<Privacy />);
    const section = document.getElementById("near-me") as HTMLElement;
    const words = section.textContent ?? "";
    expect(words).toContain("only when you tap");
    expect(words).toContain("nearest town");
    expect(words).toContain("does not send your position");
    expect(words).toContain("does not save it");
    expect(words).toContain("Only the town's name goes into your message box");
    expect(words).toContain("part of your message");
  });

  it("says no accounts and trips kept by link", () => {
    render(<Privacy />);
    const kept = (document.getElementById("kept") as HTMLElement).textContent ?? "";
    expect(kept).toContain("no accounts");
    expect(kept).toContain("Anyone who has the link can open the trip");
    expect(kept).toContain("cards you add");
    expect(kept).toContain("has not decided yet how long");
    expect(kept).toContain("does not set cookies");
  });

  it("says a place you ask about, even your home city, goes to the web search provider", () => {
    render(<Privacy />);
    const services = (document.getElementById("services") as HTMLElement).textContent ?? "";
    expect(services).toContain("which may be your home or departure city");
    expect(services).toContain("never your words");
  });

  it("lists every Explore source and says what each receives", () => {
    render(<Privacy />);
    const services = (document.getElementById("services") as HTMLElement).textContent ?? "";
    expect(services).toContain("OpenStreetMap (through the Overpass service)");
    expect(services).toContain("the Food Standards Agency");
    expect(services).toContain("Wikivoyage");
    expect(services).toContain("They do not receive your IP address or your position");
    expect(services).toContain("goes to no outside service");
    expect(services).toContain("Cached with its age");
  });

  it("never says 'safe', 'anonymous' or 'we never store'", () => {
    render(<Privacy />);
    expect(text()).not.toMatch(/\bsafe\b|\bsafely\b|anonymous|anonymised|never store/i);
  });

  it("keeps the text column to a readable line length", () => {
    render(<Privacy />);
    expect(screen.getByRole("main")).toHaveClass("max-w-prose");
  });

  it("has a footer with the Privacy link and, on a phone, an Explore places link", () => {
    render(<Privacy />);
    const footer = screen.getByRole("contentinfo");
    expect(within(footer).getAllByRole("link")).toHaveLength(2);
    expect(within(footer).getByRole("link", { name: "Explore places" })).toHaveAttribute(
      "href",
      "/explore",
    );
    expect(within(footer).getByRole("link", { name: "Privacy" })).toHaveAttribute(
      "href",
      "/privacy",
    );
  });

  it("says GOV.UK receives only which travel advice page is asked for", () => {
    render(<Privacy />);
    const services = (document.getElementById("services") as HTMLElement).textContent ?? "";
    expect(services).toContain(
      "GOV.UK receives only which country's or territory's page is asked for",
    );
  });

  it("names the sources of a place's facts and what each receives", () => {
    render(<Privacy />);
    const services = (document.getElementById("services") as HTMLElement).textContent ?? "";
    expect(services).toContain("Wikivoyage or Wikipedia");
    expect(services).toContain("Open-Meteo");
    expect(services).toContain("Frankfurter");
    expect(services).toContain(
      "the place's map position, dates, a currency code or the title of its page",
    );
    expect(services).toContain("never your words or your trip");
    expect((document.getElementById("kept") as HTMLElement).textContent).toContain(
      "the place you choose and the facts shown about it",
    );
  });

  it("names what the travel guide lookups receive, and that the question stays", () => {
    render(<Privacy />);
    const guides = (document.getElementById("guides")?.textContent ?? "").replace(/\s+/g, " ");
    // The owner's wording, approved on 25 Dec 2026.
    expect(guides.trim()).toBe(
      "Travel guides. When you ask about a place, Layover's own servers may ask Wikidata which " +
        "Wikivoyage guide is about it, and then ask Wikivoyage for that guide. Wikidata receives " +
        "only the place's ID in Wikidata, and Wikivoyage only the guide's title. Your question is " +
        "not sent to either: Layover searches its own copy of the guide. To choose what to quote, " +
        "the AI model reads your question and some passages from the guide.",
    );
  });

  // The owner's wording, four lines approved on 26 Dec 2026 ("Approve all four (Recommended)").
  const serviceWords = () =>
    (document.getElementById("services")?.textContent ?? "").replace(/\s+/g, " ");

  it("says what the AI model does with your messages", () => {
    render(<Privacy />);
    expect(serviceWords()).toContain(
      "which runs the AI model that reads your messages and chooses what Layover looks up and quotes.",
    );
  });

  it("says place facts are also fetched for a place you ask about", () => {
    render(<Privacy />);
    expect(serviceWords()).toContain(
      "When your trip has a place, or you ask about a place, Layover's own servers fetch facts about it:",
    );
  });

  it("says Explore's sources receive the place only, with no dates", () => {
    render(<Privacy />);
    expect(serviceWords()).toContain(
      "They receive the place's name or map position from Layover's list. They do not receive",
    );
  });

  it("says Explore reuses an answer for 24 hours, without saying it is then deleted", () => {
    render(<Privacy />);
    expect(serviceWords()).toContain(
      "Layover reuses each answer for 24 hours so that a second visit is quick",
    );
  });
});
