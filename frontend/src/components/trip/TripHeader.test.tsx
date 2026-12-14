import { render, screen } from "@testing-library/react";

afterEach(() => vi.restoreAllMocks());

import { NewTripLink, TripHeader } from "./TripHeader";

describe("TripHeader", () => {
  it("shows the logo link, the trip name as the h1, Share trip and New trip", () => {
    render(<TripHeader tripName="Lisbon, May" nameAs="h1" />);
    expect(screen.getByRole("link", { name: "Layover, home" })).toHaveAttribute("href", "/");
    expect(screen.getByRole("heading", { level: 1 })).toHaveTextContent("Lisbon, May");
    expect(screen.getByRole("button", { name: "Share trip" })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "New trip" })).toHaveAttribute("href", "/");
  });

  it("shows New trip", () => {
    render(<NewTripLink />);
    expect(screen.getByRole("link", { name: "New trip" })).toHaveAttribute("href", "/");
  });

  it("has no How it works link", () => {
    render(<TripHeader tripName="Lisbon, May" nameAs="h1" />);
    expect(screen.queryByRole("link", { name: "How it works" })).not.toBeInTheDocument();
  });

  it("holds no heading when the page gives the h1 elsewhere, and does not say the name twice", () => {
    render(<TripHeader tripName="Lisbon, May" nameAs="p" />);
    expect(screen.queryByRole("heading")).not.toBeInTheDocument();
    expect(screen.getByText("Lisbon, May")).toHaveAttribute("aria-hidden", "true");
  });

  it("wraps a long name inside the row and keeps 44 px targets, never a sideways scroll", () => {
    render(<TripHeader tripName="A weekend in Newcastle upon Tyne, March" nameAs="h1" />);
    const name = screen.getByRole("heading", { level: 1 });
    expect(name).toHaveClass("min-w-0", "line-clamp-2");
    expect(screen.getByRole("button", { name: "Share trip" })).toHaveClass("min-w-11");
    expect(screen.getByRole("link", { name: "New trip" })).toHaveClass("size-11");
  });

  it("breaks a long unbroken name instead of clipping it, and gives the full name as a title when it is cut", () => {
    const sizes = { scrollHeight: 60, clientHeight: 50 };
    vi.spyOn(HTMLElement.prototype, "scrollHeight", "get").mockImplementation(
      () => sizes.scrollHeight,
    );
    vi.spyOn(HTMLElement.prototype, "clientHeight", "get").mockImplementation(
      () => sizes.clientHeight,
    );
    render(
      <TripHeader
        tripName="Supercalifragilisticexpialidocious-weekend-in-Llanfairpwllgwyngyll"
        nameAs="p"
      />,
    );
    const name = document.querySelector("[data-trip-name]")!;
    expect(name.className).toMatch(/break-words/);
    expect(name).toHaveAttribute(
      "title",
      "Supercalifragilisticexpialidocious-weekend-in-Llanfairpwllgwyngyll",
    );
  });

  it("gives no title when the name fits", () => {
    vi.spyOn(HTMLElement.prototype, "scrollHeight", "get").mockImplementation(() => 30);
    vi.spyOn(HTMLElement.prototype, "clientHeight", "get").mockImplementation(() => 30);
    render(<TripHeader tripName="Lisbon, May" nameAs="p" />);
    expect(document.querySelector("[data-trip-name]")).not.toHaveAttribute("title");
  });
});
