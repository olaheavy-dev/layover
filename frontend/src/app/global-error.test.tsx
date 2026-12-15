import { fireEvent, render, screen } from "@testing-library/react";

import GlobalError from "./global-error";

// The fonts are Next.js build-time loaders, which a unit test cannot run; the class names stand in.
vi.mock("./fonts", () => ({
  sourceSans: { variable: "sans-class" },
  sourceSerif: { variable: "serif-class" },
}));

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

  it("has no header and depends on no next/image, so a broken layout cannot break it again", () => {
    vi.spyOn(console, "error").mockImplementation(() => {});
    render(<GlobalError error={new Error("x")} retry={() => {}} />, {
      container: document.documentElement,
    });
    expect(screen.queryByRole("banner")).not.toBeInTheDocument();
    expect(screen.queryByRole("link", { name: "Layover, home" })).not.toBeInTheDocument();
    expect(screen.getByRole("img")).not.toHaveAttribute("data-nimg");
    expect(screen.getByRole("link", { name: "Back to Layover" })).toHaveAttribute("href", "/");
    vi.restoreAllMocks();
  });

  it("sets the two font classes on <html>, as the root layout does", () => {
    vi.spyOn(console, "error").mockImplementation(() => {});
    render(<GlobalError error={new Error("x")} retry={() => {}} />, {
      container: document.documentElement,
    });
    expect(document.documentElement).toHaveClass("serif-class", "sans-class");
    vi.restoreAllMocks();
  });
});
