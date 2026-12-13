import { render, screen, within } from "@testing-library/react";

import { ErrorNote } from "./PlaceParts";
import { renderLive } from "./testing";

describe("ErrorNote", () => {
  it("alert wraps only the message", () => {
    renderLive(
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

  it("a saved error note is not an alert", () => {
    render(
      <ErrorNote message="Layover could not check this just now.">
        <a href="https://example.com/">Search elsewhere</a>
      </ErrorNote>,
    );
    expect(screen.queryByRole("alert")).toBeNull();
    expect(screen.queryByRole("status")).toBeNull();
    expect(screen.getByText("Unavailable")).toBeInTheDocument();
    expect(screen.getByText("Layover could not check this just now.")).toBeInTheDocument();
  });

  it("a live error note is an alert", () => {
    renderLive(<ErrorNote message="Layover could not check this just now." />);
    expect(screen.getByRole("alert")).toHaveTextContent(
      "UnavailableLayover could not check this just now.",
    );
  });

  it("no Try again in a widget error", () => {
    render(<ErrorNote message="Layover could not check this just now." />);
    expect(screen.queryByRole("button")).toBeNull();
  });
});
