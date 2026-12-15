import { render, screen, within } from "@testing-library/react";

import Explore from "./page";

vi.mock("next/navigation", () => ({ useRouter: () => ({ push: () => {} }) }));

describe("Explore", () => {
  it("the landing has one h1, search, Near me and four chips, and links to Plan", () => {
    render(<Explore />);
    expect(screen.getAllByRole("heading", { level: 1 })).toHaveLength(1);
    expect(screen.getByRole("heading", { level: 1 })).toHaveTextContent(
      "Where would you like to explore?",
    );
    expect(
      screen.getByRole("combobox", { name: "Search any city or UK town" }),
    ).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Near me" })).toBeInTheDocument();
    const chips = within(
      screen.getByRole("navigation", { name: "Places to start from" }),
    ).getAllByRole("link");
    expect(chips).toHaveLength(4);
    // "Plan" in the header's switcher is the way back to planning.
    expect(screen.getByRole("link", { name: "Plan" })).toHaveAttribute("href", "/");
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
