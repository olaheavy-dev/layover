import { render, screen, within } from "@testing-library/react";

import { ErrorNote } from "./PlaceParts";

describe("ErrorNote", () => {
  it("alert wraps only the message", () => {
    render(
      <ErrorNote message="Layover could not check this just now.">
        <a href="https://example.com/">Search elsewhere</a>
      </ErrorNote>,
    );
    const alert = screen.getByRole("alert");
    // The alert reads "Unavailable" and the message, and nothing else.
    expect(alert).toHaveTextContent("UnavailableLayover could not check this just now.");
    expect(within(alert).queryByRole("button")).toBeNull();
    expect(within(alert).queryByRole("link")).toBeNull();
    // The link is still on the page, outside the alert.
    expect(screen.getByRole("link", { name: "Search elsewhere" })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Try again" })).toBeNull();
  });

  it("no Try again in a widget error", () => {
    render(<ErrorNote message="Layover could not check this just now." />);
    expect(screen.queryByRole("button")).toBeNull();
  });
});
