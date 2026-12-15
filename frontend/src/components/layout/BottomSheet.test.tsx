import { render, screen } from "@testing-library/react";

import { BottomSheet } from "./BottomSheet";

describe("BottomSheet", () => {
  it("is the sheet the trip page uses: three heights, starting at half", () => {
    render(
      <BottomSheet peek={<p>peek</p>}>
        <p>content</p>
      </BottomSheet>,
    );
    expect(document.querySelector("[data-sheet]")).toHaveAttribute("data-sheet", "half");
    expect(screen.getByRole("button", { name: "Show more" })).toBeInTheDocument();
  });
});
