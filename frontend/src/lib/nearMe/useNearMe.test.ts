import { act, renderHook } from "@testing-library/react";

import { GEOLOCATION_GUARD_MS, GEOLOCATION_OPTIONS, useNearMe } from "./useNearMe";

// A short town list, in the shape of towns.json: Edinburgh (UK) and Calais (France, flag 0).
vi.mock("@/lib/nearMe/towns.json", () => ({
  default: {
    box: [49.0, -11.0, 61.5, 2.5],
    towns: [
      ["Edinburgh", 55.9533, -3.1883, 1],
      ["Calais", 50.9475, 1.8556, 0],
    ],
  },
}));

type Callbacks = {
  ok: PositionCallback;
  fail: PositionErrorCallback;
  options?: PositionOptions;
};

// A fake `navigator.geolocation` that holds each request until the test answers it.
function fakeGeolocation() {
  const requests: Callbacks[] = [];
  const getCurrentPosition = vi.fn(
    (ok: PositionCallback, fail: PositionErrorCallback, options?: PositionOptions) => {
      requests.push({ ok, fail, options });
    },
  );
  Object.defineProperty(navigator, "geolocation", {
    value: { getCurrentPosition },
    configurable: true,
  });
  const request = (index: number) => {
    const found = requests[index];
    if (!found) throw new Error(`no location request number ${index}`);
    return found;
  };
  return { request, getCurrentPosition };
}

const position = (latitude: number, longitude: number) =>
  ({ coords: { latitude, longitude } }) as GeolocationPosition;
// Answer the open request and wait for the hook to finish, inside act so its state is flushed.
async function answer(promise: Promise<string | null>, send: () => void) {
  await act(async () => {
    send();
    await promise;
  });
}
const error = (code: number) => ({ code, message: "x" }) as GeolocationPositionError;

// Start a locate() and return its promise inside an object (an async function would wait for it).
async function start(result: { current: ReturnType<typeof useNearMe> }) {
  let promise!: Promise<string | null>;
  await act(async () => {
    promise = result.current.locate();
  });
  return { promise };
}

afterEach(() => {
  Reflect.deleteProperty(navigator, "geolocation");
});

describe("useNearMe", () => {
  it("starts idle and asks for nothing", () => {
    const geo = fakeGeolocation();
    const { result } = renderHook(() => useNearMe());
    expect(result.current.state).toEqual({ status: "idle" });
    expect(geo.getCurrentPosition).not.toHaveBeenCalled();
  });

  it("passes the agreed options", async () => {
    const geo = fakeGeolocation();
    const { result } = renderHook(() => useNearMe());
    await start(result);
    expect(GEOLOCATION_OPTIONS).toEqual({
      enableHighAccuracy: false,
      timeout: 10_000,
      maximumAge: 300_000,
    });
    expect(geo.request(0).options).toEqual(GEOLOCATION_OPTIONS);
  });

  it("finds the nearest town", async () => {
    const geo = fakeGeolocation();
    const { result } = renderHook(() => useNearMe());
    const { promise } = await start(result);
    expect(result.current.state).toEqual({ status: "locating" });
    // 55.95, -3.19 is about 0.1 km from Edinburgh's listed position.
    await answer(promise, () => geo.request(0).ok(position(55.95, -3.19)));
    await expect(promise).resolves.toBe("Edinburgh");
    expect(result.current.state).toEqual({ status: "found", town: "Edinburgh" });
  });

  it.each([
    [1, "denied"],
    [2, "unavailable"],
    [3, "timeout"],
  ] as const)("maps error code %i to %s", async (code, reason) => {
    const geo = fakeGeolocation();
    const { result } = renderHook(() => useNearMe());
    const { promise } = await start(result);
    await answer(promise, () => geo.request(0).fail(error(code)));
    await expect(promise).resolves.toBeNull();
    expect(result.current.state).toEqual({ status: "failed", reason });
  });

  it("says none when the nearest UK town is farther than 50 km", async () => {
    const geo = fakeGeolocation();
    const { result } = renderHook(() => useNearMe());
    const { promise } = await start(result);
    // Working (haversine, R = 6371.0088 km): the point (57.0, -4.0) is in the box, and the nearest row
    // in this test's list is Edinburgh (55.9533, -3.1883). Δφ = -0.018268 rad, Δλ = 0.014167 rad;
    // sin²(Δφ/2) = 8.343e-5; cos 57° × cos 55.9533° = 0.54464 × 0.55987 = 0.30494; sin²(Δλ/2) =
    // 5.017e-5; h = 8.343e-5 + 0.30494 × 5.017e-5 = 9.873e-5; d = 12742.0176 × asin(0.0099363) =
    // 126.6 km, far over 50 km (Calais is 773.7 km away).
    // Source: the haversine formula and the rows mocked at the top of this file.
    await answer(promise, () => geo.request(0).ok(position(57.0, -4.0)));
    await expect(promise).resolves.toBeNull();
    expect(result.current.state).toEqual({ status: "failed", reason: "none" });
  });

  it("says abroad for a position in France", async () => {
    const geo = fakeGeolocation();
    const { result } = renderHook(() => useNearMe());
    const { promise } = await start(result);
    await answer(promise, () => geo.request(0).ok(position(50.95, 1.86)));
    await expect(promise).resolves.toBeNull();
    expect(result.current.state).toEqual({ status: "failed", reason: "abroad" });
  });

  it("says unsupported when the browser has no geolocation", async () => {
    const { result } = renderHook(() => useNearMe());
    await act(async () => {
      await result.current.locate();
    });
    expect(result.current.state).toEqual({ status: "failed", reason: "unsupported" });
  });

  it("asks once while a request is open", async () => {
    const geo = fakeGeolocation();
    const { result } = renderHook(() => useNearMe());
    const { promise: first } = await start(result);
    await act(async () => {
      await expect(result.current.locate()).resolves.toBeNull();
    });
    expect(geo.getCurrentPosition).toHaveBeenCalledTimes(1);
    await answer(first, () => geo.request(0).ok(position(55.95, -3.19)));
    await expect(first).resolves.toBe("Edinburgh");
    // Once it has finished, a new tap asks again.
    const { promise: second } = await start(result);
    expect(geo.getCurrentPosition).toHaveBeenCalledTimes(2);
    await answer(second, () => geo.request(1).ok(position(55.95, -3.19)));
    await expect(second).resolves.toBe("Edinburgh");
  });

  it("keeps no position in its state", async () => {
    const geo = fakeGeolocation();
    const { result } = renderHook(() => useNearMe());
    const { promise } = await start(result);
    await answer(promise, () => geo.request(0).ok(position(55.912345, -3.198765)));
    await promise;
    const json = JSON.stringify(result.current.state);
    expect(json).not.toContain("55.912345");
    expect(json).not.toContain("3.198765");
    expect(json).toBe('{"status":"found","town":"Edinburgh"}');
  });
  it("gives up after 30 seconds when the browser never answers", async () => {
    vi.useFakeTimers();
    try {
      const geo = fakeGeolocation();
      const { result } = renderHook(() => useNearMe());
      const { promise } = await start(result);
      expect(GEOLOCATION_GUARD_MS).toBe(30_000);
      await act(async () => {
        await vi.advanceTimersByTimeAsync(29_999);
      });
      expect(result.current.state).toEqual({ status: "locating" });
      await act(async () => {
        await vi.advanceTimersByTimeAsync(1);
        await promise;
      });
      expect(result.current.state).toEqual({ status: "failed", reason: "timeout" });
      // A late answer from the browser changes nothing.
      await act(async () => geo.request(0).ok(position(55.95, -3.19)));
      expect(result.current.state).toEqual({ status: "failed", reason: "timeout" });
    } finally {
      vi.useRealTimers();
    }
  });

  it("reset puts it back to idle", async () => {
    const geo = fakeGeolocation();
    const { result } = renderHook(() => useNearMe());
    const { promise } = await start(result);
    await answer(promise, () => geo.request(0).ok(position(55.95, -3.19)));
    act(() => result.current.reset());
    expect(result.current.state).toEqual({ status: "idle" });
  });
});
