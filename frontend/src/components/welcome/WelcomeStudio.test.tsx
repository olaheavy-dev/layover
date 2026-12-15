import { act, fireEvent, render, screen, within } from "@testing-library/react";

import { fakeFetch, sampleRun } from "@/lib/chat/testing";

import { WelcomeStudio } from "./WelcomeStudio";

// The map needs WebGL, which jsdom has not; its own tests are in WelcomeMap.test.tsx.
vi.mock("@/components/map/WelcomeMap", () => ({
  WelcomeMap: ({ variant }: { variant: string }) => <div data-testid={`map-${variant}`} />,
}));

vi.mock("@/lib/nearMe/towns.json", () => ({
  default: { box: [49.0, -11.0, 61.5, 2.5], towns: [["Edinburgh", 55.9533, -3.1883, 1]] },
}));

describe("WelcomeStudio", () => {
  it("asks for the same 80rem width as the layout's CSS breakpoint, and draws the frame map from it", () => {
    const matchMedia = vi.fn((query: string) => ({
      matches: true,
      media: query,
      addEventListener: vi.fn(),
      removeEventListener: vi.fn(),
    }));
    vi.stubGlobal("matchMedia", matchMedia);
    render(<WelcomeStudio />);
    expect(matchMedia).toHaveBeenCalledWith("(min-width: 80rem)");
    expect(screen.getByTestId("map-frame")).toBeInTheDocument();
    vi.unstubAllGlobals();
  });

  it("has one h1, the composer, the caption and four prompts", () => {
    render(<WelcomeStudio />);
    expect(screen.getAllByRole("heading", { level: 1 })).toHaveLength(1);
    expect(screen.getByRole("heading", { level: 1 })).toHaveTextContent("Where to next?");
    expect(
      screen.getByText(
        "Describe a trip in the UK or abroad. Layover compares places, checks real facts and plans your days.",
      ),
    ).toBeInTheDocument();
    expect(screen.getByLabelText("Message to Layover")).toBeInTheDocument();
    expect(
      screen.getByText("Every figure shows its source and age · No account needed"),
    ).toBeInTheDocument();
    const group = screen.getByRole("group", { name: "Or try one of these" });
    expect(within(group).getAllByRole("button")).toHaveLength(4);
  });

  it("shows the Plan and Explore header and the map with its card, and no Chat or Trip tab", () => {
    render(<WelcomeStudio />);
    expect(screen.getByRole("link", { name: "Plan" })).toHaveAttribute("aria-current", "page");
    expect(screen.getByRole("link", { name: "Explore" })).toHaveAttribute("href", "/explore");
    expect(screen.getByText("Your trip builds on the map")).toBeInTheDocument();
    expect(screen.queryByRole("tab")).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Share trip" })).not.toBeInTheDocument();
  });

  it("a prompt sends its text", async () => {
    const fake = fakeFetch([{ events: sampleRun("brief-first-message") }]);
    render(<WelcomeStudio fetch={fake.fetch} />);
    await act(async () => {
      fireEvent.click(
        screen.getByRole("button", { name: "A weekend in Edinburgh, food and sights" }),
      );
    });
    expect(fake.seen[0]?.body).toMatchObject({
      message: { content: "A weekend in Edinburgh, food and sights" },
    });
  });

  it("keeps the polite log", () => {
    render(<WelcomeStudio />);
    const log = screen.getByRole("log", { name: "Conversation with Layover" });
    expect(log).toHaveAttribute("aria-live", "polite");
    expect(log).not.toContainElement(screen.getByRole("heading", { level: 1 }));
    expect(log).not.toContainElement(screen.getByRole("group", { name: "Or try one of these" }));
  });

  it("after a first message, keeps the h1, shows the conversation and the composer, and hides the subline", async () => {
    const fake = fakeFetch([{ events: sampleRun("brief-first-message") }]);
    render(<WelcomeStudio fetch={fake.fetch} />);
    fireEvent.change(screen.getByLabelText("Message to Layover"), {
      target: { value: "Somewhere warm in May" },
    });
    await act(async () => {
      fireEvent.click(screen.getByRole("button", { name: "Send" }));
    });
    const log = screen.getByRole("log", { name: "Conversation with Layover" });
    expect(within(log).getByText("Somewhere warm in May")).toBeInTheDocument();
    expect(screen.getAllByRole("heading", { level: 1 })).toHaveLength(1);
    expect(screen.getByLabelText("Message to Layover")).toBeInTheDocument();
    expect(screen.queryByText(/Layover compares places/)).not.toBeInTheDocument();
    // The prompts follow the conversation once the reply has finished.
    expect(await screen.findByRole("group", { name: "Or try one of these" })).toBeInTheDocument();
  });

  // Moved from ChatColumn.test.tsx ("shows the four example prompts and the message box"), which
  // no longer has prompts: a trip's chat shows none.
  it("shows the four example prompts by name and the message box", () => {
    render(<WelcomeStudio />);
    const group = screen.getByRole("group", { name: "Or try one of these" });
    expect(group.querySelectorAll("button")).toHaveLength(4);
    for (const name of [
      "Somewhere warm in May, not sure where",
      "Do I need a visa for Turkey?",
      "A weekend in Edinburgh, food and sights",
      "Cheapest flights from Bristol in March",
    ]) {
      expect(screen.getByRole("button", { name })).toBeInTheDocument();
    }
    expect(screen.getByLabelText("Message to Layover")).toBeInTheDocument();
  });

  // Moved from ConnectedChat.test.tsx ("on the welcome page, the examples follow the conversation
  // once it has started").
  it("the examples follow the conversation once it has started", async () => {
    const fake = fakeFetch([{ events: sampleRun("declined") }]);
    render(<WelcomeStudio fetch={fake.fetch} />);
    fireEvent.change(screen.getByLabelText("Message to Layover"), {
      target: { value: "Write me a poem about my cat" },
    });
    await act(async () => {
      fireEvent.click(screen.getByRole("button", { name: "Send" }));
    });
    const log = screen.getByRole("log", { name: "Conversation with Layover" });
    await within(log).findByText(/I can't help with that/);
    const examples = screen.getByRole("group", { name: "Or try one of these" });
    expect(log.compareDocumentPosition(examples) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
  });
  it("has the Near me chip in the message box, and a tap puts the town in it", async () => {
    Object.defineProperty(navigator, "geolocation", {
      value: {
        getCurrentPosition: (ok: PositionCallback) =>
          ok({ coords: { latitude: 55.95, longitude: -3.19 } } as GeolocationPosition),
      },
      configurable: true,
    });
    render(<WelcomeStudio />);
    await act(async () => {
      fireEvent.click(screen.getByRole("button", { name: "Near me" }));
    });
    expect(await screen.findByDisplayValue("Edinburgh")).toBe(
      screen.getByLabelText("Message to Layover"),
    );
    Reflect.deleteProperty(navigator, "geolocation");
  });

  it("has a Privacy link at the end of the studio column and another below the map card, one shown at a time", () => {
    render(<WelcomeStudio />);
    const links = screen.getAllByRole("link", { name: "Privacy" });
    expect(links).toHaveLength(2);
    for (const link of links) expect(link).toHaveAttribute("href", "/privacy");
    const [inColumn, belowMap] = links.map((link) => link.closest("footer") as HTMLElement);
    expect(inColumn?.closest("[data-studio]")).not.toBeNull();
    expect(belowMap?.closest("[data-studio]")).toBeNull();
    // Wide screens show the first, phones and tablets the second.
    expect(inColumn).toHaveClass("hidden", "trip:flex");
    expect(belowMap).toHaveClass("trip:hidden");
  });
});

describe("WelcomeStudio ?q=", () => {
  afterEach(() => window.history.replaceState({}, "", "/"));

  it("a q link fills the composer and sends nothing", async () => {
    window.history.replaceState(
      {},
      "",
      "/?q=" + encodeURIComponent("A trip to Lisbon, with Sample Taberna"),
    );
    const fake = fakeFetch([]);
    render(<WelcomeStudio fetch={fake.fetch} />);
    const box = screen.getByLabelText("Message to Layover");
    await act(async () => {});
    expect(box).toHaveValue("A trip to Lisbon, with Sample Taberna");
    expect(box).toHaveFocus();
    expect(fake.seen).toHaveLength(0);
    expect(screen.queryByRole("log")?.textContent ?? "").not.toContain("Lisbon");
  });

  it("without q the box is empty", async () => {
    render(<WelcomeStudio />);
    await act(async () => {});
    expect(screen.getByLabelText("Message to Layover")).toHaveValue("");
  });
});
