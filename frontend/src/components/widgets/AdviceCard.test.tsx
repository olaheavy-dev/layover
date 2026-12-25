import { fireEvent, render, screen, within } from "@testing-library/react";

import { AdviceCard } from "./AdviceCard";
import { renderRow, sampleOf, sampleStates, TEST_NOW, errorBox, cachedAges } from "./testing";

beforeAll(() => {
  vi.useFakeTimers({ toFake: ["Date"] });
  vi.setSystemTime(TEST_NOW);
});
afterAll(() => vi.useRealTimers());

// Source: schemas/samples/widgets/advice_card (Portugal, updated 2026-11-12, captured 17 Nov 2026
// so 1 day old at TEST_NOW, 18 Nov 2026). Decision 0011 rule 6: always the FCDO link and its date.
describe("AdviceCard", () => {
  it("is tested against every sample state", async () => {
    expect((await sampleStates("advice_card")).sort()).toEqual([
      "error",
      "filled",
      "loading",
      "not_known",
    ]);
  });

  it("filled: the title, the update date, the FCDO link and the cached label", async () => {
    render(<AdviceCard widget={await sampleOf("advice_card", "filled")} />);
    expect(screen.getByRole("heading", { name: "Travel advice" })).toBeInTheDocument();
    expect(screen.getByText("FCDO travel advice: Portugal")).toBeInTheDocument();
    expect(screen.getByText("Updated 12 Nov 2026")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /Read the FCDO advice for Portugal/ })).toHaveAttribute(
      "href",
      "https://www.gov.uk/foreign-travel-advice/portugal",
    );
    expect(cachedAges(screen)).toContain("1 day old");
    expect(screen.getByText("Layover’s copy")).toBeInTheDocument();
    expect(screen.getByText("FCDO, gov.uk")).toBeInTheDocument();
  });

  it("filled with no update date still links, and says the date is Not known", async () => {
    const widget = { ...(await sampleOf("advice_card", "filled")), updated_on: null };
    const spy = vi.spyOn(console, "error").mockImplementation(() => {});
    render(<AdviceCard widget={widget} />);
    // No <div> inside a <p> (React logs this as a hydration error).
    expect(spy).not.toHaveBeenCalled();
    spy.mockRestore();
    expect(screen.queryByText(/^Updated/)).not.toBeInTheDocument();
    expect(screen.getByText("Not known")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /Read the FCDO advice/ })).toBeInTheDocument();
  });

  it("keeps Layover's copy beside the source label in the closed row", async () => {
    renderRow(<AdviceCard variant="row" widget={await sampleOf("advice_card", "filled")} />);
    expect(screen.getByText("Layover’s copy")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /Hide details/ })).not.toBeInTheDocument();
  });

  it("never calls the destination safe", async () => {
    const { container } = render(<AdviceCard widget={await sampleOf("advice_card", "filled")} />);
    expect(container.textContent?.toLowerCase()).not.toMatch(/\bsafe/);
  });

  it("error: the link still shows, no date", async () => {
    render(<AdviceCard widget={await sampleOf("advice_card", "error")} />);
    expect(
      screen.getByText("Layover could not read it just now. The FCDO page is still there."),
    ).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /Read the FCDO advice for Portugal/ })).toHaveAttribute(
      "href",
      "https://www.gov.uk/foreign-travel-advice/portugal",
    );
    expect(screen.queryByText(/^Updated/)).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Try again" })).toBeNull();
    expect(within(errorBox()).getByText("Unavailable")).toBeInTheDocument();
  });

  it("not_known: the reason and the link to the FCDO index", async () => {
    render(<AdviceCard widget={await sampleOf("advice_card", "not_known")} />);
    expect(screen.getByText("Not known")).toBeInTheDocument();
    expect(
      screen.getByText("Layover has no FCDO travel advice page for this place"),
    ).toBeInTheDocument();
    expect(
      screen.getByRole("link", { name: /Find a country on the FCDO travel advice index/ }),
    ).toHaveAttribute("href", "https://www.gov.uk/foreign-travel-advice");
    expect(screen.queryByText(/^Updated/)).not.toBeInTheDocument();
  });

  it("loading: a busy status", async () => {
    render(<AdviceCard widget={await sampleOf("advice_card", "loading")} />);
    expect(screen.getByRole("status")).toHaveTextContent("Loading Travel advice");
  });

  it("falls back to the FCDO index when the address is not http(s)", async () => {
    const widget = {
      ...(await sampleOf("advice_card", "filled")),
      fcdo_url: "javascript:alert(1)",
    };
    render(<AdviceCard widget={widget} />);
    expect(screen.getByRole("link", { name: /Read the FCDO advice for Portugal/ })).toHaveAttribute(
      "href",
      "https://www.gov.uk/foreign-travel-advice",
    );
  });

  it("no footer note in error or not_known", async () => {
    for (const state of ["error", "not_known"] as const) {
      const { container, unmount } = render(
        <AdviceCard widget={await sampleOf("advice_card", state)} />,
      );
      expect(screen.queryByText("Layover’s copy")).toBeNull();
      expect(container.querySelector("footer")).not.toHaveTextContent("Layover’s copy");
      unmount();
    }
  });
});

// Source: schemas/samples/widgets/advice_card (Portugal, FCDO page updated 12 Nov 2026).
describe("AdviceCard as a fact row", () => {
  it("row variant keeps the figure and its source label", async () => {
    renderRow(<AdviceCard variant="row" widget={await sampleOf("advice_card", "filled")} />);
    expect(screen.getByRole("heading", { level: 3, name: "Travel advice" })).toBeInTheDocument();
    expect(screen.getByText("FCDO travel advice: Portugal")).toBeInTheDocument();
    expect(screen.getByText("Updated 12 Nov 2026")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "FCDO, gov.uk" })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /Read the FCDO advice for Portugal/ })).toHaveAttribute(
      "href",
      "https://www.gov.uk/foreign-travel-advice/portugal",
    );
  });

  it("never calls the destination safe", async () => {
    const { container } = renderRow(
      <AdviceCard variant="row" widget={await sampleOf("advice_card", "filled")} />,
    );
    expect(container.textContent?.toLowerCase()).not.toMatch(/\bsafe/);
  });

  it("a row with no update date says the date is not known, never an invented one", async () => {
    const widget = { ...(await sampleOf("advice_card", "filled")), updated_on: null };
    renderRow(<AdviceCard variant="row" widget={widget} />);
    expect(screen.getByText("Not known")).toBeInTheDocument();
    expect(screen.queryByText(/^Updated /)).not.toBeInTheDocument();
  });

  it("the error row says Unavailable and keeps the GOV.UK link", async () => {
    renderRow(<AdviceCard variant="row" widget={await sampleOf("advice_card", "error")} />);
    expect(screen.getAllByText("Unavailable").length).toBeGreaterThan(0);
    expect(screen.getByRole("link", { name: /Read the FCDO advice for Portugal/ })).toHaveAttribute(
      "href",
      "https://www.gov.uk/foreign-travel-advice/portugal",
    );
  });

  it("the not_known row says Not known and keeps the FCDO index link", async () => {
    renderRow(<AdviceCard variant="row" widget={await sampleOf("advice_card", "not_known")} />);
    expect(screen.getByText("Not known")).toBeInTheDocument();
    expect(
      screen.getByText("Layover has no FCDO travel advice page for this place"),
    ).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /FCDO travel advice index/ })).toHaveAttribute(
      "href",
      "https://www.gov.uk/foreign-travel-advice",
    );
  });

  it("opens the full card in place", async () => {
    renderRow(<AdviceCard variant="row" widget={await sampleOf("advice_card", "filled")} />);
    fireEvent.click(screen.getByRole("button", { name: "Show details Travel advice" }));
    const card = document.querySelector<HTMLElement>("[data-widget]")!;
    expect(within(card).getByText("Layover’s copy")).toBeInTheDocument();
  });
});

// The lines are the owner's wording (25 Dec 2026), written by the server from the page's alert
// status; here Saudi Arabia's two, "all travel" first.
describe("AdviceCard, what FCDO advises against", () => {
  const LINES = [
    "FCDO advises against all travel to parts of Saudi Arabia.",
    "FCDO advises against all but essential travel to parts of Saudi Arabia.",
  ];

  async function warned() {
    return { ...(await sampleOf("advice_card", "filled")), warnings: LINES, has_map: true };
  }

  const inOrder = (first: Element, then: Element) =>
    Boolean(first.compareDocumentPosition(then) & Node.DOCUMENT_POSITION_FOLLOWING);

  it("the card shows each line above the link", async () => {
    render(<AdviceCard widget={await warned()} />);
    const [all, essential] = LINES.map((line) => screen.getByText(line));
    const link = screen.getByRole("link", { name: /Read the FCDO advice/ });
    expect(inOrder(all!, essential!)).toBe(true);
    expect(inOrder(essential!, link)).toBe(true);
  });

  it("the closed row shows the lines too", async () => {
    renderRow(<AdviceCard variant="row" widget={await warned()} />);
    expect(screen.queryByRole("button", { name: /Hide details/ })).not.toBeInTheDocument();
    for (const line of LINES) expect(screen.getByText(line)).toBeVisible();
    const link = screen.getByRole("link", { name: /Read the FCDO advice/ });
    expect(inOrder(screen.getByText(LINES[0]!), link)).toBe(true);
  });

  it("says when the official page has a map, with its link", async () => {
    render(<AdviceCard widget={await warned()} />);
    expect(screen.getByRole("link", { name: /GOV\.UK's page also has a map\./ })).toHaveAttribute(
      "href",
      "https://www.gov.uk/foreign-travel-advice/portugal",
    );
  });

  it("says nothing of warnings or a map when there are none", async () => {
    const { container } = render(<AdviceCard widget={await sampleOf("advice_card", "filled")} />);
    expect(container.textContent).not.toMatch(/advises against|has a map/);
  });
});
