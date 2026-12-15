import { render, screen } from "@testing-library/react";

import { OSM_LIVE, UNAVAILABLE, WIKIVOYAGE } from "./fixtures";
import { SourceLabels, uniqueLabels } from "./SourceLabels";

describe("uniqueLabels", () => {
  it("keeps the first of two labels with the same status and source, and drops the empty ones", () => {
    const again = { ...WIKIVOYAGE, source_url: "https://en.wikivoyage.org/wiki/Elsewhere" };
    expect(uniqueLabels([OSM_LIVE, WIKIVOYAGE, null, again, undefined])).toEqual([
      OSM_LIVE,
      WIKIVOYAGE,
    ]);
  });

  it("keeps two states of one source apart: Live and Unavailable are not the same label", () => {
    expect(uniqueLabels([OSM_LIVE, UNAVAILABLE])).toHaveLength(2);
  });
});

describe("SourceLabels", () => {
  it("puts the labels in one wrapping row, each link a 44 px target over a 24 px row", () => {
    const { container } = render(<SourceLabels labels={[OSM_LIVE, WIKIVOYAGE]} />);
    expect(container.firstElementChild).toHaveClass("flex-wrap");
    for (const name of ["OpenStreetMap", "Wikivoyage"]) {
      const link = screen.getByRole("link", { name });
      expect(link).toHaveClass("min-h-11", "-my-2.5");
    }
  });
});
