import { fireEvent, render, screen } from "@testing-library/react";
import { vi } from "vitest";

import { expectNoEmDash } from "@/test/copy";

import { OSM_LIVE } from "./fixtures";
import { PinPreview } from "./PinPreview";

function preview(website: string | null = null, onClose = () => {}) {
  return render(
    <PinPreview
      place="Lisbon"
      eyebrow="Dining · Restaurant"
      name="Sample Taberna"
      website={website}
      labels={[OSM_LIVE]}
      onClose={onClose}
    />,
  );
}

describe("PinPreview", () => {
  it("Add to a new trip fills the composer and sends nothing", () => {
    const fetchSpy = vi.spyOn(globalThis, "fetch");
    const { container } = preview();
    const link = screen.getByRole("link", { name: "Add to a new trip" });
    // A plain link to the welcome page with the words in `?q=`; clicking it makes no request here.
    expect(link).toHaveAttribute(
      "href",
      "/?q=" + encodeURIComponent("A trip to Lisbon, with Sample Taberna"),
    );
    fireEvent.click(link);
    expect(fetchSpy).not.toHaveBeenCalled();
    expect(window.localStorage.length).toBe(0);
    expect(window.sessionStorage.length).toBe(0);
    expectNoEmDash(container);
    fetchSpy.mockRestore();
  });

  it("closes with a 44 px button and shows its source", () => {
    const onClose = vi.fn();
    preview(null, onClose);
    const close = screen.getByRole("button", { name: "Close the selected place" });
    expect(close.className).toMatch(/size-11/);
    fireEvent.click(close);
    expect(onClose).toHaveBeenCalled();
    expect(screen.getByRole("link", { name: "OpenStreetMap" })).toBeInTheDocument();
  });

  it("links the website only when it is an http address", () => {
    const { unmount } = preview("https://example.org/");
    expect(screen.getByRole("link", { name: /Website/ })).toHaveAttribute(
      "href",
      "https://example.org/",
    );
    unmount();
    preview("javascript:alert(1)");
    expect(screen.queryByRole("link", { name: /Website/ })).not.toBeInTheDocument();
  });
});
