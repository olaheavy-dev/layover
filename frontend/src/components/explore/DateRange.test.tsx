import { fireEvent, render, screen } from "@testing-library/react";
import { vi } from "vitest";

import { expectNoEmDash } from "@/test/copy";

import { DateRange } from "./DateRange";

// Working: 2026-12-15 + 30 days = 2027-01-14 (15 Dec plus 16 days reaches 31 Dec, plus 14 more).
const NOW = new Date(2026, 11, 15, 12);

function open() {
  fireEvent.click(screen.getByRole("button", { name: /Change dates/ }));
}

describe("DateRange", () => {
  it("defaults to the next 30 days: the form starts at today to today plus 30 days", () => {
    const { container } = render(<DateRange onChange={() => {}} now={NOW} />);
    expect(screen.getByRole("button", { name: /Next 30 days/ })).toBeInTheDocument();
    open();
    expect(screen.getByLabelText("From")).toHaveValue("2026-12-15");
    expect(screen.getByLabelText("To")).toHaveValue("2027-01-14");
    expectNoEmDash(container);
  });

  it("takes the dates from a trip link", () => {
    render(<DateRange from="2027-05-10" to="2027-05-14" onChange={() => {}} now={NOW} />);
    expect(screen.getByRole("button", { name: /10 May 2027 to 14 May 2027/ })).toBeInTheDocument();
    open();
    expect(screen.getByLabelText("From")).toHaveValue("2027-05-10");
    expect(screen.getByLabelText("To")).toHaveValue("2027-05-14");
  });

  it("can't send a reversed range", () => {
    const onChange = vi.fn();
    render(<DateRange from="2027-05-10" to="2027-05-14" onChange={onChange} now={NOW} />);
    open();
    fireEvent.change(screen.getByLabelText("To"), { target: { value: "2027-05-01" } });
    expect(screen.getByRole("alert")).toHaveTextContent("The end date is before the start date.");
    const apply = screen.getByRole("button", { name: "Apply" });
    expect(apply).toBeDisabled();
    fireEvent.click(apply);
    expect(onChange).not.toHaveBeenCalled();
  });

  it("sends a good range once", () => {
    const onChange = vi.fn();
    render(<DateRange onChange={onChange} now={NOW} />);
    open();
    fireEvent.change(screen.getByLabelText("To"), { target: { value: "2027-01-20" } });
    fireEvent.click(screen.getByRole("button", { name: "Apply" }));
    expect(onChange).toHaveBeenCalledWith({ from: "2026-12-15", to: "2027-01-20" });
  });
});
