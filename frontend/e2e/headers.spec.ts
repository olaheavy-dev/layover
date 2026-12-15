import { expect, test } from "./fixtures";

// The production server's real responses, not just the config: the proxy's CSP and next.config's
// headers both arrive, on prerendered pages and on the 404.
test.describe("security headers", () => {
  test.skip(
    ({ isMobile, colorScheme }) => isMobile || colorScheme === "dark",
    "the same server answers every project: once is enough",
  );

  for (const [path, status] of [
    ["/", 200],
    ["/a-page-that-does-not-exist", 404],
    ["/trip/abc", 404],
    ["/trip/sample-lisbon", 200],
    // A real 404 before any streaming starts: an unknown place (the backend's place list says so)
    // and a slug that cannot be one (the proxy refuses it without asking).
    ["/explore/not-a-place", 404],
    ["/explore/Bad_Slug", 404],
    ["/explore/lisbon", 200],
  ] as const) {
    test(`${path} answers ${status} with the security headers`, async ({ request }) => {
      const response = await request.get(path);
      expect(response.status()).toBe(status);
      const headers = response.headers();
      expect(headers["content-security-policy"]).toContain("frame-ancestors 'none'");
      expect(headers["content-security-policy"]).toContain("object-src 'none'");
      // The map: OpenFreeMap's host and a same-origin worker, nothing more (csp.test.ts has the lists).
      expect(headers["content-security-policy"]).toContain("worker-src 'self'");
      expect(headers["content-security-policy"]).toContain("https://tiles.openfreemap.org");
      expect(headers["x-content-type-options"]).toBe("nosniff");
      expect(headers["x-frame-options"]).toBe("DENY");
      expect(headers["referrer-policy"]).toBe("no-referrer");
      // Location for this site's own pages only (Near me); camera, microphone and topics stay off.
      expect(headers["permissions-policy"]).toBe(
        "camera=(), microphone=(), geolocation=(self), browsing-topics=()",
      );
      expect(headers["strict-transport-security"]).toBe("max-age=31536000");
      expect(headers["x-powered-by"]).toBeUndefined();
    });
  }
});
