import { render, screen, within } from "@testing-library/react";

import { sampleOf } from "@/components/widgets/testing";
import type { ChatMessage } from "@/lib/chat/client";

import { ChatLog } from "./ChatLog";

// A reply that holds a card still loading (schemas/samples/widgets/choices/loading.json).
async function loadingReply(): Promise<ChatMessage> {
  const widget = await sampleOf("choices", "loading");
  return {
    id: "m1",
    role: "layover",
    parts: [{ type: "widget", id: "w1", widget: widget as never }],
  } as ChatMessage;
}

describe("ChatLog and loading cards (#378)", () => {
  it("a loading card in the log is read once: the log is the only live region", async () => {
    render(
      <div role="log" aria-live="polite" aria-label="Conversation with Layover">
        <ChatLog
          messages={[await loadingReply()]}
          busy
          onSend={() => {}}
          focusComposer={() => {}}
        />
      </div>,
    );
    const log = screen.getByRole("log");
    expect(within(log).queryByRole("status")).not.toBeInTheDocument();
    expect(within(log).getByText("Layover is looking up the choices")).toBeInTheDocument();
  });
});
