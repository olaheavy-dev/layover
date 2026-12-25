import { act, fireEvent, render, screen } from "@testing-library/react";

import { AddToTrip } from "@/components/widgets/AddToTrip";
import type { ChatWidget } from "@/lib/chat/client";
import type { TripPlace } from "@/lib/facts";
import { card, LISBON, PORTO } from "@/lib/facts.testing";
import type { PinnedCard } from "@/lib/trips";

import { PinsProvider } from "./pins";

const TRIP = "AbCdEfGhIjKlMnOpQrStUv";

// Two places with the same name: only the ID tells them apart.
const BARCELONA: TripPlace = { ...LISBON, id: "Q1492", name: "Barcelona", country: "Spain" };
const BARCELONA_VENEZUELA: TripPlace = {
  ...BARCELONA,
  id: "Q189812",
  country: "Venezuela",
};

const onView = vi.fn();
const onViewFact = vi.fn();
function show(
  widget: ChatWidget,
  {
    place = LISBON,
    facts = [],
    pinned = [],
    send,
  }: {
    place?: TripPlace;
    facts?: ChatWidget[];
    pinned?: PinnedCard[];
    send?: (url: string, init?: RequestInit) => Promise<Response>;
  } = {},
) {
  return render(
    <PinsProvider
      tripId={TRIP}
      place={place}
      facts={facts}
      initial={pinned}
      onView={onView}
      onViewFact={onViewFact}
      send={send}
    >
      <AddToTrip seq={2} index={0} widget={widget} />
    </PinsProvider>,
  );
}
const addButton = () => screen.queryByRole("button", { name: "Add to trip" });

beforeEach(() => vi.clearAllMocks());

describe("Add to trip", () => {
  it.each(["money", "daylight", "climate_chart", "place_intro", "map"] as const)(
    "shows on a %s card about the trip's place",
    (kind) => {
      show(card(kind));
      expect(addButton()).toBeInTheDocument();
    },
  );

  it("shows on travel advice for the trip's country, whichever place it names", () => {
    show(card("advice_card", PORTO));
    expect(addButton()).toBeInTheDocument();
  });

  it("does not show on travel advice for another country", () => {
    show(card("advice_card", BARCELONA));
    expect(addButton()).not.toBeInTheDocument();
  });

  // With the trip's own advice in the panel, the server's rule: the GOV.UK page, not the country.
  const page = (slug: string) => `https://www.gov.uk/foreign-travel-advice/${slug}`;
  const advice = (place: TripPlace, slug: string) =>
    card("advice_card", place, { fcdo_url: page(slug) });
  const quoted = (place: TripPlace, slug: string) =>
    ({
      kind: "passages",
      state: "filled",
      sources: [],
      about: { id: place.id, country: place.country },
      place: "Portugal",
      passages: [
        {
          id: "sample#entry",
          licence: "Sample licence",
          licence_url: "https://example.com/licence",
          heading: "Sample heading",
          text: "Sample passage, not real advice.",
          url: `${page(slug)}/entry-requirements#visas`,
          source_name: "Sample",
          updated_on: "2026-11-18",
          open: false,
          crime_warning: false,
        },
      ],
      hidden: false,
    }) as ChatWidget;
  const own = [advice(LISBON, "portugal")];
  // Saved before Yalta was listed under Ukraine.
  const YALTA: TripPlace = { ...LISBON, id: "Q128499", name: "Yalta", country: "Russia" };

  it("says an advice card from the panel's page is already in the trip", () => {
    show(advice(PORTO, "portugal"), { facts: own });
    expect(screen.getByText("Already in your trip")).toBeInTheDocument();
  });

  it("shows on quoted advice from the page the trip's own advice links to", () => {
    show(quoted(PORTO, "portugal"), { facts: own });
    expect(addButton()).toBeInTheDocument();
  });

  it.each([
    ["advice card", advice],
    ["quoted advice", quoted],
  ])("does not show on the %s from another page, though the country is the same", (_, made) => {
    show(made(PORTO, "spain"), { facts: own });
    expect(addButton()).not.toBeInTheDocument();
    expect(screen.queryByText("Already in your trip")).not.toBeInTheDocument();
  });

  it("counts the page, not the country a card was saved under", () => {
    const kyiv = { ...LISBON, id: "Q1899", name: "Kyiv", country: "Ukraine" };
    show(advice(kyiv, "ukraine"), { place: YALTA, facts: [advice(YALTA, "ukraine")] });
    expect(screen.getByText("Already in your trip")).toBeInTheDocument();
  });

  it("compares IDs, never names: Barcelona in Venezuela is not Barcelona in Spain", () => {
    show(card("daylight", BARCELONA_VENEZUELA, { place: "Barcelona" }), { place: BARCELONA });
    expect(addButton()).not.toBeInTheDocument();
  });

  it("does not show on a card about the other listing of the same place", () => {
    const israel = { ...LISBON, id: "Q1218", name: "Jerusalem", country: "Israel" };
    show(card("money", israel), { place: { ...israel, country: "Palestine" } });
    expect(addButton()).not.toBeInTheDocument();
  });

  it("does not show on a card that says nothing about its place", () => {
    show(card("daylight", LISBON, { about: null }));
    expect(addButton()).not.toBeInTheDocument();
  });

  it("says a card already in the panel is in the trip, and View goes to it", () => {
    const widget = card("climate_chart");
    show(widget, { facts: [widget] });
    expect(screen.getByText("Already in your trip")).toBeInTheDocument();
    expect(addButton()).not.toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "View" }));
    expect(onViewFact).toHaveBeenCalledWith("climate_chart");
    expect(onView).not.toHaveBeenCalled();
  });

  it("offers a September card in a May trip: the month differs", () => {
    show(card("climate_chart", LISBON, { highlight_month: 9 }), {
      facts: [card("climate_chart", LISBON, { highlight_month: 5 })],
    });
    expect(addButton()).toBeInTheDocument();
  });

  it("does not count a panel card that is still loading or failed", () => {
    const widget = card("money");
    show(widget, { facts: [card("money", LISBON, { state: "error" })] });
    expect(addButton()).toBeInTheDocument();
  });

  const pinnedUnderLisbon = (widget: ChatWidget): PinnedCard[] => [
    { message_seq: 2, widget_index: 0, widget, place_id: LISBON.id, place_name: "Lisbon" },
  ];

  it("after a swap, a pinned card says where it was saved", () => {
    const widget = card("daylight");
    show(widget, { place: PORTO, pinned: pinnedUnderLisbon(widget) });
    expect(screen.getByText("Saved with Lisbon")).toBeInTheDocument();
    expect(screen.queryByRole("button")).not.toBeInTheDocument();
  });

  it("advice saved with Lisbon can still be added under Porto, in the same country", async () => {
    const widget = card("advice_card");
    const pin = (place: TripPlace) => ({
      message_seq: 2,
      widget_index: 0,
      kind: "advice_card",
      pinned_at: "2026-12-22T09:00:00Z",
      place_id: place.id,
      place_name: place.name,
    });
    const send = vi.fn(
      async () => new Response(JSON.stringify([pin(LISBON), pin(PORTO)]), { status: 200 }),
    );
    show(widget, { place: PORTO, pinned: pinnedUnderLisbon(widget), send });
    await act(async () => {
      fireEvent.click(screen.getByRole("button", { name: "Add to trip" }));
    });
    expect(screen.getByText("Already in your trip")).toBeInTheDocument();
  });

  it("a card pinned under the other listing of a place says where it was saved", () => {
    const israel = { ...LISBON, id: "Q1218", name: "Jerusalem", country: "Israel" };
    const widget = card("daylight", israel);
    const pin = { message_seq: 2, widget_index: 0, widget, place_id: israel.id };
    show(widget, {
      place: { ...israel, country: "Palestine" },
      pinned: [{ ...pin, place_name: "Jerusalem" }],
    });
    expect(screen.queryByText("Already in your trip")).not.toBeInTheDocument();
    expect(screen.getByText("Saved with Jerusalem")).toBeInTheDocument();
  });

  it("a card pinned before any place counts as in the trip", () => {
    const widget = card("daylight");
    show(widget, {
      pinned: [{ message_seq: 2, widget_index: 0, widget, place_id: null, place_name: null }],
    });
    expect(screen.getByText("Already in your trip")).toBeInTheDocument();
  });
});

it("keeps the place the server saved a card under, when it is not the page's", async () => {
  // Another tab changed the trip to Porto: the server pins the card there.
  const widget = card("money");
  const send = vi.fn(
    async () =>
      new Response(
        JSON.stringify([
          {
            message_seq: 2,
            widget_index: 0,
            widget,
            place_id: PORTO.id,
            place_name: PORTO.name,
          },
        ]),
        { status: 200 },
      ),
  );
  show(widget, { send });
  await act(async () => {
    fireEvent.click(screen.getByRole("button", { name: "Add to trip" }));
  });
  expect(screen.getByText("Saved with Porto")).toBeInTheDocument();
});

it("offers a country's advice again once the trip has another place, after a press", async () => {
  const widget = card("advice_card");
  const pin = {
    message_seq: 2,
    widget_index: 0,
    widget,
    place_id: LISBON.id,
    place_name: LISBON.name,
  };
  const send = vi.fn(async () => new Response(JSON.stringify([pin]), { status: 200 }));
  const tree = (place: TripPlace) => (
    <PinsProvider tripId={TRIP} initial={[]} place={place} send={send}>
      <AddToTrip seq={2} index={0} widget={widget} />
    </PinsProvider>
  );
  const view = render(tree(LISBON));
  await act(async () => {
    fireEvent.click(screen.getByRole("button", { name: "Add to trip" }));
  });
  expect(screen.getByText("Already in your trip")).toBeInTheDocument();
  view.rerender(tree(PORTO));
  expect(screen.getByRole("button", { name: "Add to trip" })).toBeInTheDocument();
});
