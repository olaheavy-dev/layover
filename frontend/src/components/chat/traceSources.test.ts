import type { ChatWidget } from "@/lib/chat/client";

import { traceSources } from "./traceSources";

const label = (source: string, status = "live") => ({ status, source }) as never;
const widget = (kind: string, ...sources: unknown[]) =>
  ({ kind, sources }) as unknown as ChatWidget;

describe("traceSources", () => {
  it("counts each source once, in the order first seen", () => {
    const sources = traceSources([
      widget("fare_card", label("Travelpayouts", "cached")),
      widget("climate_chart", label("Open-Meteo")),
      widget("cost_estimate", label("Travelpayouts", "cached"), label("Frankfurter")),
    ]);
    expect(sources.map((s) => s.name)).toEqual(["Travelpayouts", "Open-Meteo", "Frankfurter"]);
    expect(sources[0]!.label).toEqual(label("Travelpayouts", "cached"));
  });

  it("widgets with no source add nothing", () => {
    expect(
      traceSources([
        widget("choices"),
        widget("brief_summary"),
        { kind: "booking_approval" } as unknown as ChatWidget,
      ]),
    ).toEqual([]);
  });

  it("never hides an Unavailable label behind an earlier clean one from the same source", () => {
    const sources = traceSources([
      widget("fare_card", label("Travelpayouts", "cached")),
      widget("fare_list", label("Travelpayouts", "unavailable")),
    ]);
    expect(sources).toHaveLength(1);
    expect(sources[0]!.label.status).toBe("unavailable");
  });

  it("keeps the worst label per source: unavailable, then fallback, then the oldest cached, then live", () => {
    const at = (status: string, captured_at?: string) =>
      ({ status, source: "S", captured_at }) as never;
    const worst = (...labels: unknown[]) =>
      traceSources(labels.map((label) => widget("w", label)))[0]!.label;
    // Working: the severity order is unavailable > fallback > cached > live, whichever comes first.
    expect(worst(at("live"), at("fallback"), at("cached", "2026-11-15T09:00:00Z"))).toEqual(
      at("fallback"),
    );
    expect(worst(at("fallback"), at("unavailable"), at("live"))).toEqual(at("unavailable"));
    expect(worst(at("unavailable"), at("live"))).toEqual(at("unavailable"));
    expect(worst(at("live"), at("cached", "2026-11-15T09:00:00Z"))).toEqual(
      at("cached", "2026-11-15T09:00:00Z"),
    );
    // Between two cached labels the older capture is the worse one (15 Nov is older than 17 Nov).
    expect(
      worst(at("cached", "2026-11-17T09:00:00Z"), at("cached", "2026-11-15T09:00:00Z")),
    ).toEqual(at("cached", "2026-11-15T09:00:00Z"));
    // A cached label with no capture time has an unknown age: it counts as the oldest.
    expect(worst(at("cached", "2026-11-15T09:00:00Z"), at("cached"))).toEqual(at("cached"));
  });
});
