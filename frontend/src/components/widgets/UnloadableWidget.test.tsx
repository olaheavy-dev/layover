import { render, screen } from "@testing-library/react";

import { sampleOf, sampleStates, renderLive } from "./testing";
import { TITLES, UnloadableWidget } from "./UnloadableWidget";
import { Widget } from "./Widget";

// Source: schemas/samples/widgets/unloadable, and the owner's wording for #267 (decision of
// 12 Dec 2026, "Show that widget's error").
const LINE = "Layover could not show this part of your trip. The rest is unchanged.";

describe("UnloadableWidget", () => {
  it("is tested against every sample state", async () => {
    expect(await sampleStates("unloadable")).toEqual(["error"]);
  });

  it("says the card could not be shown, and the rest is unchanged", async () => {
    renderLive(<UnloadableWidget widget={await sampleOf("unloadable", "error")} />);
    // The sample is a stored daylight card.
    expect(screen.getByRole("heading", { name: "Daylight" })).toBeInTheDocument();
    expect(screen.getByRole("alert")).toHaveTextContent("Unavailable");
    expect(screen.getByText(LINE)).toBeInTheDocument();
  });

  it("an unknown kind is titled Part of your trip", async () => {
    const widget = { ...(await sampleOf("unloadable", "error")), original_kind: "a_retired_kind" };
    render(<UnloadableWidget widget={widget} />);
    expect(screen.getByRole("heading", { name: "Part of your trip" })).toBeInTheDocument();
    expect(screen.queryByText(/a_retired_kind/)).toBeNull();
    expect(screen.getByText(LINE)).toBeInTheDocument();
  });

  it("no Try again", async () => {
    render(<UnloadableWidget widget={await sampleOf("unloadable", "error")} />);
    expect(screen.queryByRole("button")).toBeNull();
    expect(screen.queryByText(/try again/i)).toBeNull();
  });

  it.each(Object.entries(TITLES))(
    "titles a %s card as that widget titles its own filled sample",
    async (kind, title) => {
      const widget = await sampleOf(kind as never, "filled");
      render(<Widget widget={widget} />);
      expect(screen.getAllByRole("heading")[0]?.textContent).toBe(title);
    },
  );
});
