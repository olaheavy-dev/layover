import { act, fireEvent, render, screen } from "@testing-library/react";

import { PinsProvider } from "@/components/chat/pins";
import { LISBON } from "@/lib/facts.testing";
import { sampleOf } from "@/components/widgets/testing";
import { fakeFetch } from "@/lib/chat/testing";

import { ChatColumn } from "./ChatColumn";

describe("ChatColumn", () => {
  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("a trip's chat shows no welcome heading or prompts", () => {
    render(<ChatColumn />);
    expect(screen.queryByRole("heading", { name: "Where to next?" })).not.toBeInTheDocument();
    expect(screen.queryByRole("group", { name: "Or try one of these" })).not.toBeInTheDocument();
    expect(screen.queryByText("Or try one of these")).not.toBeInTheDocument();
    expect(screen.getByLabelText("Message to Layover")).toBeInTheDocument();
    // The chat's own heading is for screen readers only.
    expect(screen.getByRole("heading", { level: 2, name: "Chat" })).toHaveClass("sr-only");
  });

  it("the follow-up composer names the place, or just asks a follow-up", () => {
    const { rerender } = render(<ChatColumn place="Lisbon" />);
    expect(screen.getByPlaceholderText("Ask a follow-up about Lisbon…")).toBeInTheDocument();
    rerender(<ChatColumn />);
    expect(screen.getByPlaceholderText("Ask a follow-up…")).toBeInTheDocument();
  });

  it("says a sample trip can't answer when a message is sent, and makes no network call", () => {
    const fetchSpy = vi.spyOn(globalThis, "fetch");
    render(<ChatColumn />);
    fireEvent.change(screen.getByLabelText("Message to Layover"), { target: { value: "Hello" } });
    fireEvent.click(screen.getByRole("button", { name: "Send" }));
    expect(
      screen.getByText(
        "This is a sample trip, so Layover can't answer here. Start a new trip to chat.",
      ),
    ).toBeInTheDocument();
    expect(screen.getByText("Hello")).toBeInTheDocument();
    expect(fetchSpy).not.toHaveBeenCalled();
  });

  it("ignores an empty message", () => {
    render(<ChatColumn />);
    fireEvent.click(screen.getByRole("button", { name: "Send" }));
    expect(
      screen.queryByText(
        "This is a sample trip, so Layover can't answer here. Start a new trip to chat.",
      ),
    ).not.toBeInTheDocument();
  });

  it("clears the box after sending", () => {
    render(<ChatColumn />);
    const input = screen.getByLabelText("Message to Layover");
    fireEvent.change(input, { target: { value: "Hello" } });
    fireEvent.click(screen.getByRole("button", { name: "Send" }));
    expect(input).toHaveValue("");
  });

  it("shows the trip strip above the message box when one is given", () => {
    render(<ChatColumn strip={<p>strip here</p>} />);
    expect(screen.getByText("strip here")).toBeInTheDocument();
  });

  it("keeps the chat's heading outside the live log, so it is not announced on mount", () => {
    render(<ChatColumn />);
    const log = screen.getByRole("log", { name: "Conversation with Layover" });
    expect(log).not.toContainElement(screen.getByRole("heading", { name: "Chat" }));
  });

  it("the chat log holds no alert and no aria-live region", async () => {
    // The log is the one polite live region. An error card, an unavailable card and a failed
    // "Add to trip" message are all inside it, so none may be an alert or a live region of its own
    // (a nested one can be read twice, or not at all, depending on the screen reader; #317).
    // Loading placeholders are still `role="status"` inside the log: not part of #317 (see the PR's
    // "Noticed, not changed"), so this test does not claim them.
    const unloadable = { ...(await sampleOf("unloadable", "error")) };
    const daylight = {
      ...(await sampleOf("daylight", "filled")),
      about: { id: LISBON.id, country: LISBON.country },
    };
    const send = vi.fn(async () => new Response("{}", { status: 409 }));
    render(
      <PinsProvider tripId="AbCdEfGhIjKlMnOpQrStUv" initial={[]} place={LISBON} send={send}>
        <ChatColumn
          chat={{
            tripId: "AbCdEfGhIjKlMnOpQrStUv",
            fetch: fakeFetch([]).fetch,
            initialMessages: [
              {
                id: "1",
                role: "layover",
                seq: 2,
                parts: [
                  { type: "widget", id: "1-0", widget: unloadable },
                  { type: "widget", id: "1-1", widget: daylight },
                ],
              },
            ],
          }}
        />
      </PinsProvider>,
    );
    await act(async () => {
      fireEvent.click(screen.getByRole("button", { name: "Add to trip" }));
    });
    const log = screen.getByRole("log", { name: "Conversation with Layover" });
    // The error card and the failed-pin message are on the page, in the log.
    expect(log).toHaveTextContent("Unavailable");
    expect(log).toHaveTextContent("Couldn't add this to your trip. Try again.");
    expect(log.querySelectorAll('[role="alert"], [aria-live]')).toHaveLength(0);
  });

  it("puts messages inside the log", () => {
    render(<ChatColumn />);
    fireEvent.change(screen.getByLabelText("Message to Layover"), { target: { value: "Hello" } });
    fireEvent.click(screen.getByRole("button", { name: "Send" }));
    const log = screen.getByRole("log", { name: "Conversation with Layover" });
    expect(log).toContainElement(screen.getByText("Hello"));
    expect(log).toContainElement(
      screen.getByText(
        "This is a sample trip, so Layover can't answer here. Start a new trip to chat.",
      ),
    );
  });

  it("cancels the column's gap while the log is empty, and not once there are messages", () => {
    render(<ChatColumn />);
    const log = screen.getByRole("log", { name: "Conversation with Layover" });
    expect(log).toHaveClass("-mt-3");
    fireEvent.change(screen.getByLabelText("Message to Layover"), { target: { value: "Hello" } });
    fireEvent.click(screen.getByRole("button", { name: "Send" }));
    expect(log).not.toHaveClass("-mt-3");
  });

  it("makes the scrolling chat a focusable region, so the keyboard can scroll it", () => {
    render(<ChatColumn />);
    const region = screen.getByRole("region", { name: "Chat messages" });
    expect(region).toHaveAttribute("tabindex", "0");
    expect(region).toContainElement(screen.getByRole("log"));
    // The message box stays outside it, always visible.
    expect(region).not.toContainElement(screen.getByLabelText("Message to Layover"));
    region.focus();
    expect(region).toHaveFocus();
  });
});
