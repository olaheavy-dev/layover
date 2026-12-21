import { fireEvent, render, screen, within } from "@testing-library/react";
import { vi } from "vitest";

import { expectNoEmDash } from "@/test/copy";

import { ExploreSections } from "./ExploreSections";
import { UNAVAILABLE, result } from "./fixtures";
import { cachedAges } from "@/components/widgets/testing";

const noop = () => {};
function view(data = result(), extra: Partial<React.ComponentProps<typeof ExploreSections>> = {}) {
  return render(
    <ExploreSections
      result={data}
      filter="all"
      selectedId={null}
      onSelect={noop}
      onRetry={noop}
      {...extra}
    />,
  );
}

describe("ExploreSections", () => {
  it("a failed section shows its banner and keeps the others", () => {
    const base = result();
    const onRetry = vi.fn();
    const { container } = view(
      { ...base, dining: { ...base.dining, state: "error", venues: [], sources: [UNAVAILABLE] } },
      { onRetry },
    );
    const alert = screen.getByRole("alert");
    expect(alert).toHaveTextContent("Dining unavailable right now");
    expect(within(alert).getByText("Unavailable")).toBeInTheDocument();
    // Sights stay.
    expect(screen.getByRole("heading", { level: 3, name: "Sample Castle" })).toBeInTheDocument();
    // A failure is never "0 places".
    expect(container.textContent).not.toMatch(/\b0 places|no places to eat/i);
    const retry = screen.getByRole("button", { name: "Try again" });
    expect(retry.className).toMatch(/min-h-11/);
    fireEvent.click(retry);
    expect(onRetry).toHaveBeenCalledWith("dining");
    expectNoEmDash(container);
  });

  it("an empty section names its source and shows no number", () => {
    const base = result();
    const { container } = view({
      ...base,
      dining: { ...base.dining, state: "empty", venues: [] },
      sights: { ...base.sights, state: "empty", sights: [] },
    });
    expect(screen.getByText("OpenStreetMap lists no places to eat here.")).toBeInTheDocument();
    expect(screen.getByText("OpenStreetMap lists no sights here.")).toBeInTheDocument();
    expect(container.textContent).not.toMatch(/\b0\b/);
  });

  it("an empty dining section shows its source label, Cached with its age", () => {
    const base = result();
    const cached = {
      status: "cached" as const,
      source: "OpenStreetMap",
      source_url: "https://www.openstreetmap.org/copyright",
      captured_at: "2026-12-12T10:00:00Z",
      date_kind: "released" as const,
    };
    view(
      { ...base, dining: { ...base.dining, state: "empty", venues: [], sources: [cached] } },
      { filter: "dining" },
    );
    expect(screen.getByText("OpenStreetMap lists no places to eat here.")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "OpenStreetMap" })).toBeInTheDocument();
    // Captured on 12 Dec 2026 and read later, so SourceLabel gives a whole number of days.
    expect(cachedAges(screen)).toEqual([
      expect.stringMatching(/^(\d+ days? old|less than a day old)$/),
    ]);
  });

  it("an empty sights section shows its source label", () => {
    const base = result();
    view({ ...base, sights: { ...base.sights, state: "empty", sights: [] } }, { filter: "sights" });
    expect(screen.getByText("OpenStreetMap lists no sights here.")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "OpenStreetMap" })).toBeInTheDocument();
    expect(screen.getByText("Live")).toBeInTheDocument();
  });

  it("a place with no map position gives the reason and no Try again", () => {
    const base = result();
    const reason = "Layover has no map position for this place";
    view({
      ...base,
      unavailable_reason: reason,
      dining: { ...base.dining, state: "error", venues: [], sources: [UNAVAILABLE] },
      sights: { ...base.sights, state: "error", sights: [], sources: [UNAVAILABLE] },
    });
    expect(screen.getAllByText(reason)).toHaveLength(2);
    expect(screen.queryByRole("button", { name: "Try again" })).not.toBeInTheDocument();
  });

  it("shows only the filtered section", () => {
    view(result(), { filter: "sights" });
    expect(screen.queryByRole("heading", { level: 2, name: "Dining" })).not.toBeInTheDocument();
    expect(screen.getByRole("heading", { level: 2, name: "Sights" })).toBeInTheDocument();
  });

  it("a card and its id select each other", () => {
    const onSelect = vi.fn();
    view(result(), { onSelect, selectedId: "sight:node/9" });
    expect(
      screen.getByRole("heading", { level: 3, name: "Sample Castle" }).closest("li"),
    ).toHaveAttribute("aria-current", "true");
    fireEvent.click(screen.getByRole("button", { name: /Sample Cafe/ }));
    expect(onSelect).toHaveBeenCalledWith("dining:node/2");
  });

  it("disables Try again while a retry runs", () => {
    const base = result();
    view(
      { ...base, sights: { ...base.sights, state: "error", sights: [], sources: [UNAVAILABLE] } },
      { retrying: ["sights"] },
    );
    expect(screen.getByRole("button", { name: "Trying again" })).toBeDisabled();
  });
});
