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
    // The passage's own page, named by its heading for a screen reader.
    expect(screen.getByRole("link", { name: "Sample: Sample heading" })).toHaveAttribute(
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

describe("Passages, a travel guide", () => {
  it("empty: says nothing is quoted, not that something is still to come", async () => {
    const widget = (await sampleOf("passages", "filled")) as Parameters<
      typeof Passages
    >[0]["widget"];
    render(<Passages widget={{ ...widget, state: "empty", passages: [] }} />);
    expect(screen.getByText("Nothing is quoted.")).toBeInTheDocument();
    expect(screen.queryByText("Nothing to show yet")).toBeNull();
  });

  it("breaks a long word rather than widening the card", async () => {
    render(<Passages widget={await sampleOf("passages", "filled")} />);
    expect(screen.getByText("Sample passage, not real advice.")).toHaveClass("wrap-anywhere");
  });
});

describe("Passages, where a quote is from", () => {
  it("puts the source, the date and the licence on one line under the quote", async () => {
    render(<Passages widget={await sampleOf("passages", "filled")} />);
    const line = screen.getByText(/Updated 18 November 2026/).closest("p")!;
    expect(line.textContent).toBe(
      "Sample: Sample heading · Updated 18 November 2026 · Sample licence",
    );
    expect(line.previousElementSibling?.tagName).toBe("BLOCKQUOTE");
  });

  it("lets a long heading break", async () => {
    render(<Passages widget={await sampleOf("passages", "filled")} />);
    expect(screen.getByRole("heading", { level: 4 })).toHaveClass("wrap-anywhere");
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

  it("lets a long part name or heading break", async () => {
    render(<Passages widget={await advice()} />);
    for (const part of screen.getAllByRole("heading", { level: 4 })) {
      expect(part).toHaveClass("wrap-anywhere");
    }
    expect(screen.getByText("Visas").closest("summary")!.firstElementChild).toHaveClass(
      "min-w-0",
      "wrap-anywhere",
    );
  });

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
    expect(quoted).toHaveClass("whitespace-pre-wrap");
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

// GOV.UK's "Entry requirements" part opens with a heading of the same name.
describe("Passages, a part whose first heading has its name", () => {
  async function doubled() {
    const widget = (await sampleOf("passages", "filled")) as Parameters<
      typeof Passages
    >[0]["widget"];
    const passage = widget.passages![0]!;
    const made = (id: string, heading: string, text: string) => ({
      ...passage,
      id,
      heading,
      group: "Entry requirements",
      open: false,
      text,
    });
    return {
      ...widget,
      passages: [
        made("a", "Entry requirements", "A sample rule."),
        made("b", "Visa requirements", "A sample visa rule."),
      ],
    };
  }

  it("shows the name once, names the part and still opens by its name", async () => {
    render(<Passages widget={await doubled()} />);
    expect(screen.getAllByText("Entry requirements", { exact: true })).toHaveLength(1);
    expect(screen.getByRole("region", { name: "Entry requirements" })).toBeInTheDocument();
    const name = screen.getByText("Entry requirements");
    expect(name.closest("summary")).not.toBeNull();
    fireEvent.click(name);
    expect(name.closest("details")!.open).toBe(true);
  });

  it("keeps the indent of a list inside a list", async () => {
    const widget = await doubled();
    widget.passages[0]!.text = "• one\n  • inside";
    render(<Passages widget={widget} />);
    expect(screen.getByText(/inside/)).toHaveClass("whitespace-pre-wrap");
  });
});

async function quoted() {
  return (await sampleOf("passages", "filled")) as Parameters<typeof Passages>[0]["widget"];
}

describe("Passages, the card's title", () => {
  it("says what the card is", async () => {
    render(<Passages widget={{ ...(await quoted()), title: "Travel guide: Lisbon" }} />);
    expect(screen.getByRole("heading", { name: "Travel guide: Lisbon" })).toBeInTheDocument();
  });

  it("shows the place on a card saved without a title", async () => {
    const widget = await quoted();
    render(<Passages widget={{ ...widget, title: null }} />);
    expect(screen.getByRole("heading", { name: widget.place })).toBeInTheDocument();
  });
});

describe("Passages, nothing to quote", () => {
  it.each(["empty", "error", "not_known"] as const)(
    "draws no card for a hidden %s one",
    async (state) => {
      const widget = await quoted();
      const { container } = render(
        <Passages widget={{ ...widget, state, passages: [], hidden: true }} />,
      );
      expect(container).toBeEmptyDOMElement();
    },
  );
});

describe("Passages, a safety warning", () => {
  it("links GOV.UK's travel advice under the quotes", async () => {
    // Source: the owner's wording of 25 Dec 2026 and GOV.UK's page address for Portugal.
    const url = "https://www.gov.uk/foreign-travel-advice/portugal";
    render(
      <Passages widget={{ ...(await quoted()), advice_link: { country: "Portugal", url } }} />,
    );
    const link = screen.getByRole("link", { name: "GOV.UK's travel advice for Portugal" });
    expect(link).toHaveAttribute("href", url);
    const line = link.closest("p")!;
    expect(line.textContent).toBe(
      "For official safety advice, see GOV.UK's travel advice for Portugal.",
    );
    expect(
      screen.getByRole("list").compareDocumentPosition(line) & Node.DOCUMENT_POSITION_FOLLOWING,
    ).toBeTruthy();
  });

  it("names no country where GOV.UK has no page for the place", async () => {
    // Source: the owner's short line of 25 Dec 2026.
    const url = "https://www.gov.uk/foreign-travel-advice";
    render(<Passages widget={{ ...(await quoted()), advice_link: { country: null, url } }} />);
    const link = screen.getByRole("link", { name: "GOV.UK's travel advice" });
    expect(link).toHaveAttribute("href", url);
    expect(link.closest("p")!.textContent).toBe(
      "For official safety advice, see GOV.UK's travel advice.",
    );
  });

  it("says nothing of it for quotes with no warning", async () => {
    render(<Passages widget={await quoted()} />);
    expect(screen.queryByText(/official safety advice/)).toBeNull();
  });
});

describe("Passages, a heading with its part's name", () => {
  it("is bold, and still breaks a long word", async () => {
    const widget = await quoted();
    const passage = { ...widget.passages![0]!, heading: "Sample part", group: "Sample part" };
    render(<Passages widget={{ ...widget, passages: [passage] }} />);
    expect(screen.getByText("Sample part")).toHaveClass("wrap-anywhere", "font-semibold");
  });
});
