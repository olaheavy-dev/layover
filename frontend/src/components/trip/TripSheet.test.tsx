import { readFileSync } from "node:fs";
import { fireEvent, render, screen } from "@testing-library/react";
import { useState } from "react";

import { dragLimits, PeekBar, snapHeight, TripSheet, type SheetHeight } from "./TripSheet";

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

  it("focus stays on a sheet button at peek and at full", () => {
    render(<Harness factsReady={8} />);
    const more = screen.getByRole("button", { name: "Show more" });
    const less = screen.getByRole("button", { name: "Show less" });
    more.focus();
    fireEvent.click(more); // half to full: Show more is now disabled
    expect(more).toBeDisabled();
    expect(less).toHaveFocus();
    fireEvent.click(less);
    fireEvent.click(less); // half to peek: Show less is now disabled
    expect(less).toBeDisabled();
    expect(more).toHaveFocus();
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
    expect(sheet().className).toContain("motion-ok:transition-[height]");
  });

  it("has a drag handle that is not a button for keyboards, which use the buttons", () => {
    render(<Harness />);
    const handle = document.querySelector("[data-sheet-handle]")!;
    expect(handle).toHaveAttribute("aria-hidden", "true");
    expect(handle.className).toContain("touch-none");
  });
});

describe("dragging the handle", () => {
  afterEach(() => {
    delete (HTMLElement.prototype as { offsetParent?: unknown }).offsetParent;
    delete (HTMLElement.prototype as { offsetHeight?: unknown }).offsetHeight;
    delete (HTMLElement.prototype as { clientHeight?: unknown }).clientHeight;
  });
  const pointer = (type: string, clientY: number) =>
    new MouseEvent(type, { clientY, bubbles: true });

  it("moves the frame's clearance with the sheet, with no snap animation, and lets go on release", () => {
    // jsdom does no layout: an 800 px frame and a sheet that starts at half (464 px).
    Object.defineProperty(HTMLElement.prototype, "offsetParent", {
      configurable: true,
      get() {
        return this.parentElement;
      },
    });
    Object.defineProperty(HTMLElement.prototype, "clientHeight", {
      configurable: true,
      get() {
        return 800;
      },
    });
    Object.defineProperty(HTMLElement.prototype, "offsetHeight", {
      configurable: true,
      get() {
        return 464;
      },
    });
    render(
      <div data-sheet-frame data-sheet="half">
        <Harness factsReady={8} />
      </div>,
    );
    const frame = document.querySelector<HTMLElement>("[data-sheet-frame]")!;
    const inner = () => frame.querySelector<HTMLElement>("[data-sheet]")!;
    const handle = document.querySelector("[data-sheet-handle]")!;
    fireEvent(handle, pointer("pointerdown", 600));
    expect(frame).toHaveAttribute("data-sheet-dragging");
    // Up 100 px: the sheet is 564 px, and the map's credit must rise with it.
    fireEvent(handle, pointer("pointermove", 500));
    expect(inner()).toHaveStyle({ height: "564px" });
    expect(frame.style.getPropertyValue("--sheet-h")).toBe("564px");
    fireEvent(handle, pointer("pointermove", 450));
    expect(frame.style.getPropertyValue("--sheet-h")).toBe("614px");
    fireEvent(handle, pointer("pointerup", 450));
    // Released: the frame's own heights are in charge again, and the drag is over.
    expect(frame.style.getPropertyValue("--sheet-h")).toBe("");
    expect(frame).not.toHaveAttribute("data-sheet-dragging");
    expect(inner().getAttribute("style") ?? "").not.toContain("height");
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

describe("dragLimits", () => {
  // Working: with an 800 px frame and 16 px text, the lowest is peek, 6.5 rem = 104 px. The strip
  // above the sheet is the larger of 5 rem (80 px) and the caption and credit's height plus 1 rem
  // (the CSS: max(var(--sheet-strip), var(--map-overlay-h) + 1rem)). With nothing measured it is
  // 80 px, so the highest is 720 px. With 120 px measured it is 120 + 16 = 136 px, so 664 px.
  it("with no caption measured, the highest is the old 5 rem strip", () => {
    expect(dragLimits(800, 16, 0)).toEqual({ lowest: 104, highest: 720 });
  });

  it("the highest leaves room for the caption and the credit, as the resting full height does", () => {
    expect(dragLimits(800, 16, 120)).toEqual({ lowest: 104, highest: 664 });
    // A small overlay never shrinks the strip below 5 rem: 40 + 16 = 56 is under 80.
    expect(dragLimits(800, 16, 40).highest).toBe(720);
  });

  it("snaps full to the same height the sheet rests at", () => {
    expect(snapHeight(664, 800, 16, 120)).toBe("full");
    expect(snapHeight(600, 800, 16, 120)).toBe("full");
  });
});

describe("the sheet's heights in globals.css", () => {
  // The drag snaps to heights worked out in TripSheet.tsx; the page draws them from globals.css.
  const css = readFileSync(`${process.cwd()}/src/app/globals.css`, "utf8");
  it("match snapHeight: peek 6.5 rem, half 58%, full leaves a 5 rem strip", () => {
    expect(css).toMatch(/data-sheet="peek"\]\s*\{\s*--sheet-h: 6\.5rem;/);
    expect(css).toMatch(/data-sheet="half"\]\s*\{\s*--sheet-h: 58%;/);
    expect(css).toMatch(/--sheet-strip: 5rem;/);
    expect(css).toMatch(
      /data-sheet="full"\]\s*\{\s*--sheet-h: calc\(100% - var\(--sheet-strip\)\);/,
    );
  });

  it("lifts the fallback credit, with the failure message in its column, above the sheet, as the live credit is", () => {
    expect(css).toMatch(
      /\[data-sheet-frame\] \[data-map-fallback\]\s*\{\s*bottom: var\(--sheet-h\);/,
    );
    // The message is in the fallback's column (BaseMap), so it needs no lift of its own.
    expect(css).not.toMatch(/\[data-sheet-frame\] \[data-map-failure\]\s*\{/);
  });
});
