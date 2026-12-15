import { render, screen, within } from "@testing-library/react";

import { ErrorNote } from "./PlaceParts";
import { errorBox } from "./testing";

describe("ErrorNote", () => {
  it("the error box wraps only the message", () => {
    render(
      <ErrorNote message="Layover could not check this just now.">
        <a href="https://example.com/">Search elsewhere</a>
      </ErrorNote>,
    );
    const alert = errorBox();
    // The box holds "Unavailable" and the message, and nothing else.
    expect(alert).toHaveTextContent("UnavailableLayover could not check this just now.");
    expect(within(alert).queryByRole("button")).toBeNull();
    expect(within(alert).queryByRole("link")).toBeNull();
    // The link is still on the page, outside the box.
    expect(screen.getByRole("link", { name: "Search elsewhere" })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Try again" })).toBeNull();
  });

  it("an error note has no alert or status role (the chat log announces it, #317)", () => {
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

  it("no Try again in a widget error", () => {
    render(<ErrorNote message="Layover could not check this just now." />);
    expect(screen.queryByRole("button")).toBeNull();
  });
});
