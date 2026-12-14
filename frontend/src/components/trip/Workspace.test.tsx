import { fireEvent, render, screen } from "@testing-library/react";

import { Workspace } from "./Workspace";

// The map needs WebGL, which jsdom has not; its own tests are in TripMap.test.tsx.
vi.mock("@/components/map/TripMap", () => ({
  TripMap: ({ padding }: { padding: { left?: number; bottom?: number } }) => (
    <div data-testid="trip-map" data-padding-left={padding.left ?? 0} />
  ),
}));

function stubWide(matches: boolean) {
  vi.stubGlobal(
    "matchMedia",
    vi.fn((query: string) => ({
      matches,
      media: query,
      addEventListener: vi.fn(),
      removeEventListener: vi.fn(),
    })),
  );
}
afterEach(() => vi.unstubAllGlobals());

const trip = { place_widgets: [] } as never;
function renderWorkspace(readyCount = 0, sample = false) {
  return render(
    <Workspace
      name="Lisbon, May"
      sample={sample}
      mapTrip={trip}
      readyCount={readyCount}
      initialView="trip"
      canvas={<section aria-label="Your trip">canvas here</section>}
    />,
  );
}

describe("Workspace", () => {
  it("renders the panel over the map", () => {
    renderWorkspace(8, true);
    expect(screen.getByTestId("trip-map")).toBeInTheDocument();
    expect(screen.getByText("canvas here")).toBeInTheDocument();
    expect(screen.getByText("Lisbon, May", { selector: "p" })).toBeInTheDocument();
    expect(screen.getByText("Sample trip")).toBeInTheDocument();
    expect(screen.getByRole("log", { name: "Conversation with Layover" })).toBeInTheDocument();
  });

  it("a trip with no facts shows no ready badge", () => {
    renderWorkspace(0);
    expect(screen.getByRole("tab", { name: "Trip" })).toBeInTheDocument();
    expect(screen.queryByText(/ready/)).not.toBeInTheDocument();
  });

  it("a trip with facts shows how many are ready on the Trip tab", () => {
    renderWorkspace(8);
    expect(screen.getByRole("tab", { name: "Trip 8 ready" })).toBeInTheDocument();
  });

  it("below 1280 px the header holds the one h1, with Share trip and New trip", () => {
    stubWide(false);
    renderWorkspace();
    expect(screen.getAllByRole("heading", { level: 1 })).toHaveLength(1);
    expect(screen.getByRole("heading", { level: 1 })).toHaveTextContent("Lisbon, May");
    expect(screen.getAllByRole("button", { name: "Share trip" })).toHaveLength(1);
    expect(screen.queryByRole("link", { name: "How it works" })).not.toBeInTheDocument();
  });

  it("from 1280 px the chat column has the Plan and Explore header and the map has the controls, with one h1", () => {
    stubWide(true);
    renderWorkspace();
    expect(screen.getAllByRole("heading", { level: 1 })).toHaveLength(1);
    expect(screen.getByRole("heading", { level: 1 })).toHaveClass("sr-only");
    expect(screen.getByRole("link", { name: "Plan" })).toHaveAttribute("aria-current", "page");
    expect(screen.getByRole("link", { name: "Explore" })).toHaveAttribute("href", "/explore");
    expect(screen.getByRole("link", { name: "New trip" })).toBeInTheDocument();
    expect(screen.getAllByRole("button", { name: "Share trip" })).toHaveLength(1);
    expect(screen.getByRole("link", { name: "How it works" })).toBeInTheDocument();
  });

  it("keeps the map clear of the panel while it is open, and uses the whole map when it is closed", () => {
    stubWide(true);
    renderWorkspace();
    // 14 px inset + 26rem (416 px) panel + 14 px inset.
    expect(screen.getByTestId("trip-map")).toHaveAttribute("data-padding-left", "444");
    fireEvent.click(screen.getByRole("button", { name: "Hide trip details" }));
    expect(screen.getByTestId("trip-map")).toHaveAttribute("data-padding-left", "0");
    fireEvent.click(screen.getByRole("button", { name: "Open your trip" }));
    expect(screen.getByTestId("trip-map")).toHaveAttribute("data-padding-left", "444");
  });

  it("opens on the view the page asks for", () => {
    renderWorkspace();
    expect(screen.getByRole("tab", { name: "Trip" })).toHaveAttribute("aria-selected", "true");
  });
});
