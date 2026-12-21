import { act, fireEvent, render, screen } from "@testing-library/react";

import { AgeTooltip } from "./AgeTooltip";

function setup() {
  render(
    <div>
      <AgeTooltip word="Cached" age="3 days old" />
      <a href="https://example.com/">Source</a>
    </div>,
  );
  return {
    trigger: screen.getByText("Cached"),
    tip: () => screen.getByRole("tooltip", { hidden: true }),
  };
}

describe("AgeTooltip", () => {
  it("is closed at first, and its text is still the trigger's description", () => {
    const { trigger, tip } = setup();
    expect(tip()).not.toBeVisible();
    expect(trigger).toHaveAccessibleDescription("3 days old");
    expect(trigger).toHaveAttribute("tabindex", "0");
  });

  it("opens on keyboard focus and closes on blur", () => {
    const { trigger, tip } = setup();
    fireEvent.focus(trigger);
    expect(tip()).toBeVisible();
    fireEvent.blur(trigger);
    expect(tip()).not.toBeVisible();
  });

  it("opens on mouse hover and closes a moment after the pointer moves away", () => {
    vi.useFakeTimers();
    const { trigger, tip } = setup();
    fireEvent.pointerEnter(trigger, { pointerType: "mouse" });
    expect(tip()).toBeVisible();
    fireEvent.pointerLeave(trigger, { pointerType: "mouse" });
    act(() => vi.advanceTimersByTime(299));
    expect(tip()).toBeVisible();
    act(() => vi.advanceTimersByTime(1));
    expect(tip()).not.toBeVisible();
    vi.useRealTimers();
  });

  it("stays open when the pointer reaches the tooltip before the close delay ends", () => {
    // The real browser sends a leave from the word before the enter on the tooltip. The browser
    // test (e2e/cached-age.spec.ts) moves a real mouse across the gap.
    vi.useFakeTimers();
    const { trigger, tip } = setup();
    fireEvent.pointerEnter(trigger, { pointerType: "mouse" });
    fireEvent.pointerLeave(trigger, { pointerType: "mouse" });
    act(() => vi.advanceTimersByTime(100));
    fireEvent.pointerEnter(trigger.parentElement!, { pointerType: "mouse" });
    act(() => vi.advanceTimersByTime(1000));
    expect(tip()).toBeVisible();
    vi.useRealTimers();
  });

  it("a pending close from the mouse never closes a tooltip just opened by focus", () => {
    vi.useFakeTimers();
    const { trigger, tip } = setup();
    fireEvent.pointerEnter(trigger, { pointerType: "mouse" });
    fireEvent.pointerLeave(trigger, { pointerType: "mouse" });
    act(() => vi.advanceTimersByTime(100));
    fireEvent.focus(trigger);
    act(() => vi.advanceTimersByTime(1000));
    expect(tip()).toBeVisible();
    fireEvent.blur(trigger);
    expect(tip()).not.toBeVisible();
    vi.useRealTimers();
  });

  it("opens on a tap (pointer down, focus, click) and closes on the second tap", () => {
    const { trigger, tip } = setup();
    // A first tap: the browser sends pointerdown, then focus, then click.
    fireEvent.pointerDown(trigger, { pointerType: "touch" });
    fireEvent.focus(trigger);
    fireEvent.click(trigger);
    expect(tip()).toBeVisible();
    // A second tap: pointerdown and click, but no new focus (it already has it).
    fireEvent.pointerDown(trigger, { pointerType: "touch" });
    fireEvent.click(trigger);
    expect(tip()).not.toBeVisible();
  });

  it("closes on Escape while it stays focused", () => {
    const { trigger, tip } = setup();
    fireEvent.focus(trigger);
    expect(tip()).toBeVisible();
    fireEvent.keyDown(document, { key: "Escape" });
    expect(tip()).not.toBeVisible();
  });

  it("closes when the visitor taps elsewhere", () => {
    const { trigger, tip } = setup();
    fireEvent.pointerDown(trigger, { pointerType: "touch" });
    fireEvent.focus(trigger);
    fireEvent.click(trigger);
    fireEvent.blur(trigger);
    expect(tip()).not.toBeVisible();
  });
});
