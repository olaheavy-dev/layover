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
});
