import { fireEvent, render, screen } from "@testing-library/react";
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

// Travel advice comes in the page's parts. Each heading opens its own text, so a long page is
// short to look through and nothing is cut.
describe("Passages, a page in parts", () => {
  async function advice() {
    const widget = (await sampleOf("passages", "filled")) as Parameters<
      typeof Passages
    >[0]["widget"];
    const passage = widget.passages![0]!;
    const made = (heading: string, group: string, open: boolean, text: string) => ({
      ...passage,
      id: heading,
      heading,
      group,
      open,
      text,
      url: `https://example.com/portugal#${heading}`,
    });
    return {
      ...widget,
      passages: [
        made("Warnings", "Warnings and insurance", true, "A sample warning."),
        made("Visas", "Entry requirements", false, "A sample rule:\n• one\n• two"),
        made("Passports", "Entry requirements", false, "A sample passport rule."),
      ],
    };
  }

  it("names each part once, in the page's order", async () => {
    render(<Passages widget={await advice()} />);
    expect(screen.getAllByRole("heading", { level: 4 }).map((h) => h.textContent)).toEqual([
      "Warnings and insurance",
      "Entry requirements",
    ]);
  });

  it("shows the open passages and holds the rest behind their headings", async () => {
    render(<Passages widget={await advice()} />);
    const shut = screen.getByText("Visas").closest("details")!;
    expect(shut.open).toBe(false);
    expect(screen.getByText("Warnings").closest("details")!.open).toBe(true);
    fireEvent.click(screen.getByText("Visas"));
    expect(shut.open).toBe(true);
  });

  it("keeps the list's lines, and each passage its own link", async () => {
    render(<Passages widget={await advice()} />);
    const quoted = screen.getByText(/A sample rule/);
    expect(quoted.textContent).toBe("A sample rule:\n• one\n• two");
    expect(quoted).toHaveClass("whitespace-pre-line");
    expect(screen.getByRole("link", { name: "Sample: Visas", hidden: true })).toHaveAttribute(
      "href",
      "https://example.com/portugal#Visas",
    );
  });

  it("says the page's date and licence once", async () => {
    render(<Passages widget={await advice()} />);
    expect(screen.getAllByText(/18 November 2026/)).toHaveLength(1);
    expect(screen.getAllByRole("link", { name: "Sample licence" })).toHaveLength(1);
  });
});
