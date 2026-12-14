import { render, screen } from "@testing-library/react";

import { TripMapCard } from "./TripMapCard";

describe("TripMapCard", () => {
  it("shows the approved summary, the source legend and the How Layover works link", () => {
    render(<TripMapCard variant="frame" />);
    expect(screen.getByText("Your trip builds on the map")).toBeVisible();
    expect(
      screen.getByText(
        "Compare places in the UK or abroad, check real fares, weather, events and FCDO advice, then map your days — or switch to Explore.",
      ),
    ).toBeVisible();
    for (const label of ["Live", "Cached", "Not known"]) {
      expect(screen.getByText(label)).toBeVisible();
    }
    expect(screen.getByRole("link", { name: /How Layover works/ })).toHaveAttribute(
      "href",
      "/how-it-works",
    );
  });

  it("the preview variant keeps its text on the scrim", () => {
    const { container } = render(<TripMapCard variant="preview" />);
    expect(screen.getByText("Your trip builds on the map")).toBeVisible();
    expect(
      screen.getByText(
        "Compare places in the UK or abroad, check real fares, events and FCDO advice, and plan each day.",
      ),
    ).toBeVisible();
    // The scrim token sits behind the text and the text takes the on-photo colour.
    const card = container.firstElementChild as HTMLElement;
    expect(card.className).toContain("bg-(image:--scrim-photo)");
    expect(card.className).toContain("text-text-on-photo");
  });
});
