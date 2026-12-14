import { render, screen } from "@testing-library/react";

import { MapControls } from "./MapControls";

describe("MapControls", () => {
  it("shows the sample label only for the sample trip", () => {
    const { rerender } = render(<MapControls sample />);
    expect(screen.getByText("Sample trip")).toBeInTheDocument();
    rerender(<MapControls sample={false} />);
    expect(screen.queryByText("Sample trip")).not.toBeInTheDocument();
  });

  it("names How it works, links it, and keeps Share and ? at 44 px", () => {
    render(<MapControls sample={false} />);
    const how = screen.getByRole("link", { name: "How it works" });
    expect(how).toHaveAttribute("href", "/how-it-works");
    expect(how).toHaveClass("size-11");
    const share = screen.getByRole("button", { name: "Share trip" });
    expect(share).toHaveClass("min-h-11");
  });

  it("leaves Share and ? out when the actions are in the header instead", () => {
    render(<MapControls sample actions={false} />);
    expect(screen.queryByRole("button", { name: "Share trip" })).not.toBeInTheDocument();
    expect(screen.queryByRole("link", { name: "How it works" })).not.toBeInTheDocument();
    expect(screen.getByText("Sample trip")).toBeInTheDocument();
  });

  it("is not drawn below 1280 px, where it would be an empty pill on the map", () => {
    const { container } = render(<MapControls sample actions={false} />);
    // Everything in it is for 1280 px and wider, so the frame itself is too.
    expect(container.firstElementChild).toHaveClass("hidden", "trip:flex");
  });
});
