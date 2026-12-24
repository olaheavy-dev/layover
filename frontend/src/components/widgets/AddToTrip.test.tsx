import { act, fireEvent, render, screen } from "@testing-library/react";

import { PinsProvider, usePins } from "@/components/chat/pins";
import type { ChatWidget } from "@/lib/chat/client";
import type { TripPlace } from "@/lib/facts";
import { LISBON } from "@/lib/facts.testing";

import { AddToTrip, canAddToTrip } from "./AddToTrip";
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
  place: TripPlace | null = LISBON,
) {
  // The samples do not say which place they are about; a working trip's cards do.
  const about = { id: LISBON.id, country: LISBON.country };
  render(
    <PinsProvider tripId={TRIP} initial={[]} place={place ?? undefined} onView={onView} send={send}>
      <AddToTrip
        seq={seq === null ? undefined : (seq ?? 2)}
        index={0}
        widget={{ about, ...widget } as ChatWidget}
      />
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
        place={LISBON}
        onView={onView}
        initial={[
          { message_seq: 2, widget_index: 0, widget: await sampleOf("daylight", "filled") },
        ]}
      >
        <AddToTrip
          seq={2}
          index={0}
          widget={{
            ...(await sampleOf("daylight", "filled")),
            about: { id: LISBON.id, country: LISBON.country },
          }}
        />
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
    renderButton(await sampleOf("daylight", "filled"), undefined, undefined, null);
    expect(screen.queryByRole("button")).not.toBeInTheDocument();
  });

  // Which card is about the trip's place (by ID, and advice by country) is in pins.test.tsx.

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
    const widget = {
      ...(await sampleOf("daylight", "filled")),
      about: { id: LISBON.id, country: LISBON.country },
    };
    function Held() {
      const pins = usePins();
      return <p data-testid="held">{pins?.cards.map((c) => c.widget_index).join(",")}</p>;
    }
    render(
      <PinsProvider tripId={TRIP} initial={[]} place={LISBON} send={send}>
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
});

// The panel's money card converts the contract's shown amount; a side answer may convert another
// sum, and that card is not in the trip yet.
// Working: 10000 pence is £100 and 50000 pence is £500, two different sums.
// Source: schemas/samples/widgets/money/filled.json, with the amounts written here.
describe("AddToTrip, two sums of money", () => {
  const about = { id: LISBON.id, country: LISBON.country };
  async function money(pence: number | null) {
    const sample = (await sampleOf("money", "filled")) as Extract<ChatWidget, { kind: "money" }>;
    const conversion = sample.conversion!;
    return {
      ...sample,
      about,
      conversion:
        pence === null
          ? null
          : { ...conversion, amount: { amount_minor: pence, currency: "GBP" } },
    } as ChatWidget;
  }
  async function shown(panel: number | null, side: number) {
    render(
      <PinsProvider
        tripId={TRIP}
        initial={[]}
        place={LISBON}
        facts={[await money(panel)]}
        onView={onView}
        send={reply(200, [])}
      >
        <AddToTrip seq={2} index={0} widget={await money(side)} />
      </PinsProvider>,
    );
  }

  it("offers a sum the panel does not show", async () => {
    await shown(10000, 50000);
    expect(screen.getByRole("button", { name: "Add to trip" })).toBeInTheDocument();
  });

  it("says the panel's own sum is already there", async () => {
    await shown(50000, 50000);
    expect(screen.getByText("Already in your trip")).toBeInTheDocument();
  });

  it("treats a panel card with no sum as before", async () => {
    await shown(null, 50000);
    expect(screen.getByText("Already in your trip")).toBeInTheDocument();
  });
});

it("never offers a not_known card, though it may say which place it is about", () => {
  const card = {
    kind: "not_known",
    state: "not_known",
    sources: [],
    missing: "A travel month",
    about: { id: LISBON.id, country: LISBON.country },
  } as ChatWidget;
  expect(canAddToTrip(card, LISBON)).toBe(false);
});
