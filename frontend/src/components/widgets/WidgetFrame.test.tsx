import { useState } from "react";
import { fireEvent, render, screen, within } from "@testing-library/react";

import { InChatLog } from "./InChatLog";
import { errorBox } from "./testing";
import { RetryContext } from "./FactContext";
import { WidgetFrame } from "./WidgetFrame";

const NOW = new Date("2026-11-18T09:00:00Z");
const live = { status: "live" as const, source: "Frankfurter", date_kind: "released" as const };

describe("WidgetFrame", () => {
  it("shows the title, the body and the source footer when filled", () => {
    const { container } = render(
      <WidgetFrame title="Money" state="filled" sources={[live]} now={NOW}>
        <p>Body text</p>
      </WidgetFrame>,
    );
    expect(screen.getByRole("heading", { name: "Money" })).toBeInTheDocument();
    expect(screen.getByText("Body text")).toBeInTheDocument();
    expect(screen.getByText("Live")).toBeInTheDocument();
    expect(screen.getByText("Frankfurter")).toBeInTheDocument();
    // A <footer> inside a <section> has no contentinfo role in browsers, so find it by tag.
    expect(container.querySelector("footer")).toBeInTheDocument();
  });

  it("shows no footer while loading with no sources", () => {
    const { container } = render(<WidgetFrame title="Money" state="loading" sources={[]} />);
    expect(container.querySelector("footer")).toBeNull();
  });

  it("shows no footer for a widget that needs no source", () => {
    const { container } = render(
      <WidgetFrame title="Money" state="filled" sources={[]} skipSourceCheck />,
    );
    expect(container.querySelector("footer")).toBeNull();
  });

  it("is not its own live region inside the chat log", () => {
    render(
      <InChatLog.Provider value>
        <WidgetFrame title="Money" state="loading" sources={[]} />
      </InChatLog.Provider>,
    );
    expect(screen.queryByRole("status")).not.toBeInTheDocument();
    // The words stay, so the log still reads them once when the card arrives.
    expect(screen.getByText("Loading Money")).toBeInTheDocument();
  });

  it("still announces itself in the trip panel", () => {
    render(<WidgetFrame title="Money" state="loading" sources={[]} />);
    expect(screen.getByRole("status")).toHaveTextContent("Loading Money");
  });

  it("shows a loading status and marks the card busy", () => {
    const { container } = render(<WidgetFrame title="Money" state="loading" sources={[]} />);
    expect(screen.getByRole("status")).toHaveTextContent("Loading Money");
    expect(container.querySelector("section")).toHaveAttribute("aria-busy", "true");
  });

  it("shows the empty text", () => {
    render(<WidgetFrame title="Money" state="empty" sources={[]} emptyText="No fares yet" />);
    expect(screen.getByText("No fares yet")).toBeInTheDocument();
  });

  it("an error has no alert or status role (the chat log announces it, #317)", () => {
    render(<WidgetFrame title="Money" state="error" sources={[]} />);
    expect(screen.queryByRole("alert")).toBeNull();
    expect(screen.queryByRole("status")).toBeNull();
    expect(screen.getByText("This part of the trip couldn't load.")).toBeInTheDocument();
  });

  it("an error's text is in its own box", () => {
    render(<WidgetFrame title="Money" state="error" sources={[]} />);
    expect(errorBox()).toHaveTextContent("This part of the trip couldn't load.");
    expect(screen.queryByText(/Try again in a moment/)).toBeNull();
  });

  it("shows Not known with the missing text", () => {
    render(<WidgetFrame title="Money" state="not_known" sources={[]} missing="The rate" />);
    expect(screen.getByText("Not known")).toBeInTheDocument();
    expect(screen.getByText("The rate")).toBeInTheDocument();
  });
});

describe("WidgetFrame notice", () => {
  it("shows a notice above the body in every state, including loading", () => {
    render(
      <WidgetFrame
        title="Try booking"
        state="loading"
        sources={[]}
        notice={<p>A standing notice</p>}
      />,
    );
    expect(screen.getByText("A standing notice")).toBeInTheDocument();
    expect(screen.getByRole("status")).toHaveTextContent("Loading Try booking");
  });

  it("filled with no sources says Source: Not known", () => {
    const { container } = render(<WidgetFrame title="Money" state="filled" sources={[]} />);
    expect(
      within(container.querySelector("footer") as HTMLElement).getByText("Source: Not known"),
    ).toBeInTheDocument();
  });

  it("filled with no sources keeps the footer note with Source: Not known", () => {
    render(
      <WidgetFrame title="Money" state="filled" sources={[]} footerNote={<span>A note</span>} />,
    );
    expect(screen.getByText("Source: Not known")).toBeInTheDocument();
    expect(screen.getByText("A note")).toBeInTheDocument();
  });

  it("footer note sits on its own line below the source labels", () => {
    render(
      <WidgetFrame
        title="Money"
        state="filled"
        sources={[live]}
        now={NOW}
        footerNote={<span>A note</span>}
      />,
    );
    const label = screen.getByText("Frankfurter");
    const note = screen.getByText("A note");
    // Different rows: no shared flex-wrap parent, and the note comes after the labels.
    expect(label.closest("footer > div")).not.toBe(note.closest("footer > div"));
    const row = label.closest("footer > div") as HTMLElement;
    expect(row.compareDocumentPosition(note) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
  });

  it("says nothing about sources while loading, or when sources are listed in the footer note", () => {
    const { rerender } = render(<WidgetFrame title="Money" state="loading" sources={[]} />);
    expect(screen.queryByText("Source: Not known")).toBeNull();
    rerender(
      <WidgetFrame
        title="Money"
        state="filled"
        sources={[]}
        skipSourceCheck
        footerNote="Source: X"
      />,
    );
    expect(screen.queryByText("Source: Not known")).toBeNull();
  });

  it("says nothing about a missing source when a source is listed", () => {
    render(<WidgetFrame title="Money" state="filled" sources={[live]} now={NOW} />);
    expect(screen.queryByText("Source: Not known")).toBeNull();
  });
});

describe("WidgetFrame look (3b)", () => {
  it("is a card with the card radius and a kicker above the title", () => {
    const { container } = render(
      <WidgetFrame
        title="Try booking"
        kicker="Waiting for your approval"
        state="filled"
        sources={[live]}
        now={NOW}
      />,
    );
    expect(container.querySelector("section")).toHaveClass("rounded-card", "border");
    const kicker = screen.getByText("Waiting for your approval");
    const title = screen.getByRole("heading", { name: "Try booking" });
    expect(kicker.compareDocumentPosition(title) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
    expect(kicker).toHaveClass("uppercase");
  });

  it("the error body is the plain amber look: icon, Unavailable, the sentence, no pill", () => {
    const { container } = render(<WidgetFrame title="Money" state="error" sources={[]} />);
    expect(screen.getByText("This part of the trip couldn't load.")).toBeInTheDocument();
    const heading = screen.getByText("Unavailable");
    expect(heading).toHaveClass("text-status-warning");
    expect(heading.querySelector("svg")).toBeInTheDocument();
    expect(container.querySelector(".rounded-full")).toBeNull();
  });
});

// Step 3 (spec 6f): after "Try again" the keyboard is on the card's heading, not lost when the
// button goes.
describe("WidgetFrame, Try again", () => {
  function Card({ onRetry }: { onRetry: () => void }) {
    const [state, setState] = useState<"error" | "loading">("error");
    return (
      <RetryContext
        value={
          state === "error"
            ? () => {
                onRetry();
                setState("loading");
              }
            : null
        }
      >
        <WidgetFrame title="Money" state={state} sources={[]} />
      </RetryContext>
    );
  }

  it("retries, and moves focus to the card's heading", () => {
    const onRetry = vi.fn();
    render(<Card onRetry={onRetry} />);
    const button = screen.getByRole("button", { name: "Try again" });
    button.focus();
    fireEvent.click(button);
    expect(onRetry).toHaveBeenCalledOnce();
    expect(screen.queryByRole("button")).not.toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "Money" })).toHaveFocus();
  });

  it("has no button where nothing can retry", () => {
    render(<WidgetFrame title="Money" state="error" sources={[]} />);
    expect(screen.queryByRole("button")).not.toBeInTheDocument();
  });
});
