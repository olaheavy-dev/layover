import { TIMEOUT_MS } from "@/lib/api/proxy";

import { CHAT_TIMEOUT_MS, timeoutFor } from "./limit";

describe("the proxy's time limit", () => {
  it.each([
    ["POST", ["v1", "chat"]],
    ["POST", ["v1", "trips", "AbCdEfGhIjKlMnOpQrStUv", "chat"]],
  ])("%s /api/%s gets the chat limit", (method, path) => {
    expect(timeoutFor(method, path)).toBe(CHAT_TIMEOUT_MS);
  });

  it.each([
    ["GET", ["v1", "chat"]],
    ["GET", ["v1", "trips", "AbCdEfGhIjKlMnOpQrStUv"]],
    ["POST", ["v1", "trips", "AbCdEfGhIjKlMnOpQrStUv", "chat", "x"]],
    ["POST", ["v1", "chatter"]],
    ["GET", ["v1", "sample", "trip"]],
    ["POST", ["v2", "chat"]],
  ])("%s /api/%s keeps the usual limit", (method, path) => {
    expect(timeoutFor(method, path)).toBe(TIMEOUT_MS);
  });

  it("is longer for the chat than for any other call, because it covers the whole streamed reply", () => {
    expect(CHAT_TIMEOUT_MS).toBeGreaterThan(TIMEOUT_MS);
  });
});
