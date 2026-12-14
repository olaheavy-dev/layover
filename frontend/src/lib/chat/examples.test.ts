import { EXAMPLE_PROMPTS } from "./examples";

describe("EXAMPLE_PROMPTS", () => {
  it("lists the four approved prompts in order, with the UK example", () => {
    expect(EXAMPLE_PROMPTS).toEqual([
      { text: "Somewhere warm in May, not sure where", icon: "sun" },
      { text: "A weekend in Edinburgh, food and sights", icon: "map-pin" },
      { text: "Do I need a visa for Turkey?", icon: "shield-alert" },
      { text: "Cheapest flights from Bristol in March", icon: "plane" },
    ]);
  });
});
