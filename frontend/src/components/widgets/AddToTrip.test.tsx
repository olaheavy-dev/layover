import { act, fireEvent, render, screen } from "@testing-library/react";

import { PinsProvider, usePins } from "@/components/chat/pins";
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
    // The chat log announces it as it appears; it is not an alert of its own (#317).
    expect(screen.getByText("Couldn't add this to your trip. Try again.")).toBeInTheDocument();
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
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
    expect(screen.getByText("Couldn't add this to your trip. Try again.")).toBeInTheDocument();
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
    expect(screen.getByText("Couldn't add this to your trip. Try again.")).toBeInTheDocument();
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

  it("two quick pins keep both cards whatever order the answers arrive in", async () => {
    const releases: ((body: unknown) => void)[] = [];
    const send = vi.fn<(url: string, init?: RequestInit) => Promise<Response>>(
      () =>
        new Promise<Response>((resolve) => {
          releases.push((body) => resolve(new Response(JSON.stringify(body), { status: 200 })));
        }),
    );
    const widget = await sampleOf("daylight", "filled");
    function Held() {
      const pins = usePins();
      return <p data-testid="held">{pins?.cards.map((c) => c.widget_index).join(",")}</p>;
    }
    render(
      <PinsProvider tripId={TRIP} initial={[]} place="Lisbon" send={send}>
        <AddToTrip seq={2} index={0} widget={widget} />
        <AddToTrip seq={2} index={1} widget={widget} />
        <Held />
      </PinsProvider>,
    );
    const [first, second] = screen.getAllByRole("button", { name: "Add to trip" });
    fireEvent.click(first!);
    fireEvent.click(second!);
    const pin = (widget_index: number) => ({ ...PIN, widget_index });
    // The second press's answer (both pins) arrives first, then the first press's (one pin).
    await act(async () => releases[1]!([pin(0), pin(1)]));
    await act(async () => releases[0]!([pin(0)]));
    expect(screen.getByTestId("held")).toHaveTextContent("0,1");
  });

  it("offers nothing on a travel advice card (its place is a country)", async () => {
    // Left out on purpose until #369 records a place: whether a country-level card is about the
    // place is the owner's to say. Source: schemas/samples/widgets/advice_card (place "Portugal").
    renderButton(await sampleOf("advice_card", "filled"), undefined, undefined, "Portugal");
    expect(screen.queryByRole("button", { name: "Add to trip" })).not.toBeInTheDocument();
  });
});
