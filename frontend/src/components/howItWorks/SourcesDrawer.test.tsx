import { render, screen, within } from "@testing-library/react";

import { SOURCES } from "@/app/how-it-works/content";
import { expectNoEmDash } from "@/test/copy";

import { SourcesDrawer } from "./SourcesDrawer";

describe("SourcesDrawer", () => {
  it("lists every source", () => {
    const { container } = render(<SourcesDrawer sources={SOURCES} />);
    const details = container.querySelector("details")!;
    expect(details).not.toHaveAttribute("open");
    const headings = within(details).getAllByRole("heading", { level: 3 });
    expect(headings).toHaveLength(SOURCES.length);
    for (const source of SOURCES) {
      expect(screen.getByRole("link", { name: source.name })).toHaveAttribute("href", source.href);
      expect(screen.getByText(source.gives)).toBeInTheDocument();
      expect(screen.getByText(source.terms)).toBeInTheDocument();
    }
    expect(screen.getAllByText("Gives")).toHaveLength(SOURCES.length);
    expect(screen.getAllByText("Terms")).toHaveLength(SOURCES.length);
    expect(screen.getByText(/checked between 19 Nov and 22 Dec 2026/)).toBeInTheDocument();
    expectNoEmDash(container);
  });

  it("the count is the number of sources", () => {
    // The first two of SOURCES: the summary counts the list it is given, so no number is typed in the page.
    const two = SOURCES.slice(0, 2);
    render(<SourcesDrawer sources={two} />);
    expect(screen.getByText("See all 2 data sources & licences")).toBeInTheDocument();
  });
});
