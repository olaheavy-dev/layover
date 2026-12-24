import { act, fireEvent, render, screen } from "@testing-library/react";
import { Activity } from "react";

import { SectionReportContext } from "@/components/map/follow";
import { Section } from "@/components/trip/sections";

import { Canvas, readingBand, SECTION_SCROLL_MARGIN_PX } from "./Canvas";

describe("Canvas", () => {
  it("shows its sections and the section index", () => {
    render(
      <Canvas sections={["brief", "compare"]} current="brief">
        <section id="brief">Brief content</section>
      </Canvas>,
    );
    expect(screen.getByRole("region", { name: "Your trip" })).toBeInTheDocument();
    expect(screen.getByText("Brief content")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Compare" })).toBeInTheDocument();
  });

  it("marks the first section until another comes into view", () => {
    render(
      <Canvas sections={["brief", "compare"]}>
        <section id="brief">Brief content</section>
        <section id="compare">Compare content</section>
      </Canvas>,
    );
    expect(screen.getByRole("link", { name: "Brief" })).toHaveAttribute("aria-current", "true");
    expect(screen.getByRole("link", { name: "Compare" })).not.toHaveAttribute("aria-current");
  });

  it("marks the last section that crosses the reading line, as the page scrolls", () => {
    type Callback = (entries: Partial<IntersectionObserverEntry>[]) => void;
    let notify: Callback = () => {};
    vi.stubGlobal(
      "IntersectionObserver",
      class {
        constructor(callback: Callback) {
          notify = callback;
        }
        observe() {}
        disconnect() {}
      },
    );
    try {
      render(
        <Canvas sections={["brief", "compare", "days"]}>
          <section id="brief">Brief content</section>
          <section id="compare">Compare content</section>
          <section id="days">Days content</section>
        </Canvas>,
      );
      const target = (id: string) => document.getElementById(id) as Element;
      act(() => notify([{ target: target("compare"), isIntersecting: true }]));
      expect(screen.getByRole("link", { name: "Compare" })).toHaveAttribute("aria-current", "true");
      act(() => notify([{ target: target("days"), isIntersecting: true }]));
      expect(screen.getByRole("link", { name: "Days" })).toHaveAttribute("aria-current", "true");
      expect(
        screen.getAllByRole("link").filter((l) => l.hasAttribute("aria-current")),
      ).toHaveLength(1);
      // Both on the line at once: the later one in the journey wins.
      act(() =>
        notify([
          { target: target("compare"), isIntersecting: true },
          { target: target("days"), isIntersecting: false },
        ]),
      );
      expect(screen.getByRole("link", { name: "Compare" })).toHaveAttribute("aria-current", "true");
    } finally {
      vi.unstubAllGlobals();
    }
  });

  it("a leading section beside the others stays current while it crosses the line", () => {
    // The shared trip at 1024 px and wider: the place is the left column, Stay and Days the right
    // one. Both cross the reading line together while the reader is in the left column.
    type Callback = (entries: Partial<IntersectionObserverEntry>[]) => void;
    let notify: Callback = () => {};
    vi.stubGlobal(
      "IntersectionObserver",
      class {
        constructor(callback: Callback) {
          notify = callback;
        }
        observe() {}
        disconnect() {}
      },
    );
    const rect = (left: number, right: number) => ({ left, right }) as DOMRectReadOnly;
    try {
      render(
        <Canvas
          sections={["place", "stay", "days"]}
          order={["place", "stay", "days"]}
          leading="place"
        >
          <section id="place">Place content</section>
          <section id="stay">Stay content</section>
          <section id="days">Days content</section>
        </Canvas>,
      );
      const target = (id: string) => document.getElementById(id) as Element;
      const current = () =>
        screen.getAllByRole("link").filter((l) => l.hasAttribute("aria-current"));
      // Place (left, 0 to 560) and Stay (right, 576 to 1136) cross together: Place stays current.
      act(() =>
        notify([
          { target: target("place"), isIntersecting: true, boundingClientRect: rect(0, 560) },
          { target: target("stay"), isIntersecting: true, boundingClientRect: rect(576, 1136) },
        ]),
      );
      expect(current().map((l) => l.textContent)).toEqual(["Place"]);
      // Place has scrolled past: the right column's Stay is current.
      act(() =>
        notify([
          { target: target("place"), isIntersecting: false, boundingClientRect: rect(0, 560) },
        ]),
      );
      expect(current().map((l) => l.textContent)).toEqual(["Stay"]);
      // One column (a phone): the sections are stacked, so the later one still wins over Place.
      act(() =>
        notify([
          { target: target("place"), isIntersecting: true, boundingClientRect: rect(0, 358) },
          { target: target("days"), isIntersecting: true, boundingClientRect: rect(0, 358) },
        ]),
      );
      expect(current().map((l) => l.textContent)).toEqual(["Days"]);
    } finally {
      vi.unstubAllGlobals();
    }
  });

  it("an explicit current section wins over the scroll position", () => {
    render(
      <Canvas sections={["brief", "compare"]} current="compare">
        <section id="brief">Brief content</section>
        <section id="compare">Compare content</section>
      </Canvas>,
    );
    expect(screen.getByRole("link", { name: "Compare" })).toHaveAttribute("aria-current", "true");
  });

  it("shows the empty state with the honesty line and a link to How Layover works", () => {
    render(<Canvas />);
    expect(screen.getByRole("heading", { name: "Your trip" })).toBeInTheDocument();
    expect(
      screen.getByText("Your plan, prices and place facts appear here as we talk."),
    ).toBeInTheDocument();
    expect(
      screen.getByText("Every figure shows where it came from and how old it is."),
    ).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "How Layover works" })).toHaveAttribute(
      "href",
      "/how-it-works",
    );
    expect(screen.queryByRole("navigation")).not.toBeInTheDocument();
  });
});

describe("readingBand and the sections' scroll margin", () => {
  it("a short canvas still marks a section brought into view with its scroll margin", () => {
    // A section scrolled to its top sits 64 px below the canvas's top (scroll-mt-16). The band
    // must reach past that point, by more than a fraction of a pixel, at every canvas height.
    for (const height of [300, 412, 500, 639, 640, 900]) {
      const [, , bottom] = readingBand(height).split(" ");
      const end = height - Math.abs(parseInt(bottom!, 10));
      expect(end).toBeGreaterThanOrEqual(SECTION_SCROLL_MARGIN_PX + 8);
    }
    expect(SECTION_SCROLL_MARGIN_PX).toBe(64);
  });

  it("the sections really use that margin (scroll-mt-16 is 4rem = 64 px at 16 px)", () => {
    const { container } = render(
      <Section id="brief" title="Brief">
        x
      </Section>,
    );
    expect(container.querySelector("section")).toHaveClass("scroll-mt-16");
  });
});

describe("readingBand", () => {
  // Working: the band runs from 48 px (under the sticky index) to 10% of the canvas height, but is
  // never thinner than 24 px (it must end below the sections' 64 px scroll margin). The bottom margin is what is left under the band's end.
  // Source: the IntersectionObserver spec (w3c.github.io/IntersectionObserver, rootMargin): a
  // percentage is of the root's width, so the height is turned into pixels here instead.
  it.each([
    // height 650: 10% = 65, below 72 (64 px scroll margin + 8 px slack), so the band ends at 72; bottom = 650 - 72 = 578
    [650, "-48px 0px -578px 0px"],
    // height 800: 10% = 80, above 72, bottom = 800 - 80 = 720
    [800, "-48px 0px -720px 0px"],
    // height 1000: 10% = 100, bottom = 900
    [1000, "-48px 0px -900px 0px"],
    // height 400: 10% = 40, below 72, so the band ends at 72; bottom = 400 - 72 = 328
    [400, "-48px 0px -328px 0px"],
    // height 60: shorter than the band's end; bottom 0
    [60, "-48px 0px 0px 0px"],
  ])("for a canvas %i px high is %s", (height, margin) => {
    expect(readingBand(height)).toBe(margin);
  });
});

describe("Canvas index links", () => {
  function setup() {
    // jsdom has no scrollTo on elements.
    HTMLElement.prototype.scrollTo = vi.fn();
    render(
      <Canvas sections={["brief", "compare"]}>
        <section id="brief">Brief content</section>
        <section id="compare">Compare content</section>
      </Canvas>,
    );
    return screen.getByRole("link", { name: "Compare" });
  }

  it("takes over a plain click", () => {
    const link = setup();
    expect(fireEvent.click(link)).toBe(false); // false: preventDefault was called
  });

  it.each([["metaKey"], ["ctrlKey"], ["shiftKey"], ["altKey"]])(
    "leaves a click with %s to the browser",
    (modifier) => {
      const link = setup();
      expect(fireEvent.click(link, { [modifier]: true })).toBe(true);
    },
  );

  it("scrolls a section to a little below the sticky index", () => {
    const link = setup();
    const tops: Record<string, number> = { compare: 300 };
    const spy = vi.spyOn(Element.prototype, "getBoundingClientRect").mockImplementation(function (
      this: Element,
    ) {
      const height = this.tagName === "NAV" ? 45 : 0;
      return { top: tops[this.id] ?? 0, height } as DOMRect;
    });
    fireEvent.click(link);
    spy.mockRestore();
    // Working: 300 px down, less the 45 px index and 12 px of space = 243.
    expect(HTMLElement.prototype.scrollTo).toHaveBeenCalledWith({ top: 243 });
  });

  it("leaves a middle-button click to the browser", () => {
    const link = setup();
    expect(fireEvent.click(link, { button: 1 })).toBe(true);
  });
});

describe("Canvas in two columns (a leading section)", () => {
  // The shared trip from 1024 px: the place is the left column, Stay and Days the right one.
  // jsdom has no layout, so each box is given: the canvas is 600 px high, the place is tall.
  type Box = { top: number; bottom: number; left: number; right: number };
  const box = (top: number, bottom: number, left: number, right: number): Box => ({
    top,
    bottom,
    left,
    right,
  });
  let boxes: Record<string, Box>;

  function layout() {
    boxes = {
      "Your trip": box(0, 600, 0, 1136),
      place: box(-200, 1400, 0, 560),
      stay: box(120, 300, 576, 1136),
      days: box(320, 900, 576, 1136),
    };
    vi.spyOn(Element.prototype, "getBoundingClientRect").mockImplementation(function (
      this: Element,
    ) {
      const b = boxes[this.id] ?? boxes[this.getAttribute("aria-label") ?? ""] ?? box(0, 0, 0, 0);
      return {
        ...b,
        x: b.left,
        y: b.top,
        width: b.right - b.left,
        height: b.bottom - b.top,
      } as DOMRect;
    });
    HTMLElement.prototype.scrollTo = vi.fn();
  }
  function show() {
    return render(
      <Canvas
        sections={["place", "stay", "days"]}
        order={["place", "stay", "days"]}
        leading="place"
      >
        <section id="place">
          <h2 id="place-title">Place</h2>
        </section>
        <section id="stay">
          <h2 id="stay-title">Stay</h2>
        </section>
        <section id="days">
          <h2 id="days-title">Days</h2>
        </section>
      </Canvas>,
    );
  }
  const current = () =>
    screen
      .getAllByRole("link")
      .filter((l) => l.hasAttribute("aria-current"))
      .map((l) => l.textContent);
  const scrollBy = (top: number) => {
    const root = screen.getByRole("region", { name: "Your trip" });
    Object.defineProperty(root, "scrollTop", { value: top, writable: true, configurable: true });
    act(() => {
      root.dispatchEvent(new Event("scroll"));
    });
  };

  afterEach(() => {
    vi.restoreAllMocks();
    window.history.replaceState(null, "", "/");
  });

  it("an index click pins that section while any part of it is in view", () => {
    layout();
    show();
    expect(current()).toEqual(["Place"]);
    fireEvent.click(screen.getByRole("link", { name: "Stay" }));
    expect(current()).toEqual(["Stay"]);
    // A nudge of 60 px: the place column is still on the line, but Stay is still in view.
    boxes.stay = box(60, 240, 576, 1136);
    scrollBy(60);
    expect(current()).toEqual(["Stay"]);
  });

  it("releases the pin once the section has left the view", () => {
    layout();
    show();
    fireEvent.click(screen.getByRole("link", { name: "Stay" }));
    expect(current()).toEqual(["Stay"]);
    boxes.stay = box(-400, -100, 576, 1136);
    scrollBy(500);
    expect(current()).toEqual(["Place"]);
  });

  it("a section named in the URL hash on load is pinned the same way", () => {
    layout();
    window.history.replaceState(null, "", "/#days");
    show();
    expect(current()).toEqual(["Days"]);
    boxes.days = box(260, 840, 576, 1136);
    scrollBy(60);
    expect(current()).toEqual(["Days"]);
  });

  it("a hash that names no section pins nothing", () => {
    layout();
    window.history.replaceState(null, "", "/#nowhere");
    show();
    expect(current()).toEqual(["Place"]);
  });
});

describe("Canvas and the map", () => {
  it("tells the map which section is in view, and which one the traveller picked", () => {
    type Callback = (entries: Partial<IntersectionObserverEntry>[]) => void;
    let notify: Callback = () => {};
    vi.stubGlobal(
      "IntersectionObserver",
      class {
        constructor(callback: Callback) {
          notify = callback;
        }
        observe() {}
        disconnect() {}
      },
    );
    HTMLElement.prototype.scrollTo = vi.fn();
    const report = vi.fn();
    try {
      render(
        <SectionReportContext.Provider value={report}>
          <Canvas sections={["brief", "place", "stay"]}>
            <section id="brief">Brief content</section>
            <section id="place">Place content</section>
            <section id="stay">Stay content</section>
          </Canvas>
        </SectionReportContext.Provider>,
      );
      act(() => notify([{ target: document.getElementById("place")!, isIntersecting: true }]));
      expect(report).toHaveBeenLastCalledWith("place", "scroll");
      fireEvent.click(screen.getByRole("link", { name: "Stay" }));
      expect(report).toHaveBeenLastCalledWith("stay", "select");
    } finally {
      vi.unstubAllGlobals();
    }
  });

  it("works with no map listening", () => {
    render(
      <Canvas sections={["brief"]}>
        <section id="brief">Brief content</section>
      </Canvas>,
    );
    expect(screen.getByRole("link", { name: "Brief" })).toBeInTheDocument();
  });

  it("shows the section it is asked for, marks it, and leaves focus where it is", () => {
    const page = (goTo?: { id: "place"; n: number }) => (
      <>
        <button type="button">Trip</button>
        <Canvas sections={["brief", "place"]} place="Lisbon" goTo={goTo}>
          <section id="brief">Brief content</section>
          <section id="place">Place content</section>
        </Canvas>
      </>
    );
    const scrollTo = vi.fn();
    HTMLElement.prototype.scrollTo = scrollTo;
    try {
      const { rerender } = render(page());
      expect(scrollTo).not.toHaveBeenCalled();
      const tab = screen.getByRole("button", { name: "Trip" });
      tab.focus();
      rerender(page({ id: "place", n: 1 }));
      expect(scrollTo).toHaveBeenCalledTimes(1);
      expect(screen.getByRole("link", { name: "Lisbon" })).toHaveAttribute("aria-current", "true");
      expect(tab).toHaveFocus();
      // The same request again (a later render) does not scroll the traveller back.
      rerender(page({ id: "place", n: 1 }));
      expect(scrollTo).toHaveBeenCalledTimes(1);
    } finally {
      delete (HTMLElement.prototype as { scrollTo?: unknown }).scrollTo;
    }
  });

  // Next keeps a page the traveller left in a hidden Activity, and runs its effects again when they
  // come back.
  it("does not repeat an old request when the page is shown again", () => {
    const page = (mode: "visible" | "hidden") => (
      <Activity mode={mode}>
        <Canvas sections={["brief", "place"]} place="Lisbon" goTo={{ id: "place", n: 1 }}>
          <section id="brief">Brief content</section>
          <section id="place">Place content</section>
        </Canvas>
      </Activity>
    );
    const scrollTo = vi.fn();
    HTMLElement.prototype.scrollTo = scrollTo;
    try {
      const { rerender } = render(page("visible"));
      expect(scrollTo).toHaveBeenCalledTimes(1);
      rerender(page("hidden"));
      rerender(page("visible"));
      expect(scrollTo).toHaveBeenCalledTimes(1);
    } finally {
      delete (HTMLElement.prototype as { scrollTo?: unknown }).scrollTo;
    }
  });
});
