import { fireEvent, render, screen } from "@testing-library/react";

import { BriefSummary } from "@/components/widgets/BriefSummary";
import { Choices } from "@/components/widgets/Choices";
import { sampleOf } from "@/components/widgets/testing";

import { ChatActions, type ChatActionsValue } from "./actions";

function inChat(ui: React.ReactNode, value: Partial<ChatActionsValue> = {}) {
  const send = vi.fn();
  render(<ChatActions value={{ send, locked: false, answer: null, ...value }}>{ui}</ChatActions>);
  return send;
}

describe("widgets in the chat", () => {
  it("a choices option sends its label", async () => {
    const send = inChat(<Choices widget={await sampleOf("choices", "filled")} />);
    fireEvent.click(screen.getByRole("button", { name: "London Gatwick (LGW)" }));
    expect(send).toHaveBeenCalledWith("London Gatwick (LGW)");
  });

  it("a choices widget with a later traveller message is locked: no option can be sent again", async () => {
    const send = inChat(<Choices widget={await sampleOf("choices", "filled")} />, {
      locked: true,
      answer: "London Gatwick (LGW)",
    });
    const picked = screen.getByRole("button", { name: "London Gatwick (LGW)" });
    expect(picked).toHaveAttribute("aria-pressed", "true");
    for (const button of screen.getAllByRole("button")) expect(button).toBeDisabled();
    fireEvent.click(picked);
    expect(send).not.toHaveBeenCalled();
    expect(screen.queryByText("Nothing is searched until you pick one.")).not.toBeInTheDocument();
  });

  it("a locked choices widget answered by typing marks no option as pressed", async () => {
    inChat(<Choices widget={await sampleOf("choices", "filled")} />, {
      locked: true,
      answer: "Bristol",
    });
    for (const button of screen.getAllByRole("button")) {
      expect(button).toHaveAttribute("aria-pressed", "false");
    }
  });

  it('the brief\'s Confirm sends "Confirm"', async () => {
    const send = inChat(<BriefSummary widget={await sampleOf("brief_summary", "filled")} />);
    fireEvent.click(screen.getByRole("button", { name: "Confirm brief" }));
    expect(send).toHaveBeenCalledWith("Confirm");
  });

  it("an older brief's Confirm is disabled", async () => {
    const send = inChat(<BriefSummary widget={await sampleOf("brief_summary", "filled")} />, {
      locked: true,
    });
    const confirm = screen.getByRole("button", { name: "Confirm brief" });
    expect(confirm).toBeDisabled();
    fireEvent.click(confirm);
    expect(send).not.toHaveBeenCalled();
  });

  it("outside the chat (the gallery), the options send nothing and stay as drawn", async () => {
    render(<Choices widget={await sampleOf("choices", "filled")} />);
    expect(screen.getByRole("button", { name: "London Gatwick (LGW)" })).toBeEnabled();
  });
});
