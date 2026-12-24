import { fireEvent, render, screen, within } from "@testing-library/react";

import { expectNoEmDash } from "@/test/copy";

import { TraceRow } from "./TraceRow";

const source = (name: string, status = "live") => ({
  name,
  label: { status, source: name, date_kind: "released" } as never,
});

describe("TraceRow", () => {
  it("renders nothing with no sources", () => {
    const { container } = render(<TraceRow sources={[]} />);
    expect(container).toBeEmptyDOMElement();
  });

  it("says 4 checks for four sources, with their names", () => {
    render(
      <TraceRow
        sources={["Travelpayouts", "Open-Meteo", "FCDO", "Wikivoyage"].map((n) => source(n))}
      />,
    );
    expect(screen.getByText(/^4 checks/)).toBeInTheDocument();
    expect(screen.getByText(/Travelpayouts, Open-Meteo, FCDO/)).toBeInTheDocument();
  });

  it("says 1 check, not 1 checks", () => {
    render(<TraceRow sources={[source("Frankfurter")]} />);
    expect(screen.getByText(/^1 check\b/)).toBeInTheDocument();
    expect(screen.queryByText(/1 checks/)).not.toBeInTheDocument();
  });

  it("Show lists each source with its label", () => {
    render(<TraceRow sources={[source("Frankfurter"), source("Open-Meteo", "cached")]} />);
    const button = screen.getByRole("button", { name: /Show/ });
    expect(button).toHaveAttribute("aria-expanded", "false");
    expect(screen.queryByRole("list")).not.toBeInTheDocument();
    fireEvent.click(button);
    expect(button).toHaveAttribute("aria-expanded", "true");
    const items = within(screen.getByRole("list")).getAllByRole("listitem");
    expect(items).toHaveLength(2);
    expect(items[0]).toHaveTextContent("Live");
    expect(items[0]).toHaveTextContent("Frankfurter");
    expect(items[1]).toHaveTextContent("Cached");
  });

  it("an Unavailable source shows its Unavailable label", () => {
    render(<TraceRow sources={[source("FCDO", "unavailable")]} />);
    fireEvent.click(screen.getByRole("button", { name: /Show/ }));
    expect(within(screen.getByRole("list")).getByText("Unavailable")).toBeInTheDocument();
  });

  it("a web search is counted apart from checks", () => {
    render(
      <TraceRow
        sources={[source("Travelpayouts", "cached"), source("Example Travel Blog", "web_search")]}
      />,
    );
    expect(screen.getByText(/^1 check\b/)).toBeInTheDocument();
    expect(screen.getByText(/1 web search\b/)).toBeInTheDocument();
  });

  it("a web-only reply says 1 web search and never check", () => {
    render(<TraceRow sources={[source("Example Travel Blog", "web_search")]} />);
    const row = screen.getByRole("button", { name: /Show/ });
    expect(row).toHaveTextContent("1 web search");
    expect(row).not.toHaveTextContent(/check/i);
  });

  it("a mixed reply counts both, with the plural for more than one web search", () => {
    render(
      <TraceRow
        sources={[
          source("Frankfurter"),
          source("Open-Meteo"),
          source("Blog A", "web_search"),
          source("Blog B", "web_search"),
        ]}
      />,
    );
    const row = screen.getByRole("button", { name: /Show/ });
    expect(row).toHaveTextContent("2 checks");
    expect(row).toHaveTextContent("2 web searches");
  });

  it("Show keeps the web label on each web result source", () => {
    render(<TraceRow sources={[source("Blog A", "web_search")]} />);
    fireEvent.click(screen.getByRole("button", { name: /Show/ }));
    expect(
      within(screen.getByRole("list")).getByText(/From a web search, not checked by Layover/),
    ).toBeInTheDocument();
  });
});

describe("TraceRow pending pill", () => {
  it("the pending pill shows while streaming and goes at the end", () => {
    const { container, rerender } = render(<TraceRow sources={[]} pending />);
    expect(screen.getByRole("status")).toHaveTextContent("Layover is answering…");
    expect(container.textContent).not.toContain("Checking fares");
    // The dot pulses only through `motion-ok:` (so never under reduced motion), on a token timing.
    const dot = container.querySelector('[aria-hidden="true"]')!;
    expect(dot.className).toContain("motion-ok:animate-[pending-pulse_calc(var(--duration-slow)");
    expect(dot.className).not.toMatch(/(^|\s)animate-/);
    expectNoEmDash(container);
    rerender(<TraceRow sources={[]} pending={false} />);
    expect(screen.queryByRole("status")).not.toBeInTheDocument();
    expect(container).toBeEmptyDOMElement();
  });

  it("Show also lists what was looked up to answer", () => {
    render(<TraceRow sources={[source("Frankfurter")]} checked={["Checked money in Lisbon"]} />);
    expect(screen.queryByText("Checked money in Lisbon")).not.toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: /Show/ }));
    expect(screen.getByText("Checked money in Lisbon")).toBeInTheDocument();
  });
});
