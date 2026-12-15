// @vitest-environment node
import { placeIsMissing } from "./placeMissing";

function answering(status: number) {
  return vi.fn<(url: string, init?: RequestInit) => Promise<Response>>(
    async () => new Response("{}", { status }),
  );
}

describe("placeIsMissing", () => {
  it("is true only when the backend says 404", async () => {
    const send = answering(404);
    expect(await placeIsMissing("nowhere", { baseUrl: "http://api.test", fetch: send })).toBe(true);
    expect(send).toHaveBeenCalledWith("http://api.test/v1/places/nowhere", expect.anything());
  });

  it.each([200, 409])(
    "is false for a %s: the page shows the place or the choices",
    async (status) => {
      expect(
        await placeIsMissing("york", { baseUrl: "http://api.test/", fetch: answering(status) }),
      ).toBe(false);
    },
  );

  it.each([500, 503])("leaves a %s to the page (its error page), not a 404", async (status) => {
    expect(
      await placeIsMissing("york", { baseUrl: "http://api.test", fetch: answering(status) }),
    ).toBe(false);
  });

  it("leaves an unreachable backend or an unset API_BASE_URL to the page", async () => {
    const failing = vi.fn(async () => {
      throw new TypeError("fetch failed");
    });
    expect(await placeIsMissing("york", { baseUrl: "http://api.test", fetch: failing })).toBe(
      false,
    );
    expect(await placeIsMissing("york", { baseUrl: undefined, fetch: answering(404) })).toBe(false);
  });
});
