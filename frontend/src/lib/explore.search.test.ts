import { afterEach, describe, expect, it, vi } from "vitest";

import { searchPlaces } from "./explore";

afterEach(() => vi.restoreAllMocks());

describe("searchPlaces", () => {
  it("gives the places on success, and an empty list is still a success", async () => {
    const spy = vi.spyOn(globalThis, "fetch");
    spy.mockResolvedValueOnce(new Response(JSON.stringify([]), { status: 200 }));
    expect(await searchPlaces("zzzz")).toEqual({ ok: true, places: [] });
  });

  it("is not ok when the call fails, so a failure is never read as no match", async () => {
    const spy = vi.spyOn(globalThis, "fetch");
    spy.mockRejectedValueOnce(new Error("offline"));
    expect(await searchPlaces("lis")).toEqual({ ok: false });
    spy.mockResolvedValueOnce(new Response("{}", { status: 503 }));
    expect(await searchPlaces("lis")).toEqual({ ok: false });
  });
});
