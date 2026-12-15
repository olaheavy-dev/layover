import { render, screen, within } from "@testing-library/react";

import { PROMISES } from "@/app/how-it-works/content";
import { expectNoEmDash } from "@/test/copy";

import { PromisePills } from "./PromisePills";

describe("PromisePills", () => {
  it("shows the six promises", () => {
    render(<PromisePills promises={PROMISES} />);
    const items = within(screen.getByRole("list", { name: "The six promises" })).getAllByRole(
      "listitem",
    );
    expect(items.map((item) => item.textContent)).toEqual([
      "No invented facts",
      "Freshness on every figure",
      "Maths done in code",
      "Missing is never £0",
      "No scraping",
      "Official FCDO links",
    ]);
  });

  it("gives each pill its amber dot", () => {
    const { container } = render(<PromisePills promises={PROMISES} />);
    expect(container.querySelectorAll("[data-promise-dot]")).toHaveLength(PROMISES.length);
  });

  it("shows no explanation lines", () => {
    // Owner's answer to Q1, 14 Dec 2026: "Drop them". A pill holds its name and nothing else.
    const { container } = render(<PromisePills promises={PROMISES} />);
    expect(container.querySelectorAll("p")).toHaveLength(0);
    for (const item of screen.getAllByRole("listitem")) {
      // The only child is the amber dot, a picture hidden from assistive technology.
      expect(item.children).toHaveLength(1);
      expect(item.children[0]).toHaveAttribute("aria-hidden", "true");
    }
    expectNoEmDash(container);
  });
});
