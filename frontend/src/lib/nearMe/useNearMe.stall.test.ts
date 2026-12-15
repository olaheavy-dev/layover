import { act, renderHook } from "@testing-library/react";

import { LIST_GUARD_MS, useNearMe } from "./useNearMe";

// The town list never finishes loading (a stalled connection): the module never arrives.
vi.mock("@/lib/nearMe/towns.json", () => new Promise(() => {}));

afterEach(() => {
  Reflect.deleteProperty(navigator, "geolocation");
  vi.useRealTimers();
});

describe("useNearMe, with the town list stalled", () => {
  it("gives up on the list after its deadline, says so, and lets the traveller tap again", async () => {
    vi.useFakeTimers();
    const getCurrentPosition = vi.fn((ok: PositionCallback) =>
      ok({ coords: { latitude: 55.95, longitude: -3.19 } } as GeolocationPosition),
    );
    Object.defineProperty(navigator, "geolocation", {
      value: { getCurrentPosition },
      configurable: true,
    });
    const { result } = renderHook(() => useNearMe());
    expect(LIST_GUARD_MS).toBe(10_000);

    let first!: Promise<string | null>;
    await act(async () => {
      first = result.current.locate();
    });
    // The position came at once; only the list is missing.
    expect(result.current.state).toEqual({ status: "locating" });
    await act(async () => {
      await vi.advanceTimersByTimeAsync(LIST_GUARD_MS - 1);
    });
    expect(result.current.state).toEqual({ status: "locating" });
    await act(async () => {
      await vi.advanceTimersByTimeAsync(1);
      await first;
    });
    expect(result.current.state).toEqual({ status: "failed", reason: "list" });

    // The lock is released: a second tap asks again.
    await act(async () => {
      void result.current.locate();
    });
    expect(getCurrentPosition).toHaveBeenCalledTimes(2);
    expect(result.current.state).toEqual({ status: "locating" });
  });
});
