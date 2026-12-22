import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { Passages } from "./Passages";
import { sampleOf } from "./testing";

describe("Passages", () => {
  it("quotes the text with its link, licence and date", async () => {
    // Source: schemas/samples/widgets/passages/filled.json (updated_on 2026-11-18).
    render(<Passages widget={await sampleOf("passages", "filled")} />);
    expect(screen.getByText("Sample passage, not real advice.").tagName).toBe("BLOCKQUOTE");
    expect(screen.getByText(/18 November 2026/)).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Sample licence" })).toHaveAttribute(
      "href",
      "https://example.com/licence",
    );
    // The first "Sample" link is the passage's own page.
    expect(screen.getByRole("link", { name: "Sample" })).toHaveAttribute(
      "href",
      "https://example.com/portugal",
    );
  });

  it("error: nothing is quoted", async () => {
    render(<Passages widget={await sampleOf("passages", "error")} />);
    expect(screen.queryByText("Sample passage, not real advice.")).toBeNull();
    expect(screen.getByText(/Nothing is quoted/)).toBeInTheDocument();
  });
});

describe("Passages, the date", () => {
  it("says the date is when the page was updated", async () => {
    render(<Passages widget={await sampleOf("passages", "filled")} />);
    expect(screen.getByText(/Updated 18 November 2026/)).toBeInTheDocument();
  });
});
