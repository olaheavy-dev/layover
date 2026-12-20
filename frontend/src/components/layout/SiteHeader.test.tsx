import { render, screen, within } from "@testing-library/react";

import { SiteHeader } from "./SiteHeader";

describe("SiteHeader", () => {
  it("marks Plan as the current page on the welcome page", () => {
    render(<SiteHeader current="plan" />);
    const nav = screen.getByRole("navigation", { name: "Main" });
    expect(within(nav).getByRole("link", { name: "Plan" })).toHaveAttribute("aria-current", "page");
    expect(within(nav).getByRole("link", { name: "Plan" })).toHaveAttribute("href", "/");
    const explore = within(nav).getByRole("link", { name: "Explore" });
    expect(explore).toHaveAttribute("href", "/explore");
    expect(explore).not.toHaveAttribute("aria-current");
  });

  it("marks Explore on the Explore page", () => {
    render(<SiteHeader current="explore" />);
    const nav = screen.getByRole("navigation", { name: "Main" });
    expect(within(nav).getByRole("link", { name: "Explore" })).toHaveAttribute(
      "aria-current",
      "page",
    );
    expect(within(nav).getByRole("link", { name: "Plan" })).not.toHaveAttribute("aria-current");
  });

  it("hides the switcher below 640 px and shows it from there", () => {
    render(<SiteHeader current="plan" />);
    const nav = screen.getByRole("navigation", { name: "Main" });
    expect(nav).toHaveClass("hidden");
    expect(nav).toHaveClass("sm:flex");
  });

  it("marks neither when current is null", () => {
    render(<SiteHeader current={null} />);
    expect(document.querySelector('[aria-current="page"]')).toBeNull();
  });

  it("names How it works even when its text is hidden", () => {
    render(<SiteHeader current="plan" />);
    const link = screen.getByRole("link", { name: "How it works" });
    expect(link).toHaveAttribute("href", "/how-it-works");
    // Below 640 px the text is visually hidden and the link is a 44 px circle.
    expect(link.querySelector("span")).toHaveClass("sr-only");
    expect(link.className).toContain("size-11");
  });

  it("links the logo home", () => {
    render(<SiteHeader current="plan" />);
    expect(screen.getByRole("link", { name: "Layover, home" })).toHaveAttribute("href", "/");
  });

  it("can drop the Plan and Explore links and replace the end", () => {
    render(<SiteHeader current={null} nav={false} end={<a href="/x">Own end</a>} />);
    expect(screen.queryByRole("navigation", { name: "Main" })).not.toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Own end" })).toBeInTheDocument();
    expect(screen.queryByRole("link", { name: "How it works" })).not.toBeInTheDocument();
  });
});
