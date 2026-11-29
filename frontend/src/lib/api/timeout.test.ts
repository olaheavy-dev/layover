import { fetchWithTimeout, SERVER_API_TIMEOUT_MS } from "./timeout";

// A backend that accepts the call and never answers: it settles only when the signal aborts.
const hung = (request: Request) =>
  new Promise<Response>((_, reject) => {
    request.signal.addEventListener("abort", () => reject(request.signal.reason));
  });

// Records, without waiting, whether a call has settled and how.
function trackOutcome(call: Promise<Response>) {
  const outcome: { settled: boolean; error?: unknown } = { settled: false };
  call.catch((error: unknown) => {
    outcome.settled = true;
    outcome.error = error;
  });
  return outcome;
}

// Not tested: that the timer also covers reading the body. It holds because the timer is never
// cleared; a test would only restate the code.
describe("fetchWithTimeout", () => {
  // Fake timers, so the test moves the clock by hand and never waits on real time.
  beforeEach(() => {
    vi.useFakeTimers();
  });

  afterEach(() => {
    vi.restoreAllMocks();
    vi.useRealTimers();
  });

  it("waits 10 seconds, the owner's choice of 22 Nov 2026", () => {
    expect(SERVER_API_TIMEOUT_MS).toBe(10_000);
  });

  it("is still waiting 1 ms before the time is up", async () => {
    const ms = SERVER_API_TIMEOUT_MS;
    const call = fetchWithTimeout(hung, ms)(new Request("http://api.test/v1/x"));
    const outcome = trackOutcome(call);

    await vi.advanceTimersByTimeAsync(ms - 1);
    expect(outcome.settled).toBe(false);

    await vi.advanceTimersByTimeAsync(1);
    expect(outcome.settled).toBe(true);
  });

  it("rejects a call that never answers once the time is up", async () => {
    const ms = SERVER_API_TIMEOUT_MS;
    const call = fetchWithTimeout(hung, ms)(new Request("http://api.test/v1/x"));
    const outcome = trackOutcome(call);

    await vi.advanceTimersByTimeAsync(ms);
    // Checked now, not awaited: a late timer fails here at once instead of hanging.
    expect(outcome.settled).toBe(true);
    expect(outcome.error).toMatchObject({ name: "TimeoutError" });
  });

  it("does not keep the process alive while it waits", () => {
    const unref = vi.fn();
    vi.spyOn(globalThis, "setTimeout").mockReturnValue({ unref } as unknown as NodeJS.Timeout);
    fetchWithTimeout(hung, 50)(new Request("http://api.test/v1/x")).catch(() => {});
    expect(unref).toHaveBeenCalledOnce();
  });

  it("passes an answer that arrives in time", async () => {
    const quick = async () => new Response("ok");
    const response = await fetchWithTimeout(quick, 50)(new Request("http://api.test/v1/x"));
    expect(await response.text()).toBe("ok");
  });

  it("still stops when the caller cancels", async () => {
    const controller = new AbortController();
    const call = fetchWithTimeout(
      hung,
      50,
    )(new Request("http://api.test/v1/x", { signal: controller.signal }));
    const outcome = call.catch((error: unknown) => error);

    controller.abort(new DOMException("Cancelled by the caller.", "AbortError"));
    const error = await outcome;
    expect(error).toMatchObject({ name: "AbortError" });
  });
});
