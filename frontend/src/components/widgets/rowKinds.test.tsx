import { ROW_KINDS, Widget } from "./Widget";
import { renderRow, sampleStates, sampleOf } from "./testing";
import { render } from "@testing-library/react";

// Every kind that has a row draws a row in every sample state, so no state falls back to a card
// or to nothing in the trip panel.
describe("every row kind", () => {
  for (const kind of ROW_KINDS) {
    it(`${kind} draws a row in every sample state`, async () => {
      const states = await sampleStates(kind);
      expect(states.length).toBeGreaterThan(0);
      for (const state of states) {
        const widget = await sampleOf(kind as never, state);
        const { unmount } = renderRow(<Widget widget={widget} variant="row" />);
        unmount();
      }
    });
  }

  it("time_difference stays a card, whatever variant is asked for", async () => {
    const widget = await sampleOf("time_difference", "filled");
    const { container } = render(<Widget widget={widget} variant="row" />);
    expect(container.querySelector("[data-fact-row]")).toBeNull();
    expect(container.querySelector("[data-widget]")).not.toBeNull();
  });
});
