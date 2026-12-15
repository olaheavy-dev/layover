import { fireEvent, render, screen } from "@testing-library/react";
import { vi } from "vitest";

import { expectNoEmDash } from "@/test/copy";

import { DiningCard } from "./DiningCard";
import { FSA_LIVE, OSM_LIVE, venue } from "./fixtures";

function card(v = venue(), extra: Partial<React.ComponentProps<typeof DiningCard>> = {}) {
  return render(
    <ul>
      <DiningCard venue={v} labels={[OSM_LIVE]} {...extra} />
    </ul>,
  );
}

describe("DiningCard", () => {
  it("says Not known for missing hours, diet and cuisine, never Closed or No", () => {
    const { container } = card();
    expect(screen.getByText("Opening hours: Not known")).toBeInTheDocument();
    expect(screen.getByText("Vegetarian options: Not known")).toBeInTheDocument();
    expect(screen.getByText("Vegan options: Not known")).toBeInTheDocument();
    expect(screen.getByText("Cuisine: Not known")).toBeInTheDocument();
    expect(container.textContent).not.toMatch(/closed|\bNo\b/i);
    expectNoEmDash(container);
  });

  it("shows hours and diet exactly as tagged", () => {
    card(
      venue({
        opening_hours: "Mo-Su 12:00-22:00",
        diet: { vegetarian: "yes", vegan: "no" },
        cuisine: ["portuguese", "seafood"],
      }),
    );
    expect(screen.getByText("Opening hours: Mo-Su 12:00-22:00")).toBeInTheDocument();
    expect(screen.getByText("Vegetarian options: Yes")).toBeInTheDocument();
    expect(screen.getByText("Vegan options: No")).toBeInTheDocument();
    expect(screen.getByText("Cuisine: portuguese, seafood")).toBeInTheDocument();
  });

  it("shows FHRS 0 as 0, with the FSA's words", () => {
    card(
      venue({
        hygiene_status: "rated",
        hygiene: {
          fhrs_id: 1,
          scheme: "FHRS",
          value: "0",
          rating_date: "2026-10-14",
          source: FSA_LIVE,
        },
      }),
    );
    expect(
      screen.getByText("Hygiene rating: FHRS 0 (urgent improvement is necessary)"),
    ).toBeInTheDocument();
    expect(screen.getByText("Inspected 14 Oct 2026")).toBeInTheDocument();
    expect(screen.getByText(/Open Government Licence v3\.0/)).toBeInTheDocument();
  });

  it("shows an FHIS value as given, with its check date", () => {
    card(
      venue({
        hygiene_status: "rated",
        hygiene: {
          fhrs_id: 2,
          scheme: "FHIS",
          value: "Pass",
          rating_date: "2026-10-14",
          source: FSA_LIVE,
        },
      }),
    );
    expect(screen.getByText("Hygiene rating: FHIS Pass")).toBeInTheDocument();
    expect(screen.getByText("Checked 14 Oct 2026")).toBeInTheDocument();
  });

  it("shows no hygiene line outside the scheme, Not known when unlinked, Unavailable when the source is down", () => {
    const { unmount } = card(venue({ hygiene_status: "not_in_scheme" }));
    expect(screen.queryByText(/Hygiene/)).not.toBeInTheDocument();
    unmount();
    const second = card(venue({ hygiene_status: "not_known" }));
    expect(screen.getByText("Hygiene rating: Not known")).toBeInTheDocument();
    second.unmount();
    card(venue({ hygiene_status: "unavailable" }));
    expect(screen.getByText("Hygiene rating: Unavailable")).toBeInTheDocument();
  });

  it("never draws stars", () => {
    const { container } = card(
      venue({
        hygiene_status: "rated",
        hygiene: { fhrs_id: 1, scheme: "FHRS", value: "5", rating_date: null, source: FSA_LIVE },
      }),
    );
    expect(container.textContent).not.toMatch(/star|★|⭐/i);
    expect(container.querySelector("svg.lucide-star")).toBeNull();
  });

  it("carries its source label", () => {
    card();
    expect(screen.getByText("Live")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "OpenStreetMap" })).toBeInTheDocument();
  });

  it("marks the selected card with aria-current and a bold name, and the button selects it", () => {
    const onSelect = vi.fn();
    card(venue(), { selected: true, onSelect });
    expect(screen.getByRole("listitem")).toHaveAttribute("aria-current", "true");
    expect(screen.getByRole("heading", { level: 3 }).className).toMatch(/font-bold/);
    fireEvent.click(screen.getByRole("button", { name: /Sample Taberna/ }));
    expect(onSelect).toHaveBeenCalledOnce();
  });

  it("opens the website only when it is an http address", () => {
    card(venue({ website: "javascript:alert(1)" }));
    expect(screen.queryByRole("link", { name: /Website/ })).not.toBeInTheDocument();
  });
});
