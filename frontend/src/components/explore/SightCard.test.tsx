import { render, screen } from "@testing-library/react";

import { expectNoEmDash } from "@/test/copy";

import { OSM_LIVE, WIKIVOYAGE, sight } from "./fixtures";
import { SightCard } from "./SightCard";

function card(s = sight()) {
  return render(
    <ul>
      <SightCard sight={s} labels={[OSM_LIVE]} />
    </ul>,
  );
}

describe("SightCard", () => {
  it("shows the OpenStreetMap and Wikivoyage labels separately", () => {
    card(sight({ summary: "A hilltop fortress.", summary_source: WIKIVOYAGE }));
    expect(screen.getByRole("link", { name: "OpenStreetMap" })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Wikivoyage" })).toBeInTheDocument();
    expect(screen.getAllByText("Live")).toHaveLength(2);
  });

  it("names CC BY-SA 4.0 and links to the guide page beside the summary", () => {
    card(sight({ summary: "A hilltop fortress.", summary_source: WIKIVOYAGE }));
    expect(screen.getByText("A hilltop fortress.")).toBeInTheDocument();
    expect(screen.getByText("CC BY-SA 4.0")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Read the guide" })).toHaveAttribute(
      "href",
      WIKIVOYAGE.source_url,
    );
  });

  it("shows no empty quote and no licence when there is no summary", () => {
    const { container } = card();
    expect(container.querySelector("blockquote")).toBeNull();
    expect(screen.queryByText("CC BY-SA 4.0")).not.toBeInTheDocument();
    expect(screen.queryByRole("link", { name: "Wikivoyage" })).not.toBeInTheDocument();
  });

  it("says Not known for missing opening hours, never Closed", () => {
    const { container } = card();
    expect(screen.getByText("Opening hours: Not known")).toBeInTheDocument();
    expect(container.textContent).not.toMatch(/closed/i);
    expectNoEmDash(container);
  });

  it("shows opening hours as tagged", () => {
    card(sight({ opening_hours: "Tu-Su 09:00-18:00" }));
    expect(screen.getByText("Opening hours: Tu-Su 09:00-18:00")).toBeInTheDocument();
  });
});
