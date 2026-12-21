import { render, screen } from "@testing-library/react";

import { InChatLog } from "./InChatLog";
import { ActionButton, ActionLink, httpUrl, LoadingBody, Skeleton } from "./WidgetParts";

describe("httpUrl", () => {
  it("keeps http and https addresses and drops everything else", () => {
    expect(httpUrl("https://example.com/a")).toBe("https://example.com/a");
    expect(httpUrl("http://example.com/")).toBe("http://example.com/");
    expect(httpUrl("javascript:alert(1)")).toBeNull();
    expect(httpUrl("/relative/path")).toBeNull();
    expect(httpUrl("")).toBeNull();
    expect(httpUrl(null)).toBeNull();
    expect(httpUrl(undefined)).toBeNull();
  });
});

describe("ActionLink", () => {
  it("links an https address", () => {
    render(<ActionLink href="https://example.com/a">Open it</ActionLink>);
    expect(screen.getByRole("link", { name: "Open it" })).toHaveAttribute(
      "href",
      "https://example.com/a",
    );
  });

  it("ActionLink drops a non-http link", () => {
    for (const href of ["javascript:alert(1)", "/relative", "data:text/html,x", "not a url"]) {
      const { container, unmount } = render(<ActionLink href={href}>Open it</ActionLink>);
      expect(screen.queryByRole("link")).toBeNull();
      expect(container.textContent).toBe("");
      unmount();
    }
  });
});

describe("ActionButton look (3b)", () => {
  it("the primary action is a 44 px pill", () => {
    render(<ActionButton variant="primary">Confirm brief</ActionButton>);
    const button = screen.getByRole("button", { name: "Confirm brief" });
    expect(button).toHaveClass("min-h-11", "rounded-full", "bg-bg-inverse", "text-text-inverse");
  });

  it("a disabled primary pill looks neutral, not pressable", () => {
    render(
      <ActionButton variant="primary" disabled>
        Confirm brief
      </ActionButton>,
    );
    expect(screen.getByRole("button", { name: "Confirm brief" })).toHaveClass(
      "disabled:bg-bg-tertiary",
      "disabled:text-text-secondary",
    );
  });

  it("the secondary action is an outline pill at 44 px", () => {
    render(<ActionButton variant="secondary">Edit brief</ActionButton>);
    const button = screen.getByRole("button", { name: "Edit brief" });
    expect(button).toHaveClass("min-h-11", "rounded-full", "border");
  });

  it("uses motion-ok transitions only", () => {
    // A bare `transition` class would still animate for a visitor who asked for less motion.
    render(<ActionButton variant="primary">Approve</ActionButton>);
    const classes = screen.getByRole("button", { name: "Approve" }).className.split(/\s+/);
    expect(classes).toContain("motion-ok:transition-colors");
    expect(classes).toContain("motion-ok:duration-200");
    expect(classes).not.toContain("transition");
    expect(classes).not.toContain("transition-colors");
  });
});

describe("Skeleton", () => {
  it("Skeleton is hidden from screen readers and static under reduced motion", () => {
    const { container } = render(
      <>
        <Skeleton shape="line" />
        <Skeleton shape="row" />
        <Skeleton shape="card" />
        <Skeleton shape="pill" />
      </>,
    );
    const bars = [...container.children];
    expect(bars).toHaveLength(4);
    for (const bar of bars) {
      expect(bar).toHaveAttribute("aria-hidden", "true");
      // The shimmer runs only when the visitor has not asked for less motion (`motion-ok:`), so
      // under reduced motion there is no animation at all; none is set without the variant.
      expect(bar.className).toContain("motion-ok:animate-[skeleton-shimmer_");
      expect(bar.className).not.toMatch(/(^|\s)animate-/);
    }
    expect(bars[0]).toHaveClass("h-4");
    expect(bars[3]).toHaveClass("rounded-full");
  });
});

describe("LoadingBody and the chat log", () => {
  it("is not its own live region inside the chat log", () => {
    render(
      <InChatLog.Provider value>
        <LoadingBody announce="Loading Hotels">
          <span>bar</span>
        </LoadingBody>
      </InChatLog.Provider>,
    );
    expect(screen.queryByRole("status")).not.toBeInTheDocument();
    expect(screen.getByText("Loading Hotels")).toBeInTheDocument();
  });

  it("still announces itself in the trip panel", () => {
    render(
      <LoadingBody announce="Loading Hotels">
        <span>bar</span>
      </LoadingBody>,
    );
    expect(screen.getByRole("status")).toHaveTextContent("Loading Hotels");
  });
});
