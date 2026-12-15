import { render, screen } from "@testing-library/react";

import { expectNoEmDash } from "@/test/copy";

import NotFound from "./not-found";

describe("Link not found", () => {
  it("shows the board's wording under one h1, without saying whether a trip existed", () => {
    render(<NotFound />);
    expect(screen.getAllByRole("heading", { level: 1 })).toHaveLength(1);
    expect(screen.getByRole("heading", { level: 1 })).toHaveTextContent("This link does not work");
    expect(screen.getByText("Link not found")).toBeInTheDocument();
    expect(
      screen.getByText(
        "The address may be wrong, or the link may no longer work. Check that you copied all of it.",
      ),
    ).toBeInTheDocument();
  });

  it("offers Plan a new trip and How Layover works", () => {
    render(<NotFound />);
    expect(screen.getByRole("link", { name: "Plan a new trip" })).toHaveAttribute("href", "/");
    expect(screen.getByRole("link", { name: "How Layover works" })).toHaveAttribute(
      "href",
      "/how-it-works",
    );
  });

  it("marks neither Plan nor Explore as current", () => {
    render(<NotFound />);
    for (const name of ["Plan", "Explore"]) {
      expect(screen.getByRole("link", { name })).not.toHaveAttribute("aria-current");
    }
    expect(screen.getByRole("link", { name: "Layover, home" })).toHaveAttribute("href", "/");
  });

  it("shows the lost-link art with its alt text", () => {
    const { container } = render(<NotFound />);
    expect(
      screen.getByRole("img", {
        name: "A brass compass, a luggage tag on a cord and a folded paper map.",
      }),
    ).toHaveAttribute("src", "/illustrations/lost-link.webp");
    expectNoEmDash(container);
  });
});
