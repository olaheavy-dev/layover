// @vitest-environment node
describe("zod's eval probe under the CSP", () => {
  it("is switched off before @ag-ui/client loads zod", async () => {
    await import("./client");
    const config = (globalThis as { __zod_globalConfig?: { jitless?: boolean } })
      .__zod_globalConfig;
    expect(config?.jitless).toBe(true);
  });
});
