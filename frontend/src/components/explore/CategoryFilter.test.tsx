import { fireEvent, render, screen } from "@testing-library/react";
import { vi } from "vitest";

import { expectNoEmDash } from "@/test/copy";

import { CategoryFilter } from "./CategoryFilter";
import { ExploreSections } from "./ExploreSections";
import { explorePins } from "./explorePins";
import { result } from "./fixtures";

describe("CategoryFilter", () => {
  it("offers All, Dining and Sights, and no Events until events exist", () => {
    const { container } = render(<CategoryFilter value="all" onChange={() => {}} />);
    expect(screen.getAllByRole("button").map((b) => b.textContent)).toEqual([
      "All",
      "Dining",
      "Sights",
    ]);
    expectNoEmDash(container);
  });

  it("shows Events when they are offered", () => {
    render(<CategoryFilter value="all" onChange={() => {}} events />);
    expect(screen.getByRole("button", { name: "Events" })).toBeInTheDocument();
  });

  it("marks the chosen pill and reports a change", () => {
    const onChange = vi.fn();
    render(<CategoryFilter value="dining" onChange={onChange} />);
    expect(screen.getByRole("button", { name: "Dining" })).toHaveAttribute("aria-pressed", "true");
    fireEvent.click(screen.getByRole("button", { name: "Sights" }));
    expect(onChange).toHaveBeenCalledWith("sights");
  });

  it("narrows the cards and the pins together", () => {
    const data = result();
    for (const filter of ["dining", "sights"] as const) {
      const { unmount } = render(
        <ExploreSections
          result={data}
          filter={filter}
          selectedId={null}
          onSelect={() => {}}
          onRetry={() => {}}
        />,
      );
      const cards = screen.getAllByRole("heading", { level: 3 }).length;
      expect(cards).toBe(explorePins(data, filter).length);
      unmount();
    }
  });
});
