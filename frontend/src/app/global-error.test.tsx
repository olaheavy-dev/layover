import { fireEvent, render, screen } from "@testing-library/react";

import GlobalError from "./global-error";

// React warns that <html> sits inside a <div> in a test; the page brings its own document in a browser.
describe("GlobalError", () => {
  it("shows the page and Try again", () => {
    const retry = vi.fn();
    vi.spyOn(console, "error").mockImplementation(() => {});
    render(<GlobalError error={new Error("x")} retry={retry} />, {
      container: document.documentElement,
    });
    expect(screen.getByRole("heading", { level: 1 })).toHaveTextContent("Something went wrong");
    fireEvent.click(screen.getByRole("button", { name: "Try again" }));
    expect(retry).toHaveBeenCalledOnce();
    vi.restoreAllMocks();
  });

  it("shows the illustration with its alt text", () => {
    vi.spyOn(console, "error").mockImplementation(() => {});
    render(<GlobalError error={new Error("x")} retry={() => {}} />, {
      container: document.documentElement,
    });
    expect(
      screen.getByRole("img", {
        name: "A vintage amber suitcase resting beside a steaming cup of coffee.",
      }),
    ).toHaveAttribute("src", "/illustrations/paused-journey.webp");
    vi.restoreAllMocks();
  });
});
