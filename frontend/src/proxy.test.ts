// @vitest-environment node
import { unstable_doesMiddlewareMatch } from "next/experimental/testing/server";
import { NextRequest } from "next/server";

import * as csp from "@/lib/csp";

import { config, proxy } from "./proxy";

vi.mock("@/lib/csp", async (original) => {
  const actual = await original<typeof csp>();
  return {
    ...actual,
    usesNonce: (pathname: string) => actual.usesNonce(pathname, ["/account"]),
  };
});

function policyOf(response: Response) {
  return response.headers.get("content-security-policy") ?? "";
}

describe("the proxy", () => {
  afterEach(() => vi.unstubAllEnvs());

  it("sets the static policy on an ordinary page", async () => {
    const response = await proxy(new NextRequest("http://app.test/"));
    expect(policyOf(response)).toContain("script-src 'self' 'unsafe-inline'");
    expect(policyOf(response)).not.toContain("nonce-");
  });

  it("gives a nonce page a fresh nonce, in the response and in the request Next.js renders", async () => {
    const first = await proxy(new NextRequest("http://app.test/account/billing"));
    const second = await proxy(new NextRequest("http://app.test/account"));
    const nonce = policyOf(first).match(/'nonce-([^']+)'/)?.[1];
    expect(nonce).toBeTruthy();
    expect(policyOf(second)).not.toContain(nonce);
    // NextResponse.next({ request }) passes overridden request headers on this way.
    expect(first.headers.get("x-middleware-request-content-security-policy")).toBe(policyOf(first));
  });

  it.each(["/trip/abc", "/s/abc", "/trip/SAMPLE-LISBON", "/trip/sample%2Dlisbon"])(
    "answers %s with the not-found page and status 404",
    async (path) => {
      const response = await proxy(new NextRequest(`http://app.test${path}`));
      expect(response.status).toBe(404);
      expect(response.headers.get("x-middleware-rewrite")).toBe("http://app.test/link-not-found");
      expect(policyOf(response)).toContain("frame-ancestors 'none'");
    },
  );

  it("does not see an encoded dot-segment id: the URL parser resolves /trip/%2e%2e to /", async () => {
    // WHATWG URL treats %2e%2e as "..", so the request path is "/" (a real page) before the proxy
    // runs. isDeadLink still refuses the raw string (lib/links.test.ts) as a second guard.
    const request = new NextRequest("http://app.test/trip/%2e%2e");
    expect(request.nextUrl.pathname).toBe("/");
    expect((await proxy(request)).status).toBe(200);
  });

  it.each(["/trip/sample-lisbon", "/s/sample-lisbon"])(
    "lets the sample link %s through",
    async (path) => {
      const response = await proxy(new NextRequest(`http://app.test${path}`));
      expect(response.status).toBe(200);
      expect(response.headers.get("x-middleware-rewrite")).toBeNull();
    },
  );

  it("answers /dev/widgets with 404 and the policy when the gallery setting is unset", async () => {
    vi.stubEnv("ENABLE_WIDGET_GALLERY", "");
    for (const path of ["/dev/widgets", "/dev/widgets/"]) {
      const response = await proxy(new NextRequest(`http://app.test${path}`));
      expect(response.status).toBe(404);
      expect(response.headers.get("x-middleware-rewrite")).toBe("http://app.test/link-not-found");
      expect(policyOf(response)).toContain("frame-ancestors 'none'");
    }
  });

  it("lets /dev/widgets through when the gallery setting is on, and only that path is guarded", async () => {
    vi.stubEnv("ENABLE_WIDGET_GALLERY", "1");
    expect((await proxy(new NextRequest("http://app.test/dev/widgets"))).status).toBe(200);
    vi.stubEnv("ENABLE_WIDGET_GALLERY", "0");
    expect((await proxy(new NextRequest("http://app.test/dev/widgets"))).status).toBe(404);
    expect((await proxy(new NextRequest("http://app.test/dev/other"))).status).toBe(200);
  });

  it("adds CSP_CONNECT_SRC's origins, read per request", async () => {
    vi.stubEnv("CSP_CONNECT_SRC", "https://files.example.com");
    expect(policyOf(await proxy(new NextRequest("http://app.test/")))).toContain(
      "connect-src 'self' https://files.example.com",
    );
  });

  it.each(["/", "/courses/42", "/apiary", "/account"])("runs for the page %s", (url) => {
    expect(unstable_doesMiddlewareMatch({ config, url })).toBe(true);
  });

  it.each(["/api", "/api/v1/me", "/_next/static/chunks/a.js", "/_next/image", "/favicon.ico"])(
    "skips %s, which isn't a page",
    (url) => {
      expect(unstable_doesMiddlewareMatch({ config, url })).toBe(false);
    },
  );

  it("skips prefetches", async () => {
    const headers = { "next-router-prefetch": "1" };
    expect(unstable_doesMiddlewareMatch({ config, url: "/", headers })).toBe(false);
  });
  describe("a working trip's link", () => {
    const ID = "AbCdEfGhIjKlMnOpQrStUv";
    afterEach(() => vi.unstubAllGlobals());

    function backendSays(status: number) {
      vi.stubEnv("API_BASE_URL", "http://api.test");
      const send = vi.fn(async () => new Response("{}", { status }));
      vi.stubGlobal("fetch", send);
      return send;
    }

    it("is 404 when the backend has no such trip", async () => {
      const send = backendSays(404);
      const response = await proxy(new NextRequest(`http://app.test/trip/${ID}`));
      expect(response.status).toBe(404);
      expect(response.headers.get("x-middleware-rewrite")).toBe("http://app.test/link-not-found");
      expect(send).toHaveBeenCalledWith(`http://api.test/v1/trips/${ID}`, expect.anything());
    });

    it("goes through when the backend has the trip", async () => {
      backendSays(200);
      const response = await proxy(new NextRequest(`http://app.test/trip/${ID}`));
      expect(response.status).toBe(200);
      expect(response.headers.get("x-middleware-rewrite")).toBeNull();
    });

    it("asks the backend nothing for any other page", async () => {
      const send = backendSays(404);
      await proxy(new NextRequest("http://app.test/"));
      await proxy(new NextRequest("http://app.test/trip/sample-lisbon"));
      expect(send).not.toHaveBeenCalled();
    });
  });

  describe("an Explore page's place", () => {
    afterEach(() => vi.unstubAllGlobals());

    function backendSays(status: number) {
      vi.stubEnv("API_BASE_URL", "http://api.test");
      const send = vi.fn(async () => new Response("{}", { status }));
      vi.stubGlobal("fetch", send);
      return send;
    }

    it("is 404 when the place list has no such place", async () => {
      const send = backendSays(404);
      const response = await proxy(new NextRequest("http://app.test/explore/not-a-place"));
      expect(response.status).toBe(404);
      expect(response.headers.get("x-middleware-rewrite")).toBe("http://app.test/link-not-found");
      expect(send).toHaveBeenCalledWith("http://api.test/v1/places/not-a-place", expect.anything());
    });

    it("is 404 for a malformed slug, without asking the backend", async () => {
      const send = backendSays(200);
      const response = await proxy(new NextRequest("http://app.test/explore/Bad_Slug"));
      expect(response.status).toBe(404);
      expect(send).not.toHaveBeenCalled();
    });

    it.each([200, 409])("goes through when the backend answers %s", async (status) => {
      backendSays(status);
      const response = await proxy(new NextRequest("http://app.test/explore/york"));
      expect(response.status).toBe(200);
      expect(response.headers.get("x-middleware-rewrite")).toBeNull();
    });

    it("asks the backend nothing for the landing", async () => {
      const send = backendSays(404);
      await proxy(new NextRequest("http://app.test/explore"));
      expect(send).not.toHaveBeenCalled();
    });
  });
});
