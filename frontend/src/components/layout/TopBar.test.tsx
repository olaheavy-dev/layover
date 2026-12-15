import { render, screen, within } from "@testing-library/react";

import { TopBar } from "./TopBar";

describe("TopBar", () => {
  it("links the logo home and shows How it works and Plan a trip", () => {
    render(<TopBar />);
    expect(screen.getByRole("link", { name: "Layover, home" })).toHaveAttribute("href", "/");
    expect(screen.getByRole("link", { name: "How it works" })).toHaveAttribute(
      "href",
      "/how-it-works",
    );
    expect(screen.getByRole("link", { name: "Plan a trip" })).toHaveAttribute("href", "/");
  });

  it("gives the logo link a 44 px target on a phone", () => {
    render(<TopBar />);
    const home = screen.getByRole("link", { name: "Layover, home" });
    expect(home).toHaveClass("min-h-11", "min-w-11");
  });

  it("shows only the icon on a phone and keeps the words as the name, one line wide above that", () => {
    render(<TopBar />);
    const how = screen.getByRole("link", { name: "How it works" });
    expect(how).toHaveClass("min-w-11");
    expect(within(how).getByText("How it works")).toHaveClass("sr-only", "sm:not-sr-only");
  });

  it("leaves out the How it works link on its own page", () => {
    render(<TopBar action="plan-a-trip" hideHowItWorks />);
    expect(screen.queryByRole("link", { name: "How it works" })).not.toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Plan a trip" })).toBeInTheDocument();
  });

  it("shows no trip action on the not-found page", () => {
    render(<TopBar action="none" />);
    expect(screen.queryByRole("link", { name: /plan/i })).not.toBeInTheDocument();
    expect(screen.queryByRole("button")).not.toBeInTheDocument();
  });

  it("holds no heading, because the page owns the h1", () => {
    render(<TopBar />);
    expect(screen.queryByRole("heading")).not.toBeInTheDocument();
  });

  it("shows the Layover logo as an SVG inside the home link, hidden from screen readers", () => {
    render(<TopBar />);
    const home = screen.getByRole("link", { name: "Layover, home" });
    const svgs = home.querySelectorAll("svg");
    expect(svgs.length).toBe(2);
    svgs.forEach((svg) => expect(svg).toHaveAttribute("aria-hidden", "true"));
    expect(home.innerHTML).toContain("var(--logo-ink)");
    expect(home.innerHTML).not.toMatch(/#[0-9a-fA-F]{6}/);
  });
});
