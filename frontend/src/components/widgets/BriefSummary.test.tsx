import { render, screen } from "@testing-library/react";

import { PinsProvider } from "@/components/chat/pins";

import { BriefSummary } from "./BriefSummary";
import { sampleOf, sampleStates, TEST_NOW } from "./testing";

beforeAll(() => {
  vi.useFakeTimers({ toFake: ["Date"] });
  vi.setSystemTime(TEST_NOW);
});
afterAll(() => vi.useRealTimers());

const CHIPS = [
  "From Manchester (MAN)",
  "May 2027 · 5 nights",
  "2 adults",
  "£800 in total",
  "Warm, relaxed, good food",
];

describe("BriefSummary", () => {
  it("is tested against every sample state", async () => {
    expect((await sampleStates("brief_summary")).sort()).toEqual([
      "confirmed",
      "editing",
      "filled",
      "loading",
      "waiting",
    ]);
  });

  it("loading: shows a busy status and no chips", async () => {
    render(<BriefSummary widget={await sampleOf("brief_summary", "loading")} />);
    expect(screen.getByRole("heading", { name: "Your brief" })).toBeInTheDocument();
    expect(screen.getByRole("status")).toHaveTextContent("Loading Your brief");
    expect(screen.queryByText("2 adults")).not.toBeInTheDocument();
  });

  it.each(["filled", "waiting"])(
    "%s: every field as a chip, with Confirm and Edit",
    async (state) => {
      render(<BriefSummary widget={await sampleOf("brief_summary", state)} />);
      for (const chip of CHIPS)
        expect(screen.getByRole("button", { name: `${chip} (edit)` })).toBeInTheDocument();
      expect(screen.getByText("Waiting for your OK")).toBeInTheDocument();
      expect(screen.getByText(/Nothing is searched until you confirm/)).toBeInTheDocument();
      expect(screen.getByRole("button", { name: "Confirm brief" })).toBeInTheDocument();
      expect(screen.getByRole("button", { name: "Edit brief" })).toBeInTheDocument();
    },
  );

  it("editing: the budget chip becomes a field with Save and Cancel", async () => {
    render(<BriefSummary widget={await sampleOf("brief_summary", "editing")} />);
    expect(screen.getByLabelText("Budget")).toHaveValue("£800");
    expect(screen.getByRole("button", { name: "Save" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Cancel" })).toBeInTheDocument();
    expect(screen.getByText(/Press Enter to save/)).toBeInTheDocument();
    expect(screen.queryByText("£800 in total")).not.toBeInTheDocument();
    expect(screen.getByRole("button", { name: /From Manchester/ })).toBeInTheDocument();
  });

  it("confirmed: plain chips, 'Confirmed by you' and an Edit button", async () => {
    render(<BriefSummary widget={await sampleOf("brief_summary", "confirmed")} />);
    for (const chip of CHIPS) expect(screen.getByText(chip)).toBeInTheDocument();
    expect(screen.getByText("Confirmed by you")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Edit" })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Confirm brief" })).not.toBeInTheDocument();
  });

  it("leaves out a chip for a field that is missing, and never guesses one", async () => {
    const widget = {
      ...(await sampleOf("brief_summary", "confirmed")),
      budget: null,
      adults: null,
    };
    render(<BriefSummary widget={widget} />);
    expect(screen.queryByText(/in total/)).not.toBeInTheDocument();
    expect(screen.queryByText(/adult/)).not.toBeInTheDocument();
    expect(screen.getByText("From Manchester (MAN)")).toBeInTheDocument();
  });

  it("says 1 adult and 1 night in the singular", async () => {
    const widget = { ...(await sampleOf("brief_summary", "confirmed")), adults: 1, nights: 1 };
    render(<BriefSummary widget={widget} />);
    expect(screen.getByText("1 adult")).toBeInTheDocument();
    expect(screen.getByText("May 2027 · 1 night")).toBeInTheDocument();
  });
});

// Children join the adults chip (sample-data.md, "The brief"). Working: 2 adults and 1 child read
// "2 adults, 1 child"; 0 children read "2 adults, no children"; no number is no mention at all.
describe("BriefSummary children", () => {
  it.each([
    [1, "2 adults, 1 child"],
    [2, "2 adults, 2 children"],
    [0, "2 adults, no children"],
  ])("%s children: the adults chip reads '%s'", async (children, chip) => {
    const widget = { ...(await sampleOf("brief_summary", "confirmed")), children };
    render(<BriefSummary widget={widget} />);
    expect(screen.getByText(chip)).toBeInTheDocument();
  });

  it("does not mention children when the brief has none set", async () => {
    render(<BriefSummary widget={await sampleOf("brief_summary", "confirmed")} />);
    expect(screen.queryByText(/child/)).not.toBeInTheDocument();
  });

  it("shows children alone when there is no adults count yet", async () => {
    const widget = {
      ...(await sampleOf("brief_summary", "confirmed")),
      adults: null,
      children: 1,
    };
    render(<BriefSummary widget={widget} />);
    expect(screen.getByText("1 child")).toBeInTheDocument();
  });
});

describe("BriefSummary look (3b)", () => {
  it("the editable chips are 44 px pills with a pencil", async () => {
    render(<BriefSummary widget={await sampleOf("brief_summary", "waiting")} />);
    const chip = screen.getAllByRole("button", { name: /\(edit\)/ })[0] as HTMLElement;
    expect(chip).toHaveClass("min-h-11", "rounded-full");
    expect(chip.querySelector("svg")).toBeInTheDocument();
  });

  it("Confirm brief is the primary pill and Edit brief the outline pill", async () => {
    render(<BriefSummary widget={await sampleOf("brief_summary", "waiting")} />);
    expect(screen.getByRole("button", { name: "Confirm brief" })).toHaveClass(
      "rounded-full",
      "bg-bg-inverse",
    );
    expect(screen.getByRole("button", { name: "Edit brief" })).toHaveClass(
      "rounded-full",
      "border",
    );
  });
});

describe("BriefSummary kicker (3b)", () => {
  it("the state line is the kicker, above the title", async () => {
    render(<BriefSummary widget={await sampleOf("brief_summary", "waiting")} />);
    const kicker = screen.getByText("Waiting for your OK");
    const title = screen.getByRole("heading", { name: "Your brief" });
    expect(kicker.compareDocumentPosition(title) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
    expect(kicker).toHaveClass("uppercase");
  });

  it("an editable chip has a visible outline and its own hover, not the card's", async () => {
    render(<BriefSummary widget={await sampleOf("brief_summary", "waiting")} />);
    const chip = screen.getAllByRole("button", { name: /\(edit\)/ })[0] as HTMLElement;
    expect(chip).toHaveClass("border-border-control", "min-h-11", "px-4");
    expect(chip.className).not.toMatch(/\bmin-h-9\b|\bpx-3\b|hover:bg-bg-secondary/);
    expect(chip.className).toContain("hover:bg-(--tint-surface-chip)");
  });
});

// Step 3: once the trip has a place, the brief no longer says nothing is searched (spec 6f).
describe("BriefSummary on a trip with a place", () => {
  const lisbon = {
    id: "Q597",
    name: "Lisbon",
    country: "Portugal",
    country_code: "PT",
    kind: "town" as const,
    position: null,
    facts_at: null,
  };

  it("keeps the advice to tap a part and drops the promise about searching", async () => {
    render(
      <PinsProvider tripId="AbCdEfGhIjKlMnOpQrStUv" initial={[]} place={lisbon}>
        <BriefSummary widget={await sampleOf("brief_summary", "waiting")} />
      </PinsProvider>,
    );
    expect(screen.getByText("Tap a part to change it.")).toBeInTheDocument();
    expect(screen.queryByText(/Nothing is searched/)).not.toBeInTheDocument();
  });
});
