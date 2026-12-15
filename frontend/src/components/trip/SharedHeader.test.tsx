import { render, screen } from "@testing-library/react";

import { SharedHeader } from "./SharedHeader";

describe("SharedHeader", () => {
  it("shows one Plan your own trip", () => {
    render(<SharedHeader asOf="18 Nov 2026" sample={false} />);
    const links = screen.getAllByRole("link", { name: "Plan your own trip" });
    expect(links).toHaveLength(1);
    expect(links[0]).toHaveAttribute("href", "/");
    expect(links[0]).toHaveClass("min-h-11");
  });

  it("has no Plan | Explore switcher, and keeps How it works", () => {
    render(<SharedHeader asOf="18 Nov 2026" sample={false} />);
    expect(screen.queryByRole("navigation", { name: "Main" })).not.toBeInTheDocument();
    expect(screen.getByRole("link", { name: "How it works" })).toHaveAttribute(
      "href",
      "/how-it-works",
    );
  });

  it("names the share date in the badge, and says only Shared trip without one", () => {
    const { rerender } = render(<SharedHeader asOf="18 Nov 2026" sample={false} />);
    expect(screen.getByText("Shared trip, as of 18 Nov 2026")).toBeInTheDocument();
    rerender(<SharedHeader asOf={null} sample={false} />);
    expect(screen.getByText("Shared trip")).toBeInTheDocument();
    expect(screen.queryByText(/as of/)).not.toBeInTheDocument();
  });

  it("carries the Sample trip label only for the sample trip", () => {
    const { rerender } = render(<SharedHeader asOf={null} sample />);
    expect(screen.getByText("Sample trip")).toBeInTheDocument();
    rerender(<SharedHeader asOf={null} sample={false} />);
    expect(screen.queryByText("Sample trip")).not.toBeInTheDocument();
  });
});
