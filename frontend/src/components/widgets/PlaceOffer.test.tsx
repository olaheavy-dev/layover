import { fireEvent, render, screen, within } from "@testing-library/react";

import { ChatActions } from "@/components/chat/actions";

import { PlaceOffer } from "./PlaceOffer";
import { sampleOf, sampleStates } from "./testing";

// Source: schemas/samples/widgets/place_offer ("Plan this trip around Lisbon?", "Yes, use Lisbon",
// "Not yet": the owner's words).
const QUESTION = "Plan this trip around Lisbon?";

async function offer(actions?: { locked?: boolean; answer?: string | null }) {
  const send = vi.fn();
  render(
    <ChatActions
      value={{
        send,
        locked: actions?.locked ?? false,
        answer: actions?.answer ?? null,
        focusComposer: () => {},
      }}
    >
      <PlaceOffer widget={await sampleOf("place_offer", "filled")} />
    </ChatActions>,
  );
  return send;
}

describe("PlaceOffer", () => {
  it("is tested against every sample state", async () => {
    expect((await sampleStates("place_offer")).sort()).toEqual(["filled", "loading"]);
  });

  it("is a group named by the question, with the two answers", async () => {
    await offer();
    const group = screen.getByRole("group", { name: QUESTION });
    expect(
      within(group)
        .getAllByRole("button")
        .map((button) => button.textContent),
    ).toEqual(["Yes, use Lisbon", "Not yet"]);
    expect(screen.getByRole("heading", { name: QUESTION })).toBeInTheDocument();
    expect(screen.queryByText("Source: Not known")).not.toBeInTheDocument();
  });

  it.each(["Yes, use Lisbon", "Not yet"])("sends %s as the traveller's answer", async (label) => {
    const send = await offer();
    fireEvent.click(screen.getByRole("button", { name: label }));
    expect(send).toHaveBeenCalledExactlyOnceWith(label);
  });

  it("locks both after an answer and marks the one that was pressed", async () => {
    await offer({ locked: true, answer: "Not yet" });
    for (const button of screen.getAllByRole("button")) expect(button).toBeDisabled();
    expect(screen.getByRole("button", { name: "Not yet" })).toHaveAttribute("aria-pressed", "true");
    expect(screen.getByRole("button", { name: "Yes, use Lisbon" })).toHaveAttribute(
      "aria-pressed",
      "false",
    );
  });

  it("locks when the traveller has typed something else", async () => {
    await offer({ locked: true, answer: "What about Porto?" });
    for (const button of screen.getAllByRole("button")) expect(button).toBeDisabled();
  });

  it("loading: no buttons yet", async () => {
    render(<PlaceOffer widget={await sampleOf("place_offer", "loading")} />);
    expect(screen.queryByRole("button")).not.toBeInTheDocument();
  });
});
