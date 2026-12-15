import { act, fireEvent, render, screen } from "@testing-library/react";

import { PinsProvider } from "@/components/chat/pins";
import type { ChatWidget } from "@/lib/chat/client";

import { AddToTrip } from "./AddToTrip";
import { sampleOf } from "./testing";

const TRIP = "AbCdEfGhIjKlMnOpQrStUv";
const PIN = {
  message_seq: 2,
  widget_index: 0,
  kind: "daylight",
  pinned_at: "2026-12-15T09:00:00Z",
};

function reply(status: number, body: unknown = []) {
  return vi.fn<(url: string, init?: RequestInit) => Promise<Response>>(
    async () =>
      new Response(JSON.stringify(body), {
        status,
        headers: { "content-type": "application/json" },
      }),
  );
}

const onView = vi.fn();
function renderButton(
  widget: ChatWidget,
  send = reply(200, [PIN]),
  seq?: number | null,
  place: string | undefined = "Lisbon",
) {
  render(
    <PinsProvider tripId={TRIP} initial={[]} place={place} onView={onView} send={send}>
      <AddToTrip seq={seq === null ? undefined : (seq ?? 2)} index={0} widget={widget} />
    </PinsProvider>,
  );
  return send;
}

describe("AddToTrip", () => {
  beforeEach(() => onView.mockClear());

  it("shows nothing outside a working trip (no provider)", async () => {
    render(<AddToTrip seq={2} index={0} widget={await sampleOf("daylight", "filled")} />);
    expect(screen.queryByRole("button")).not.toBeInTheDocument();
    expect(screen.queryByText("Already in your trip")).not.toBeInTheDocument();
  });

  it("sends the card's position to the trip's pin route", async () => {
    const send = renderButton(await sampleOf("daylight", "filled"));
    await act(async () => {
      fireEvent.click(screen.getByRole("button", { name: "Add to trip" }));
    });
    expect(send).toHaveBeenCalledTimes(1);
    const [url, init] = send.mock.calls[0]!;
    expect(url).toBe(`/api/v1/trips/${TRIP}/pinned`);
    expect(init?.method).toBe("POST");
    expect(JSON.parse(String(init?.body))).toEqual({ message_seq: 2, widget_index: 0 });
  });

  it("becomes Already in your trip", async () => {
    renderButton(await sampleOf("daylight", "filled"));
    await act(async () => {
      fireEvent.click(screen.getByRole("button", { name: "Add to trip" }));
    });
    expect(screen.getByText("Already in your trip")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Add to trip" })).not.toBeInTheDocument();
  });

  it("shows Already in your trip, with a View, for a card pinned before a reload", async () => {
    render(
      <PinsProvider
        tripId={TRIP}
        place="Lisbon"
        onView={onView}
        initial={[
          { message_seq: 2, widget_index: 0, widget: await sampleOf("daylight", "filled") },
        ]}
      >
        <AddToTrip seq={2} index={0} widget={await sampleOf("daylight", "filled")} />
      </PinsProvider>,
    );
    expect(screen.getByText("Already in your trip")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Add to trip" })).not.toBeInTheDocument();
  });

  it("a failed pin keeps the button and says so", async () => {
    renderButton(await sampleOf("daylight", "filled"), reply(409, { status: 409 }));
    await act(async () => {
      fireEvent.click(screen.getByRole("button", { name: "Add to trip" }));
    });
    expect(screen.getByRole("alert")).toHaveTextContent(
      "Couldn't add this to your trip. Try again.",
    );
    expect(screen.getByRole("button", { name: "Add to trip" })).toBeEnabled();
    expect(screen.queryByText("Already in your trip")).not.toBeInTheDocument();
  });

  it("a network failure keeps the button too", async () => {
    const send = vi.fn(async () => {
      throw new TypeError("network");
    });
    renderButton(await sampleOf("daylight", "filled"), send as never);
    await act(async () => {
      fireEvent.click(screen.getByRole("button", { name: "Add to trip" }));
    });
    expect(screen.getByRole("alert")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Add to trip" })).toBeEnabled();
  });

  it("is at least 44 px, with a Lucide icon and motion-ok transitions only", async () => {
    renderButton(await sampleOf("daylight", "filled"));
    const button = screen.getByRole("button", { name: "Add to trip" });
    expect(button).toHaveClass("min-h-11", "rounded-full");
    expect(button.querySelector("svg.lucide")).not.toBeNull();
    for (const name of button.className.split(" ")) {
      if (name.includes("transition") || name.includes("duration")) {
        expect(name).toMatch(/^motion-ok:/);
      }
    }
  });

  it.each([
    ["web_results", "filled"],
    ["choices", "filled"],
    ["brief_summary", "filled"],
    ["booking_approval", "filled"],
    ["daylight", "error"],
    ["daylight", "not_known"],
    ["daylight", "loading"],
  ] as const)("has no button on a %s card in the %s state", async (kind, state) => {
    renderButton(await sampleOf(kind, state));
    expect(screen.queryByRole("button")).not.toBeInTheDocument();
  });

  it("has no button for a reply with no saved position yet", async () => {
    renderButton(await sampleOf("daylight", "filled"), reply(200, [PIN]), null);
    expect(screen.queryByRole("button")).not.toBeInTheDocument();
  });

  it("offers nothing before a place is chosen", async () => {
    renderButton(await sampleOf("daylight", "filled"), undefined, undefined, "");
    expect(screen.queryByRole("button")).not.toBeInTheDocument();
  });

  it("offers it on a card about the chosen place, ignoring case and spaces", async () => {
    renderButton(await sampleOf("daylight", "filled"), undefined, undefined, "  LISBON ");
    expect(screen.getByRole("button", { name: "Add to trip" })).toBeInTheDocument();
  });

  it("offers nothing on a card about another place", async () => {
    renderButton(await sampleOf("daylight", "filled"), undefined, undefined, "Porto");
    expect(screen.queryByRole("button")).not.toBeInTheDocument();
  });

  it("offers nothing when the names only share a part (no substring match)", async () => {
    // The sample daylight card is about "Lisbon".
    renderButton(await sampleOf("daylight", "filled"), undefined, undefined, "Lisbo");
    expect(screen.queryByRole("button")).not.toBeInTheDocument();
  });

  it("offers nothing on a card that names no place (money carries only a country)", async () => {
    renderButton(await sampleOf("money", "filled"));
    expect(screen.queryByRole("button")).not.toBeInTheDocument();
  });

  it("says where the card goes", async () => {
    renderButton(await sampleOf("daylight", "filled"));
    expect(
      screen.getByText("Adds this card to Lisbon, under 'Added from the chat'."),
    ).toBeInTheDocument();
  });

  it("keeps focus on the button after a failed pin", async () => {
    renderButton(await sampleOf("daylight", "filled"), reply(409, {}));
    const button = screen.getByRole("button", { name: "Add to trip" });
    button.focus();
    await act(async () => {
      fireEvent.click(button);
    });
    expect(screen.getByRole("alert")).toBeInTheDocument();
    expect(button).toHaveFocus();
    expect(button).not.toHaveAttribute("aria-disabled");
  });

  it("is aria-disabled while working and ignores a second press", async () => {
    let release: () => void = () => {};
    const gate = new Promise<void>((resolve) => (release = resolve));
    const send = vi.fn<(url: string, init?: RequestInit) => Promise<Response>>(async () => {
      await gate;
      return new Response(JSON.stringify([PIN]), { status: 200 });
    });
    renderButton(await sampleOf("daylight", "filled"), send);
    const button = screen.getByRole("button", { name: "Add to trip" });
    button.focus();
    fireEvent.click(button);
    expect(button).toHaveAttribute("aria-disabled", "true");
    expect(button).not.toBeDisabled();
    expect(button).toHaveFocus();
    fireEvent.click(button);
    expect(send).toHaveBeenCalledTimes(1);
    await act(async () => release());
  });

  it("moves focus to View after a pin", async () => {
    renderButton(await sampleOf("daylight", "filled"));
    await act(async () => {
      fireEvent.click(screen.getByRole("button", { name: "Add to trip" }));
    });
    expect(screen.getByRole("button", { name: "View" })).toHaveFocus();
  });

  it("shows Already in your trip with a View that is a 44 px target and brings the card into view", async () => {
    renderButton(await sampleOf("daylight", "filled"));
    await act(async () => {
      fireEvent.click(screen.getByRole("button", { name: "Add to trip" }));
    });
    const view = screen.getByRole("button", { name: "View" });
    expect(view).toHaveClass("min-h-11", "min-w-11");
    fireEvent.click(view);
    expect(onView).toHaveBeenCalledWith(2, 0);
  });
});
