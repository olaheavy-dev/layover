// @vitest-environment node
import { TIMEOUT_MS } from "@/lib/api/proxy";
import { CHAT_TIMEOUT_MS } from "@/lib/chat/limit";

const forward = vi.hoisted(() => vi.fn(async () => new Response(null, { status: 204 })));
vi.mock("@/lib/api/proxy", async (original) => ({
  ...(await original<typeof import("@/lib/api/proxy")>()),
  forward,
}));

import { GET, POST } from "./route";

function context(path: string[]) {
  return { params: Promise.resolve({ path }) } as Parameters<typeof POST>[1];
}

describe("the /api proxy route", () => {
  beforeEach(() => forward.mockClear());

  it("gives the chat routes the chat limit", async () => {
    await POST(
      new Request("http://web.test/api/v1/chat", { method: "POST" }),
      context(["v1", "chat"]),
    );
    expect(forward).toHaveBeenCalledWith(
      expect.any(Request),
      ["v1", "chat"],
      expect.objectContaining({ timeoutMs: CHAT_TIMEOUT_MS }),
    );
  });

  it("keeps the usual limit for everything else", async () => {
    await GET(new Request("http://web.test/api/v1/sample/trip"), context(["v1", "sample", "trip"]));
    expect(forward).toHaveBeenCalledWith(
      expect.any(Request),
      ["v1", "sample", "trip"],
      expect.objectContaining({ timeoutMs: TIMEOUT_MS }),
    );
  });
});
