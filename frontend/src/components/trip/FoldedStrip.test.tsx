import { fireEvent, render, screen } from "@testing-library/react";

import { BriefSummary } from "../widgets/BriefSummary";
import { ComparisonTable } from "../widgets/ComparisonTable";
import { sampleOf, TEST_NOW } from "../widgets/testing";
import { FoldedStrip } from "./FoldedStrip";

beforeAll(() => {
  vi.useFakeTimers({ toFake: ["Date"] });
  vi.setSystemTime(TEST_NOW);
});
afterAll(() => vi.useRealTimers());

describe("FoldedStrip", () => {
  it("is a disclosure with aria-expanded", async () => {
    render(
      <FoldedStrip id="brief" label="Brief" summary="From Manchester" action="Edit">
        <p>the widget</p>
      </FoldedStrip>,
    );
    const button = screen.getByRole("button", { name: /Brief/ });
    expect(button).toHaveAttribute("aria-expanded", "false");
    expect(screen.queryByText("the widget")).not.toBeInTheDocument();
    expect(screen.getByText("From Manchester")).toBeInTheDocument();
    fireEvent.click(button);
    expect(button).toHaveAttribute("aria-expanded", "true");
    expect(screen.getByText("the widget")).toBeInTheDocument();
    fireEvent.click(button);
    expect(button).toHaveAttribute("aria-expanded", "false");
  });

  it("is named by its label and its visible action word, and described by its summary", () => {
    render(
      <FoldedStrip id="compare" label="Compare" summary="Compared 3 places" action="Show">
        <p>w</p>
      </FoldedStrip>,
    );
    expect(screen.getByRole("heading", { name: /^Compare/ })).toBeInTheDocument();
    const button = screen.getByRole("button", { name: "Compare, Show" });
    expect(button).toHaveAccessibleDescription("Compared 3 places");
    fireEvent.click(button);
    expect(screen.getByRole("button", { name: "Compare, Hide" })).toBeInTheDocument();
  });

  it("is the section's heading, so the index can focus it", () => {
    render(
      <FoldedStrip id="compare" label="Compare" summary="x" action="Show">
        <p>w</p>
      </FoldedStrip>,
    );
    const heading = screen.getByRole("heading", { level: 2, name: /Compare/ });
    expect(heading).toHaveAttribute("id", "compare-title");
    expect(heading).toHaveAttribute("tabindex", "-1");
    expect(heading.closest("section")).toHaveAttribute("id", "compare");
  });

  it("Edit opens the full brief widget", async () => {
    const brief = await sampleOf("brief_summary", "waiting");
    render(
      <FoldedStrip id="brief" label="Brief" summary="summary" action="Edit">
        <BriefSummary widget={brief} />
      </FoldedStrip>,
    );
    expect(screen.queryByRole("button", { name: "Edit brief" })).not.toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: /Brief/ }));
    expect(screen.getByRole("button", { name: "Edit brief" })).toBeInTheDocument();
  });

  it("Show opens the comparison with its Choose buttons", async () => {
    const table = await sampleOf("comparison_table", "filled");
    render(
      <FoldedStrip id="compare" label="Compare" summary="Compared 3 places" action="Show">
        <ComparisonTable widget={table} />
      </FoldedStrip>,
    );
    expect(screen.queryByRole("button", { name: /^Choose/ })).not.toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: /Compare/ }));
    expect(screen.getAllByRole("button", { name: /^Choose/ }).length).toBeGreaterThan(0);
  });

  it("hides the widget's own title once the strip's heading names the section", async () => {
    const table = await sampleOf("comparison_table", "filled");
    render(
      <FoldedStrip id="compare" label="Compare" summary="x" action="Show">
        <ComparisonTable widget={table} />
      </FoldedStrip>,
    );
    fireEvent.click(screen.getByRole("button", { name: /^Compare/ }));
    const title = document.querySelector("[data-widget-title]")!;
    // Still in the page for screen readers, but visually hidden by the strip's wrapper.
    expect(title).toBeInTheDocument();
    expect(title.closest("[hidden], .\\[\\&_\\[data-widget-title\\]\\]\\:sr-only")).not.toBeNull();
  });

  it("its button is a 44 px target on its own, not only through the stretched row", () => {
    render(
      <FoldedStrip id="brief" label="Brief" summary="x" action="Edit">
        <p>w</p>
      </FoldedStrip>,
    );
    expect(screen.getByRole("button").className).toMatch(/min-h-11.*min-w-11|min-w-11.*min-h-11/);
  });
});
