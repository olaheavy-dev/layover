import { fireEvent, render, screen } from "@testing-library/react";

import { FactRow, UnavailableFigure } from "./FactRow";
import { InChatLog } from "./InChatLog";

function inList(ui: React.ReactElement) {
  return render(<ul>{ui}</ul>);
}

describe("FactRow", () => {
  it("shows the label, the detail, the figure and the source", () => {
    inList(
      <FactRow
        label="Money"
        detail="Rate for 18 Nov 2026"
        figure="£1 = €1.15"
        source={<span>Live Frankfurter</span>}
      />,
    );
    expect(screen.getByRole("heading", { level: 3, name: "Money" })).toBeInTheDocument();
    expect(screen.getByText("Rate for 18 Nov 2026")).toBeInTheDocument();
    expect(screen.getByText("£1 = €1.15")).toBeInTheDocument();
    expect(screen.getByText("Live Frankfurter")).toBeInTheDocument();
  });

  it("the figure and source column is pushed to the right edge, even when it wraps", () => {
    inList(<FactRow label="Flights" figure="£96" source={<span>Cached</span>} />);
    const column = screen.getByText("£96").parentElement!;
    expect(column.className).toContain("ml-auto");
  });

  it("hides the card's own title when the card opens, keeping it for screen readers", () => {
    inList(
      <FactRow
        label="Flights"
        figure="£96"
        source={<span>Cached</span>}
        more={
          <section data-widget>
            <h3 data-widget-title>Flights</h3>
          </section>
        }
      />,
    );
    fireEvent.click(screen.getByRole("button", { name: /Show details/ }));
    const title = document.querySelector("[data-widget-title]")!;
    expect(title.closest("[data-fact-row] div[id]")!.className).toContain("sr-only");
  });

  it("a missing figure shows Not known", () => {
    const { container } = inList(
      <FactRow label="Sea temperature" figure={null} source={<span>Unavailable</span>} />,
    );
    expect(screen.getByText("Not known")).toBeInTheDocument();
    // Never a stand-in: no zero, no dash, no N/A.
    const text = container.textContent ?? "";
    expect(text).not.toMatch(/(?<![\d.])0(?![\d])/);
    for (const banned of ["N/A", "—"]) expect(text).not.toContain(banned);
  });

  it("opens the full card in place", () => {
    inList(
      <FactRow
        label="Flights"
        figure="£192"
        source={<span>Cached</span>}
        more={<section data-widget>The whole fare card</section>}
      />,
    );
    const button = screen.getByRole("button", { name: "Show details Flights" });
    expect(button).toHaveAttribute("aria-expanded", "false");
    expect(screen.queryByText("The whole fare card")).not.toBeInTheDocument();
    fireEvent.click(button);
    expect(screen.getByRole("button", { name: "Hide details Flights" })).toHaveAttribute(
      "aria-expanded",
      "true",
    );
    expect(screen.getByText("The whole fare card")).toBeInTheDocument();
    // The label and the figure stay where they were.
    expect(screen.getByText("£192")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Hide details Flights" }));
    expect(screen.queryByText("The whole fare card")).not.toBeInTheDocument();
  });

  it("has no details button when there is no card behind the row", () => {
    inList(<FactRow label="Flights" figure="£192" source={<span>Cached</span>} />);
    expect(screen.queryByRole("button")).not.toBeInTheDocument();
  });

  it("the details button is a 44 px target", () => {
    inList(
      <FactRow label="Flights" figure="£192" source={<span>Cached</span>} more={<p>More</p>} />,
    );
    expect(screen.getByRole("button", { name: /Show details/ }).className).toMatch(/min-h-11/);
  });

  it("the loading and unavailable figures say so in words", () => {
    inList(
      <>
        <FactRow label="Flights" loading figure={null} source={null} />
        <FactRow label="Money" figure={<UnavailableFigure />} source={null} />
      </>,
    );
    expect(screen.getByRole("status")).toHaveTextContent("Loading Flights");
    expect(screen.getByText("Unavailable")).toBeInTheDocument();
  });
});

describe("FactRow loading and the chat log", () => {
  it("is not its own live region inside the chat log", () => {
    render(
      <InChatLog.Provider value>
        <ul>
          <FactRow label="Flights" loading figure={null} source={null} />
        </ul>
      </InChatLog.Provider>,
    );
    expect(screen.queryByRole("status")).not.toBeInTheDocument();
    expect(screen.getByText("Loading Flights")).toBeInTheDocument();
  });

  it("still announces itself in the trip panel", () => {
    inList(<FactRow label="Flights" loading figure={null} source={null} />);
    expect(screen.getByRole("status")).toHaveTextContent("Loading Flights");
  });
});

describe("FactRow loading", () => {
  it("a loading row keeps its label, hides its placeholders and says it is loading", () => {
    inList(
      <FactRow label="Flights" detail="London to Lisbon" loading figure={null} source={null} />,
    );
    expect(screen.getByRole("heading", { level: 3, name: "Flights" })).toBeInTheDocument();
    expect(screen.getByRole("status")).toHaveTextContent("Loading Flights");
    expect(screen.queryByText("Not known")).not.toBeInTheDocument();
    expect(document.querySelector("[data-fact-row]")).toHaveAttribute("aria-busy", "true");
    // The place of the "Show details" button is kept, as a hidden bar, never a button.
    expect(screen.queryByRole("button")).not.toBeInTheDocument();
    expect(document.querySelector("[data-fact-row] > span.min-h-11")).toHaveAttribute(
      "aria-hidden",
      "true",
    );
  });
});
