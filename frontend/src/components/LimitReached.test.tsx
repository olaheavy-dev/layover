import { render, screen } from "@testing-library/react";

import { expectNoEmDash } from "@/test/copy";

import { LimitReached } from "./LimitReached";

describe("LimitReached", () => {
  it("shows the board's notice as a status", () => {
    render(<LimitReached />);
    const notice = screen.getByRole("status");
    expect(notice).toHaveTextContent("You have reached the limit for planning");
    expect(notice).toHaveTextContent(
      "Layover limits how much each visitor can plan. You can plan again when the limit resets, later on.",
    );
    expect(notice).toHaveTextContent("Your trip is still here. You can read it and share it.");
  });

  it("has a heading that names the notice", () => {
    render(<LimitReached />);
    expect(screen.getByRole("heading", { name: "You have reached the limit for planning" }));
    expect(screen.getByRole("status")).toHaveAccessibleName(
      "You have reached the limit for planning",
    );
  });

  it("states no number", () => {
    const { container } = render(<LimitReached />);
    // The quota is not set yet (decision 0011, rule 1): no figure of any kind in the notice.
    expect(container.textContent ?? "").not.toMatch(/\d/);
    expectNoEmDash(container);
  });

  it("shows the spot art with its alt text", () => {
    render(<LimitReached />);
    expect(
      screen.getByRole("img", {
        name: "A vintage amber suitcase resting beside a steaming cup of coffee.",
      }),
    ).toHaveAttribute("src", "/illustrations/paused-journey.webp");
  });
});
