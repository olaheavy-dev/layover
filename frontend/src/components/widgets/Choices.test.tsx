import { render, screen, within } from "@testing-library/react";

import { Choices } from "./Choices";
import { sampleOf, sampleStates, TEST_NOW } from "./testing";

beforeAll(() => {
  vi.useFakeTimers({ toFake: ["Date"] });
  vi.setSystemTime(TEST_NOW);
});
afterAll(() => vi.useRealTimers());

// Source: schemas/samples/widgets/choices and "Several airports" in docs/design/boards/sample-data.md.
// Working: the sample's data_date is 15 Nov 2026 and "today" is 18 Nov 2026, so 3 days old.
describe("Choices", () => {
  it("is tested against every sample state", async () => {
    expect((await sampleStates("choices")).sort()).toEqual(["filled", "loading"]);
  });

  it("filled: the question, one button for each option the source offered, and the label", async () => {
    render(<Choices widget={await sampleOf("choices", "filled")} />);
    const group = screen.getByRole("group", { name: "Which London airport would you fly from?" });
    const names = within(group)
      .getAllByRole("button")
      .map((b) => b.textContent);
    expect(names).toEqual([
      "London Heathrow (LHR)",
      "London Gatwick (LGW)",
      "London Stansted (STN)",
      "London Luton (LTN)",
      "London City (LCY)",
    ]);
    expect(screen.getByText(/Cached, 3 days old/)).toBeInTheDocument();
    expect(screen.getByText(/OurAirports/)).toBeInTheDocument();
    expect(screen.getByText(/Nothing is searched until you pick one/)).toBeInTheDocument();
  });

  it("marks the chosen option as pressed", async () => {
    const widget = { ...(await sampleOf("choices", "filled")), chosen: "LGW" };
    render(<Choices widget={widget} />);
    expect(screen.getByRole("button", { name: "London Gatwick (LGW)" })).toHaveAttribute(
      "aria-pressed",
      "true",
    );
    expect(screen.getByRole("button", { name: "London Heathrow (LHR)" })).toHaveAttribute(
      "aria-pressed",
      "false",
    );
  });

  it("loading: a busy status and no buttons", async () => {
    render(<Choices widget={await sampleOf("choices", "loading")} />);
    expect(screen.getByRole("status")).toHaveTextContent("Loading");
    expect(screen.queryByRole("button")).not.toBeInTheDocument();
  });
});
