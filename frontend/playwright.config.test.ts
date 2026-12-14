// @vitest-environment node
import { afterEach, describe, expect, it, vi } from "vitest";

// Reads the Playwright config under different environment variables and returns whether each
// of its two web servers (the backend, then the website) may reuse a server already running.
async function reuseSettings(env: { CI: string; PW_REUSE_SERVER?: string }) {
  vi.stubEnv("CI", env.CI);
  // undefined removes the variable, so "not set" is a case of its own.
  vi.stubEnv("PW_REUSE_SERVER", env.PW_REUSE_SERVER);
  vi.resetModules();
  const { default: config } = await import("./playwright.config");
  const servers = config.webServer;
  if (!Array.isArray(servers)) throw new Error("expected two web servers");
  return servers.map((server) => server.reuseExistingServer);
}

afterEach(() => vi.unstubAllEnvs());

describe("playwright config: reusing a running server (#97)", () => {
  it("never reuses a running server by default", async () => {
    // CI is stubbed to "" (CI sets it for real, which would hide the default).
    expect(await reuseSettings({ CI: "" })).toEqual([false, false]);
  });

  it("reuses when asked, outside CI", async () => {
    expect(await reuseSettings({ CI: "", PW_REUSE_SERVER: "1" })).toEqual([true, true]);
  });

  it("never reuses in CI, even when asked", async () => {
    expect(await reuseSettings({ CI: "true", PW_REUSE_SERVER: "1" })).toEqual([false, false]);
  });

  it.each(["true", "0", ""])("leaves reuse off for PW_REUSE_SERVER=%j", async (value) => {
    expect(await reuseSettings({ CI: "", PW_REUSE_SERVER: value })).toEqual([false, false]);
  });
});

describe("playwright config: the map's tests", () => {
  async function config(env: { PW_LIVE?: string }) {
    vi.stubEnv("PW_LIVE", env.PW_LIVE);
    vi.resetModules();
    return (await import("./playwright.config")).default;
  }

  it("leaves out the tests tagged @live unless PW_LIVE=1", async () => {
    expect((await config({})).grepInvert).toEqual(/@live/);
    expect((await config({ PW_LIVE: "1" })).grepInvert).toBeUndefined();
  });

  it("starts Chromium with software WebGL, so the map draws without a graphics card", async () => {
    expect((await config({})).use?.launchOptions?.args).toContain("--enable-unsafe-swiftshader");
  });
});
