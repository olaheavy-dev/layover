import { render, screen, within } from "@testing-library/react";

import type { SampleWidget } from "@/lib/samples";
import { getSampleWidgets } from "@/lib/samples";

import { TEST_NOW } from "./testing";
import { Widget } from "./Widget";

beforeAll(() => {
  vi.useFakeTimers({ toFake: ["Date"] });
  vi.setSystemTime(TEST_NOW);
});
afterAll(() => vi.useRealTimers());

describe("Widget", () => {
  it("shows Not known for a kind it does not know, and does not throw", () => {
    const unknown = {
      kind: "teleporter",
      state: "filled",
      sources: [],
    } as unknown as SampleWidget["widget"];
    expect(() => render(<Widget widget={unknown} />)).not.toThrow();
    expect(screen.getByText("Not known")).toBeInTheDocument();
    expect(screen.getByText("This part of the trip can't be shown")).toBeInTheDocument();
  });

  it("every kind shows Source: Not known when sources are empty", async () => {
    // Every kind with a filled sample, with its sources taken away. The kinds that show no outside
    // value (the brief, the choices and the offer to plan around a place) have no sources to miss, so they are listed by name.
    const NO_SOURCES = ["brief_summary", "choices", "not_known", "place_offer"];
    const filled = (await getSampleWidgets()).filter(
      (sample) => sample.state === "filled" && !NO_SOURCES.includes(sample.kind),
    );
    expect(filled.length).toBeGreaterThanOrEqual(18);
    for (const sample of filled) {
      // A fare card's fare carries its own label (the contract needs one), so the card with no
      // fare is the one that has nothing to name.
      const base = sample.kind === "fare_card" ? { ...sample.widget, fare: null } : sample.widget;
      const widget = { ...base, sources: [] } as SampleWidget["widget"];
      const { container, unmount } = render(<Widget widget={widget} />);
      const footers = Array.from(container.querySelectorAll("footer"));
      const notes = footers.flatMap((footer) => within(footer).queryAllByText("Source: Not known"));
      expect(notes, `${sample.kind} shows Source: Not known once in its footer`).toHaveLength(1);
      unmount();
    }
  });
});
