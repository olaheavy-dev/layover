import { fireEvent, render, screen } from "@testing-library/react";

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

  it("opens on mouse hover and closes when the pointer moves away", () => {
    const { trigger, tip } = setup();
    fireEvent.pointerEnter(trigger, { pointerType: "mouse" });
    expect(tip()).toBeVisible();
    fireEvent.pointerLeave(trigger, { pointerType: "mouse" });
    expect(tip()).not.toBeVisible();
  });

  it("stays open while the pointer is on the tooltip itself (WCAG 1.4.13, hoverable)", () => {
    const { trigger, tip } = setup();
    fireEvent.pointerEnter(trigger, { pointerType: "mouse" });
    // Moving from the trigger onto the tooltip stays inside the same wrapper: no leave event.
    fireEvent.pointerEnter(tip(), { pointerType: "mouse" });
    expect(tip()).toBeVisible();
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
