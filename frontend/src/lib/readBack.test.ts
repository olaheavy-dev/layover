import type { components } from "@/lib/api/schema";

import { asReadBack, readBackAll } from "./readBack";

type Label = components["schemas"]["SourceLabel"];

const live: Label = {
  status: "live",
  source: "Frankfurter",
  date_kind: "released",
  captured_at: "2026-11-18T09:00:00Z",
};

describe("asReadBack", () => {
  it("turns a saved live label into cached and keeps its capture time", () => {
    // Working: a Live value was true when it was captured; read back later it is a stored copy,
    // so it is Cached (decision 0025). Nothing else changes, so captured_at is the same string.
    const result = asReadBack(live);
    expect(result).toEqual({ ...live, status: "cached" });
    expect(result.captured_at).toBe("2026-11-18T09:00:00Z");
  });

  it("does not change the label it was given", () => {
    asReadBack(live);
    expect(live.status).toBe("live");
  });

  it.each(["cached", "fallback", "unavailable", "web_search"] as const)(
    "leaves a %s label alone",
    (status) => {
      const label: Label = { ...live, status };
      expect(asReadBack(label)).toBe(label);
    },
  );
});

describe("readBackAll", () => {
  it("turns every live label inside a saved widget into cached, and nothing else", () => {
    const widget = {
      kind: "fare_card",
      title: "status is a plain word here",
      fare: { price: 100, source: live },
      sources: [live, { ...live, status: "fallback" }],
      nested: [{ deeper: { label: live } }],
    };
    const result = readBackAll(widget);
    expect(result.fare.source.status).toBe("cached");
    expect(result.sources.map((s) => s.status)).toEqual(["cached", "fallback"]);
    expect(result.nested[0]?.deeper.label.status).toBe("cached");
    expect(result.title).toBe(widget.title);
    expect(JSON.stringify(result)).not.toContain('"live"');
    // The input is not changed.
    expect(widget.fare.source.status).toBe("live");
  });

  it("leaves an object that only has a status word, with no source, alone", () => {
    const thing = { status: "live", note: "not a label" };
    expect(readBackAll(thing)).toEqual(thing);
  });
});
