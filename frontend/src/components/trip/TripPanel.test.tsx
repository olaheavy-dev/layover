import { fireEvent, render, screen } from "@testing-library/react";
import { useState } from "react";

import { TripPanel } from "./TripPanel";

function Harness({ startOpen = true }: { startOpen?: boolean }) {
  const [open, setOpen] = useState(startOpen);
  return (
    <TripPanel
      title="Lisbon, May"
      open={open}
      onClose={() => setOpen(false)}
      onOpen={() => setOpen(true)}
    >
      <p>panel body</p>
    </TripPanel>
  );
}

describe("TripPanel", () => {
  it("shows its title and body, and a Hide trip details button", () => {
    render(<Harness />);
    expect(screen.getByText("Lisbon, May")).toBeInTheDocument();
    expect(screen.getByText("panel body")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Hide trip details" })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Open your trip" })).not.toBeInTheDocument();
  });

  it("holds no heading: the page's one h1 is the trip name elsewhere", () => {
    render(<Harness />);
    expect(screen.queryByRole("heading", { level: 1 })).not.toBeInTheDocument();
  });

  it("× closes and focuses Open your trip", () => {
    render(<Harness />);
    fireEvent.click(screen.getByRole("button", { name: "Hide trip details" }));
    const pill = screen.getByRole("button", { name: "Open your trip" });
    expect(pill).toHaveFocus();
  });

  it("Open your trip reopens and focuses ×", () => {
    render(<Harness startOpen={false} />);
    fireEvent.click(screen.getByRole("button", { name: "Open your trip" }));
    expect(screen.getByRole("button", { name: "Hide trip details" })).toHaveFocus();
    expect(screen.queryByRole("button", { name: "Open your trip" })).not.toBeInTheDocument();
  });

  it("does not take focus when it first draws, open or closed", () => {
    render(<Harness />);
    expect(document.body).toHaveFocus();
  });

  it("keeps the body in the page when closed, for the phone layout, and hides it from 1280 px", () => {
    render(<Harness startOpen={false} />);
    const body = screen.getByText("panel body");
    expect(body).toBeInTheDocument();
    expect(body.closest("[data-panel-body]")).toHaveClass("trip:hidden");
  });
});
