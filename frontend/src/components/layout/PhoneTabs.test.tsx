import { fireEvent, render, screen } from "@testing-library/react";

import { PhoneTabs } from "./PhoneTabs";

describe("PhoneTabs", () => {
  it("shows Chat and Trip tabs and selects the current one", () => {
    render(<PhoneTabs view="chat" onViewChange={() => {}} />);
    const chat = screen.getByRole("tab", { name: "Chat" });
    expect(chat).toHaveAttribute("aria-selected", "true");
    expect(screen.getByRole("tab", { name: "Trip" })).toHaveAttribute("aria-selected", "false");
  });

  it("shows the badge text and reads it out as part of the Trip tab name", () => {
    render(<PhoneTabs view="chat" onViewChange={() => {}} newCount={3} />);
    expect(screen.getByText("3 new")).toBeInTheDocument();
    expect(screen.getByRole("tab", { name: "Trip 3 new" })).toBeInTheDocument();
  });

  it("shows no badge when nothing is new", () => {
    render(<PhoneTabs view="chat" onViewChange={() => {}} newCount={0} />);
    expect(screen.queryByText(/new$/)).not.toBeInTheDocument();
  });

  it("calls onViewChange when a tab is pressed", () => {
    const onViewChange = vi.fn();
    render(<PhoneTabs view="chat" onViewChange={onViewChange} />);
    fireEvent.click(screen.getByRole("tab", { name: "Trip" }));
    expect(onViewChange).toHaveBeenCalledWith("trip");
  });

  it("moves between tabs with the arrow keys", () => {
    const onViewChange = vi.fn();
    render(<PhoneTabs view="chat" onViewChange={onViewChange} />);
    fireEvent.keyDown(screen.getByRole("tab", { name: "Chat" }), { key: "ArrowRight" });
    expect(onViewChange).toHaveBeenCalledWith("trip");
  });

  it("only the selected tab is in the tab order", () => {
    render(<PhoneTabs view="trip" onViewChange={() => {}} />);
    expect(screen.getByRole("tab", { name: "Trip" })).toHaveAttribute("tabindex", "0");
    expect(screen.getByRole("tab", { name: "Chat" })).toHaveAttribute("tabindex", "-1");
  });

  it("shows an '{n} ready' badge on the Trip tab, read out with the tab's name", () => {
    render(<PhoneTabs view="chat" onViewChange={() => {}} readyCount={8} />);
    expect(screen.getByText("8 ready")).toBeInTheDocument();
    expect(screen.getByRole("tab", { name: "Trip 8 ready" })).toBeInTheDocument();
  });

  it("shows no ready badge at 0 or when no count is given, never '0 ready'", () => {
    const { rerender } = render(<PhoneTabs view="chat" onViewChange={() => {}} readyCount={0} />);
    expect(screen.queryByText(/ready/)).not.toBeInTheDocument();
    rerender(<PhoneTabs view="chat" onViewChange={() => {}} />);
    expect(screen.queryByText(/ready/)).not.toBeInTheDocument();
  });

  it("is hidden from 1280 px, the layout's trip breakpoint", () => {
    render(<PhoneTabs view="chat" onViewChange={() => {}} />);
    expect(screen.getByRole("navigation", { name: "Chat and trip views" })).toHaveClass(
      "trip:hidden",
    );
  });

  it("sits in a navigation landmark, so no page content is outside a landmark", () => {
    render(<PhoneTabs view="chat" onViewChange={() => {}} />);
    const nav = screen.getByRole("navigation", { name: "Chat and trip views" });
    expect(nav).toContainElement(screen.getByRole("tablist"));
  });
});

describe("PhoneTabs, new cards", () => {
  const props = { onViewChange: () => {}, placeId: "Q597" };
  const badge = () => screen.queryByText(/new$/)?.textContent ?? null;

  it("the count clears when the Trip tab opens, and later cards count from there", () => {
    const { rerender } = render(<PhoneTabs view="chat" newCount={3} {...props} />);
    expect(screen.getByRole("tab", { name: "Trip 3 new" })).toBeInTheDocument();
    rerender(<PhoneTabs view="trip" newCount={3} {...props} />);
    expect(badge()).toBeNull();
    rerender(<PhoneTabs view="chat" newCount={3} {...props} />);
    expect(badge()).toBeNull();
    rerender(<PhoneTabs view="chat" newCount={5} {...props} />);
    expect(screen.getByRole("tab", { name: "Trip 2 new" })).toBeInTheDocument();
  });

  it("a month change does not count seen cards again", () => {
    const { rerender } = render(<PhoneTabs view="trip" newCount={7} {...props} />);
    rerender(<PhoneTabs view="chat" newCount={2} {...props} />);
    expect(badge()).toBeNull();
    rerender(<PhoneTabs view="chat" newCount={7} {...props} />);
    expect(badge()).toBe("5 new");
  });

  it("a new place starts the count again", () => {
    const { rerender } = render(<PhoneTabs view="trip" newCount={4} {...props} />);
    rerender(<PhoneTabs view="chat" newCount={4} {...props} placeId="Q36433" />);
    expect(badge()).toBe("4 new");
  });
});
