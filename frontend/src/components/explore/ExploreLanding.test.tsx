import { render, screen, within } from "@testing-library/react";
import { vi } from "vitest";

import { QUICK_PLACES } from "@/lib/explore";
import { expectNoEmDash } from "@/test/copy";

import { ExploreLanding } from "./ExploreLanding";

vi.mock("next/navigation", () => ({ useRouter: () => ({ push: () => {} }) }));

describe("ExploreLanding", () => {
  it("keeps the Privacy link", () => {
    render(<ExploreLanding />);
    expect(screen.getByRole("link", { name: "Privacy" })).toHaveAttribute("href", "/privacy");
  });

  it("starts four places, each one a link to its own page", () => {
    const { container } = render(<ExploreLanding />);
    const links = within(
      screen.getByRole("navigation", { name: "Places to start from" }),
    ).getAllByRole("link");
    expect(links.map((a) => a.getAttribute("href"))).toEqual(
      QUICK_PLACES.map((p) => `/explore/${p.slug}`),
    );
    for (const link of links) expect(link.className).toMatch(/min-h-11/);
    expectNoEmDash(container);
  });

  it("offers Valletta as the fourth place, opening /explore/valletta (#395)", () => {
    render(<ExploreLanding />);
    const links = within(
      screen.getByRole("navigation", { name: "Places to start from" }),
    ).getAllByRole("link");
    expect(links[3]).toHaveTextContent("Valletta");
    expect(links[3]).toHaveAttribute("href", "/explore/valletta");
  });

  it("explains Near me and never says safe", () => {
    const { container } = render(<ExploreLanding />);
    expect(screen.getByText(/only the nearest town/i)).toBeInTheDocument();
    expect(container.textContent).not.toMatch(/\bsafe\b/i);
  });

  it("marks Explore as the current page", () => {
    render(<ExploreLanding />);
    expect(screen.getByRole("link", { name: "Explore" })).toHaveAttribute("aria-current", "page");
  });
});
