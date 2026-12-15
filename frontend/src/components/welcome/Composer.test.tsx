import { createRef } from "react";
import { act, fireEvent, render, screen } from "@testing-library/react";

import { MAX_MESSAGE_LENGTH } from "@/lib/chat/client";

import { Composer, type InsertWord } from "./Composer";

const box = () => screen.getByLabelText("Message to Layover");

describe("Composer", () => {
  it("labels a multi-line box and sets the approved placeholder", () => {
    render(<Composer onSend={vi.fn()} busy={false} />);
    expect(box().tagName).toBe("TEXTAREA");
    expect(box()).toHaveAttribute(
      "placeholder",
      "Describe a trip in the UK or abroad — month, budget, starting point…",
    );
    expect(box()).toHaveAttribute("maxlength", String(MAX_MESSAGE_LENGTH));
  });

  it("shows the focus ring token on the card while the box has focus", () => {
    // The text area has no outline of its own, so the card carries the focus cue (WCAG 2.4.7).
    render(<Composer onSend={vi.fn()} busy={false} />);
    expect(box().closest("form")).toHaveClass("focus-within:shadow-(--shadow-focus)");
    expect(box()).toHaveClass("outline-none");
  });

  it("Enter sends the trimmed text and clears the box", () => {
    const onSend = vi.fn();
    render(<Composer onSend={onSend} busy={false} />);
    fireEvent.change(box(), { target: { value: "  Hello  " } });
    fireEvent.keyDown(box(), { key: "Enter" });
    expect(onSend).toHaveBeenCalledWith("Hello");
    expect(box()).toHaveValue("");
  });

  it("the Send button sends too", () => {
    const onSend = vi.fn();
    render(<Composer onSend={onSend} busy={false} />);
    fireEvent.change(box(), { target: { value: "Hello" } });
    fireEvent.click(screen.getByRole("button", { name: "Send" }));
    expect(onSend).toHaveBeenCalledWith("Hello");
  });

  it("Shift+Enter adds a new line", () => {
    const onSend = vi.fn();
    render(<Composer onSend={onSend} busy={false} />);
    fireEvent.change(box(), { target: { value: "Line one" } });
    // A browser's default for Shift+Enter in a textarea is a new line; the page must not stop it.
    const notPrevented = fireEvent.keyDown(box(), { key: "Enter", shiftKey: true });
    expect(notPrevented).toBe(true);
    expect(onSend).not.toHaveBeenCalled();
  });

  it("Enter while composing with an IME does not send", () => {
    const onSend = vi.fn();
    render(<Composer onSend={onSend} busy={false} />);
    fireEvent.change(box(), { target: { value: "にほん" } });
    fireEvent.keyDown(box(), { key: "Enter", isComposing: true });
    expect(onSend).not.toHaveBeenCalled();
    expect(box()).toHaveValue("にほん");
  });

  it("does not send empty or space-only text", () => {
    const onSend = vi.fn();
    render(<Composer onSend={onSend} busy={false} />);
    fireEvent.click(screen.getByRole("button", { name: "Send" }));
    fireEvent.change(box(), { target: { value: "   " } });
    fireEvent.keyDown(box(), { key: "Enter" });
    expect(onSend).not.toHaveBeenCalled();
  });

  it("shows Stop while busy and Stop calls onStop", () => {
    const onStop = vi.fn();
    render(<Composer onSend={vi.fn()} onStop={onStop} busy />);
    expect(screen.queryByRole("button", { name: "Send" })).not.toBeInTheDocument();
    expect(box()).toBeDisabled();
    expect(box()).toHaveAttribute("placeholder", "Layover is answering");
    fireEvent.click(screen.getByRole("button", { name: "Stop the answer" }));
    expect(onStop).toHaveBeenCalledOnce();
  });

  it("does not send while busy", () => {
    const onSend = vi.fn();
    render(<Composer onSend={onSend} busy onStop={vi.fn()} />);
    fireEvent.keyDown(box(), { key: "Enter" });
    expect(onSend).not.toHaveBeenCalled();
  });

  it("renders the footer slot", () => {
    render(
      <Composer onSend={vi.fn()} busy={false} footer={<button type="button">Near me</button>} />,
    );
    expect(screen.getByRole("button", { name: "Near me" })).toBeInTheDocument();
  });

  it("takes its placeholder from the page", () => {
    render(<Composer onSend={vi.fn()} busy={false} placeholder="Ask a follow-up" />);
    expect(box()).toHaveAttribute("placeholder", "Ask a follow-up");
  });

  it("gives focus back when the reply ends, if the traveller was typing", () => {
    // jsdom keeps the focus on a box that becomes disabled; a browser drops it. So the test checks
    // the call that gives it back.
    const focus = vi.spyOn(HTMLTextAreaElement.prototype, "focus");
    const { rerender } = render(<Composer onSend={vi.fn()} busy={false} />);
    box().focus();
    focus.mockClear();
    fireEvent.change(box(), { target: { value: "Hello" } });
    fireEvent.keyDown(box(), { key: "Enter" });
    rerender(<Composer onSend={vi.fn()} busy onStop={vi.fn()} />);
    expect(focus).not.toHaveBeenCalled();
    rerender(<Composer onSend={vi.fn()} busy={false} />);
    expect(focus).toHaveBeenCalledOnce();
    focus.mockRestore();
  });

  it("does not take focus when the traveller was not typing in it", () => {
    const focus = vi.spyOn(HTMLTextAreaElement.prototype, "focus");
    const onSend = vi.fn();
    const { rerender } = render(<Composer onSend={onSend} busy={false} />);
    fireEvent.change(box(), { target: { value: "Hello" } });
    fireEvent.click(screen.getByRole("button", { name: "Send" }));
    rerender(<Composer onSend={onSend} busy onStop={vi.fn()} />);
    rerender(<Composer onSend={onSend} busy={false} />);
    expect(focus).not.toHaveBeenCalled();
    focus.mockRestore();
  });

  it("gives insertRef a function that puts a word at the caret and refuses when full", () => {
    const insertRef = createRef<InsertWord>();
    render(<Composer onSend={vi.fn()} busy={false} insertRef={insertRef} />);
    const insert = (word: string) => insertRef.current?.(word);
    fireEvent.change(box(), { target: { value: "Trip from " } });
    (box() as HTMLTextAreaElement).setSelectionRange(10, 10);
    act(() => {
      expect(insert("Leeds")).toBe(true);
    });
    expect(box()).toHaveValue("Trip from Leeds");
    fireEvent.change(box(), { target: { value: "a".repeat(MAX_MESSAGE_LENGTH) } });
    act(() => {
      expect(insert("Leeds")).toBe(false);
    });
    expect(box()).toHaveValue("a".repeat(MAX_MESSAGE_LENGTH));
  });
});

describe("Composer initialText", () => {
  it("fills the box, focuses it and sends nothing", () => {
    const onSend = vi.fn();
    render(<Composer onSend={onSend} busy={false} initialText="A trip to Lisbon" />);
    const box = screen.getByLabelText("Message to Layover");
    expect(box).toHaveValue("A trip to Lisbon");
    expect(box).toHaveFocus();
    expect(onSend).not.toHaveBeenCalled();
  });

  it("is capped at the message limit", () => {
    render(
      <Composer
        onSend={() => {}}
        busy={false}
        initialText={"a".repeat(MAX_MESSAGE_LENGTH + 1000)}
      />,
    );
    expect((screen.getByLabelText("Message to Layover") as HTMLTextAreaElement).value).toHaveLength(
      MAX_MESSAGE_LENGTH,
    );
  });
});
