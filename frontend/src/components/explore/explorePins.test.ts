import { explorePins } from "./explorePins";
import { result, sight, venue } from "./fixtures";

describe("explorePins", () => {
  it("makes a pin for each venue and sight with a position", () => {
    const pins = explorePins(result(), "all");
    expect(pins.map((p) => [p.kind, p.name])).toEqual([
      ["dining", "Sample Taberna"],
      ["dining", "Sample Cafe"],
      ["sight", "Sample Castle"],
      ["sight", "Sample Museum"],
    ]);
  });

  it("narrows with the filter, the same as the cards", () => {
    expect(explorePins(result(), "dining").every((p) => p.kind === "dining")).toBe(true);
    expect(explorePins(result(), "sights").every((p) => p.kind === "sight")).toBe(true);
    // Events are not offered yet: that filter gives nothing.
    expect(explorePins(result(), "events")).toEqual([]);
  });

  it("no position, no pin (never 0, 0)", () => {
    const base = result();
    const broken = {
      ...base,
      dining: {
        ...base.dining,
        venues: [venue({ position: { lat: Number.NaN, lon: 3 } }), venue({ osm_id: "node/5" })],
      },
      sights: { ...base.sights, sights: [sight({ position: { lat: 1, lon: Number.NaN } })] },
    };
    const pins = explorePins(broken, "all");
    expect(pins).toHaveLength(1);
    expect(pins.some((p) => p.lat === 0 && p.lon === 0)).toBe(false);
  });

  it("gives no pins for a failed section", () => {
    const base = result();
    const failed = { ...base, dining: { ...base.dining, state: "error" as const, venues: [] } };
    expect(explorePins(failed, "dining")).toEqual([]);
  });
});
