import { render, screen } from "@testing-library/react";

import { ExploreBridge } from "./ExploreBridge";

describe("ExploreBridge", () => {
  it("links to the place's Explore page and names no venue", () => {
    const { container } = render(<ExploreBridge place="Lisbon" />);
    const link = screen.getByRole("link", { name: /Dining & events/ });
    expect(link).toHaveAttribute("href", "/explore/lisbon");
    expect(link).toHaveTextContent("Explore Lisbon");
    // No restaurant, event or count: only the heading words and the place.
    expect(container.textContent).toBe("Dining & eventsExplore Lisbon");
  });
});
