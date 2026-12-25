import { render, screen, within } from "@testing-library/react";

import { Choices } from "./Choices";
import { InChatLog } from "./InChatLog";
import { sampleOf, sampleStates, TEST_NOW } from "./testing";
import { cachedAges } from "@/components/widgets/testing";

beforeAll(() => {
  vi.useFakeTimers({ toFake: ["Date"] });
  vi.setSystemTime(TEST_NOW);
});
afterAll(() => vi.useRealTimers());

// Source: schemas/samples/widgets/choices and "Several airports" in docs/design/boards/sample-data.md.
// Working: the sample's data_date is 15 Nov 2026 and "today" is 18 Nov 2026, so 3 days old.
describe("Choices", () => {
  it("is tested against every sample state", async () => {
    expect((await sampleStates("choices")).sort()).toEqual(["chosen", "filled", "loading"]);
  });

  it("filled: the question, one button for each option the source offered, and the label", async () => {
    render(<Choices widget={await sampleOf("choices", "filled")} />);
    const group = screen.getByRole("group", { name: "Which London airport would you fly from?" });
    const names = within(group)
      .getAllByRole("button")
      .map((b) => b.textContent);
    expect(names).toEqual([
      "Any London airport",
      "London Heathrow (LHR)",
      "London Gatwick (LGW)",
      "London Stansted (STN)",
      "London Luton (LTN)",
      "London City (LCY)",
    ]);
    expect(cachedAges(screen)).toContain("3 days old");
    expect(screen.getByText(/OurAirports/)).toBeInTheDocument();
    expect(screen.getByText(/Nothing is searched until you pick one/)).toBeInTheDocument();
    expect(screen.getByText("Or type your own answer.")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /somewhere else/i })).not.toBeInTheDocument();
  });

  it("after a pick: the chosen option is pressed, every button is disabled, the notes go", async () => {
    render(<Choices widget={await sampleOf("choices", "chosen")} />);
    for (const button of screen.getAllByRole("button")) expect(button).toBeDisabled();
    expect(screen.queryByText(/Nothing is searched until you pick one/)).not.toBeInTheDocument();
    expect(screen.queryByText("Or type your own answer.")).not.toBeInTheDocument();
    expect(screen.getByRole("button", { name: "London Gatwick (LGW)" })).toHaveAttribute(
      "aria-pressed",
      "true",
    );
    expect(screen.getByRole("button", { name: "London Heathrow (LHR)" })).toHaveAttribute(
      "aria-pressed",
      "false",
    );
  });

  it("two widgets on one page each keep their own question as the group's name", async () => {
    const filled = await sampleOf("choices", "filled");
    render(
      <>
        <Choices widget={filled} />
        <Choices widget={{ ...filled, question: "Which airport do you mean?" }} />
      </>,
    );
    expect(
      screen.getByRole("group", { name: "Which London airport would you fly from?" }),
    ).toBeInTheDocument();
    expect(screen.getByRole("group", { name: "Which airport do you mean?" })).toBeInTheDocument();
  });

  it("loading: a busy status and no buttons", async () => {
    render(<Choices widget={await sampleOf("choices", "loading")} />);
    expect(screen.getByRole("status")).toHaveTextContent("Layover is looking up the choices");
    expect(document.querySelector("section")).toHaveAttribute("aria-busy", "true");
    expect(screen.queryByRole("button")).not.toBeInTheDocument();
  });
});

describe("Choices loading and the chat log", () => {
  it("is not its own live region inside the chat log", async () => {
    render(
      <InChatLog.Provider value>
        <Choices widget={await sampleOf("choices", "loading")} />
      </InChatLog.Provider>,
    );
    expect(screen.queryByRole("status")).not.toBeInTheDocument();
    expect(screen.getByText("Layover is looking up the choices")).toBeInTheDocument();
  });

  it("still announces itself in the trip panel", async () => {
    render(<Choices widget={await sampleOf("choices", "loading")} />);
    expect(screen.getByRole("status")).toHaveTextContent("Layover is looking up the choices");
  });
});

describe("Choices look (3b)", () => {
  it("rows are 44 px choice-radius buttons with a chevron, the group option with the stronger border", async () => {
    const { container } = render(<Choices widget={await sampleOf("choices", "filled")} />);
    const buttons = screen.getAllByRole("button");
    for (const button of buttons) {
      expect(button).toHaveClass("min-h-11", "rounded-choice");
      expect(button.querySelector("svg")).toBeInTheDocument();
    }
    expect(buttons[0]).toHaveClass("shadow-sm");
    expect(buttons[1]).not.toHaveClass("shadow-sm");
    expect(container.querySelector("section")).toHaveClass("rounded-card");
  });

  it("each state has one border colour class, and the group's is strong in dark too", async () => {
    render(<Choices widget={await sampleOf("choices", "filled")} />);
    const buttons = screen.getAllByRole("button");
    const group = buttons.find((b) => b.className.includes("shadow-sm")) as HTMLElement;
    const plain = buttons.find((b) => !b.className.includes("shadow-sm")) as HTMLElement;
    const base = (el: HTMLElement) =>
      el.className.split(/\s+/).filter((c) => /^border-(border|text)-/.test(c));
    expect(base(group)).toEqual(["border-text-secondary"]);
    expect(group).toHaveClass("dark:border-text-primary");
    expect(base(plain)).toEqual(["border-border-control"]);
  });

  it("a list of single airports singles none out", async () => {
    // airports.py find_departure: several matched airports outside one group give airports only.
    const filled = await sampleOf("choices", "filled");
    const airports = (filled.options ?? []).filter((o) => o.departure?.kind === "airport");
    render(<Choices widget={{ ...filled, options: airports }} />);
    for (const button of screen.getAllByRole("button")) expect(button).not.toHaveClass("shadow-sm");
  });
});

// Step 3: a choice of places. Nothing is about to be searched, so that line goes, and the list
// comes from Wikidata (spec 6a.2).
describe("Choices between places", () => {
  const barcelona = (id: string, label: string) => ({
    label,
    value: id,
    place: {
      id,
      name: "Barcelona",
      country: label,
      kind: "town" as const,
      country_code: null,
      position: null,
      facts_at: null,
    },
  });
  const widget = {
    kind: "choices" as const,
    state: "filled" as const,
    question: "Which Barcelona should this trip be about?",
    sets_place: true,
    options: [
      barcelona("Q1492", "Barcelona, Spain"),
      barcelona("Q189812", "Barcelona, Venezuela"),
      { label: "Not yet", value: "not_yet" },
    ],
    sources: [],
  };

  it("drops the line about searching", () => {
    render(<Choices widget={widget} />);
    expect(screen.getByText("Or type your own answer.")).toBeInTheDocument();
    expect(screen.queryByText(/Nothing is searched/)).not.toBeInTheDocument();
  });

  it("names Wikidata while loading, and promises nothing about searching", () => {
    const { container } = render(
      <Choices widget={{ ...widget, state: "loading", question: null, options: null }} />,
    );
    expect(container.querySelector("footer")).toHaveTextContent("Wikidata");
    expect(screen.queryByText(/Nothing is searched/)).not.toBeInTheDocument();
  });
});

// An entry or safety question asked about a shared name (#435; design 6c.5).
it("gives the official travel advice link while the place is unknown", async () => {
  const sample = (await sampleOf("choices", "filled")) as Parameters<typeof Choices>[0]["widget"];
  render(<Choices widget={{ ...sample, link: "https://www.gov.uk/foreign-travel-advice" }} />);
  expect(screen.getByRole("link", { name: "Read the official travel advice" })).toHaveAttribute(
    "href",
    "https://www.gov.uk/foreign-travel-advice",
  );
});
