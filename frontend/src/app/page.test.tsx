import { render, screen } from "@testing-library/react";
import Home from "./page";

// The map needs WebGL, which jsdom has not; its own tests are in WelcomeMap.test.tsx.
vi.mock("@/components/map/WelcomeMap", () => ({ WelcomeMap: () => <div data-testid="map" /> }));

describe("Home", () => {
  it("has one main heading, the welcome question", () => {
    render(<Home />);
    expect(screen.getAllByRole("heading", { level: 1 })).toHaveLength(1);
    expect(screen.getByRole("heading", { level: 1 })).toHaveTextContent("Where to next?");
  });

  // Replaces "shows the chat, the empty canvas with the honesty line, and no sample label" (the
  // welcome page v2 has a map card, not an empty canvas; batch G plan, parity rows R01 and R02).
  it("shows the composer, the map card with the honesty line and How Layover works, and no sample label", () => {
    render(<Home />);
    expect(screen.getByLabelText("Message to Layover")).toBeInTheDocument();
    expect(screen.getByRole("region", { name: "Trip map" })).toBeInTheDocument();
    expect(screen.getByText("Your trip builds on the map")).toBeInTheDocument();
    expect(
      screen.getByText("Every figure shows its source and age · No account needed"),
    ).toBeInTheDocument();
    // The page starts as the phone and tablet layout (jsdom has no wide screen), whose card is only
    // words; the legend and the "How Layover works" link are on the wide card (TripMapCard.test.tsx).
    // The header's How it works link is on every width.
    expect(screen.getByRole("link", { name: "How it works" })).toHaveAttribute(
      "href",
      "/how-it-works",
    );
    expect(screen.queryByText("Sample trip")).not.toBeInTheDocument();
  });

  // Replaces "opens on the Chat tab, because there is no trip yet": v2 has no tabs on the welcome page.
  it("has no Chat or Trip tab, because there is no trip yet", () => {
    render(<Home />);
    expect(screen.queryByRole("tablist")).not.toBeInTheDocument();
    expect(screen.queryByRole("tab", { name: "Chat" })).not.toBeInTheDocument();
    expect(screen.queryByRole("tab", { name: "Trip" })).not.toBeInTheDocument();
  });

  it("has no Share trip or trip name on the welcome screen", () => {
    render(<Home />);
    expect(screen.queryByRole("button", { name: "Share trip" })).not.toBeInTheDocument();
  });
});
