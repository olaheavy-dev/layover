import { render, screen } from "@testing-library/react";

import { SiteFooter } from "./SiteFooter";

describe("SiteFooter", () => {
  it("links to the privacy page, 44 px high", () => {
    render(<SiteFooter />);
    const link = screen.getByRole("link", { name: "Privacy" });
    expect(link).toHaveAttribute("href", "/privacy");
    expect(link).toHaveClass("min-h-11");
    expect(link).not.toHaveClass("-ml-2");
  });

  it("flush pulls the link's padding outside the content edge, so its text lines up", () => {
    render(<SiteFooter flush />);
    expect(screen.getByRole("link", { name: "Privacy" })).toHaveClass("-ml-2");
  });

  it("adds an Explore link that shows only below 640 px when asked", () => {
    render(<SiteFooter explore />);
    const link = screen.getByRole("link", { name: "Explore places" });
    expect(link).toHaveAttribute("href", "/explore");
    expect(link).toHaveClass("sm:hidden", "min-h-11");
  });

  it("has no Explore link by default", () => {
    render(<SiteFooter />);
    expect(screen.queryByRole("link", { name: "Explore places" })).toBeNull();
  });
});
