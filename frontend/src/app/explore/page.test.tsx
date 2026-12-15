import { render, screen } from "@testing-library/react";

import Explore from "./page";

describe("Explore", () => {
  it("says Explore is coming soon and links back to planning", () => {
    render(<Explore />);
    expect(screen.getAllByRole("heading", { level: 1 })).toHaveLength(1);
    expect(screen.getByRole("heading", { level: 1 })).toHaveTextContent("Explore is coming soon");
    expect(screen.getByRole("link", { name: "Plan a trip" })).toHaveAttribute("href", "/");
  });

  it("marks Explore as the current page in the header", () => {
    render(<Explore />);
    expect(screen.getByRole("link", { name: "Explore" })).toHaveAttribute("aria-current", "page");
  });

  it("has a footer with the Privacy link", () => {
    render(<Explore />);
    expect(screen.getByRole("link", { name: "Privacy" })).toHaveAttribute("href", "/privacy");
  });
});
