import { fireEvent, render, screen } from "@testing-library/react";
import { useState } from "react";

import { PeekBar, snapHeight, TripSheet, type SheetHeight } from "./TripSheet";

function Harness({ factsReady }: { factsReady?: number }) {
  const [height, setHeight] = useState<SheetHeight>("half");
  return (
    <TripSheet
      height={height}
      onHeightChange={setHeight}
      peek={<PeekBar name="Lisbon, May" factsReady={factsReady} onOpen={() => setHeight("half")} />}
    >
      <p>the panel</p>
    </TripSheet>
  );
}
const sheet = () => document.querySelector("[data-sheet]")!;

describe("TripSheet", () => {
  it("starts at half", () => {
    render(
      <TripSheet peek={<p>peek</p>}>
        <p>the panel</p>
      </TripSheet>,
    );
    expect(sheet()).toHaveAttribute("data-sheet", "half");
  });

  it("the buttons step through peek, half and full", () => {
    render(<Harness factsReady={8} />);
    const more = screen.getByRole("button", { name: "Show more" });
    const less = screen.getByRole("button", { name: "Show less" });
    fireEvent.click(more);
    expect(sheet()).toHaveAttribute("data-sheet", "full");
    expect(more).toBeDisabled();
    fireEvent.click(less);
    expect(sheet()).toHaveAttribute("data-sheet", "half");
    fireEvent.click(less);
    expect(sheet()).toHaveAttribute("data-sheet", "peek");
    expect(less).toBeDisabled();
    fireEvent.click(more);
    expect(sheet()).toHaveAttribute("data-sheet", "half");
  });

  it("the buttons are 44 px targets", () => {
    render(<Harness />);
    for (const name of ["Show more", "Show less"]) {
      expect(screen.getByRole("button", { name }).className).toMatch(/size-11/);
    }
  });

  it("the peek bar shows the trip, its ready facts and Open your trip, and Open your trip opens to half", () => {
    render(<Harness factsReady={8} />);
    fireEvent.click(screen.getByRole("button", { name: "Show less" }));
    expect(screen.getByText("Lisbon, May")).toBeInTheDocument();
    expect(screen.getByText("8 facts ready · Tap to view details")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Open your trip" }));
    expect(sheet()).toHaveAttribute("data-sheet", "half");
    expect(screen.queryByText("Lisbon, May")).not.toBeInTheDocument();
  });

  it("the peek bar of a trip with no facts names only the trip", () => {
    render(<Harness />);
    fireEvent.click(screen.getByRole("button", { name: "Show less" }));
    expect(screen.getByText("Lisbon, May")).toBeInTheDocument();
    expect(screen.queryByText(/facts? ready/)).not.toBeInTheDocument();
    expect(screen.queryByText(/Tap to view details/)).not.toBeInTheDocument();
    expect(screen.queryByText(/\b0\b/)).not.toBeInTheDocument();
  });

  it("says 1 fact ready, not 1 facts", () => {
    render(<PeekBar name="Lisbon, May" factsReady={1} onOpen={() => {}} />);
    expect(screen.getByText("1 fact ready · Tap to view details")).toBeInTheDocument();
  });

  it("keeps the panel out of reach while it is at peek, and in reach at half and full", () => {
    render(<Harness factsReady={2} />);
    const content = screen.getByText("the panel").closest("[data-sheet-content]")!;
    expect(content).not.toHaveAttribute("inert");
    fireEvent.click(screen.getByRole("button", { name: "Show less" }));
    expect(content).toHaveAttribute("inert");
  });

  it("the full height stops above the credit", () => {
    render(<Harness />);
    // Full leaves this much map above the sheet: room for the credit and the map's top controls.
    expect(sheet().className).toContain("max-h-[calc(100%-var(--sheet-strip))]");
  });

  it("uses the sheet duration token", () => {
    render(<Harness />);
    expect(sheet().className).toContain("duration-(--duration-sheet)");
    expect(sheet().className).toContain("motion-safe:transition-[height]");
  });

  it("has a drag handle that is not a button for keyboards, which use the buttons", () => {
    render(<Harness />);
    const handle = document.querySelector("[data-sheet-handle]")!;
    expect(handle).toHaveAttribute("aria-hidden", "true");
    expect(handle.className).toContain("touch-none");
  });
});

describe("snapHeight", () => {
  // Working: with a 800 px frame and 16 px text, peek is 6.5 rem = 104 px, half is 58% of 800 =
  // 464 px, full is 800 - 5 rem (80 px) = 720 px. The nearest of the three wins.
  const frame = 800;
  const rem = 16;
  it.each([
    [90, "peek"],
    [200, "peek"],
    [300, "half"],
    [464, "half"],
    [560, "half"],
    [600, "full"],
    [700, "full"],
    [720, "full"],
  ] as const)("a drag released at %i px snaps to %s", (px, expected) => {
    expect(snapHeight(px, frame, rem)).toBe(expected);
  });
});
