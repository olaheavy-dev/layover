import { act, renderHook } from "@testing-library/react";

import { useNearMe } from "./useNearMe";

// The town list cannot be loaded (the traveller went offline after the page loaded).
vi.mock("@/lib/nearMe/towns.json", () => {
  throw new Error("Failed to fetch dynamically imported module");
});

afterEach(() => {
  Reflect.deleteProperty(navigator, "geolocation");
});

describe("useNearMe, with the town list unavailable", () => {
  it("says the list could not load, not that the device could not find the position", async () => {
    Object.defineProperty(navigator, "geolocation", {
      value: {
        getCurrentPosition: (ok: PositionCallback) =>
          ok({ coords: { latitude: 55.95, longitude: -3.19 } } as GeolocationPosition),
      },
      configurable: true,
    });
    const { result } = renderHook(() => useNearMe());
    await act(async () => {
      await result.current.locate();
    });
    expect(result.current.state).toEqual({ status: "failed", reason: "list" });
  });
});
