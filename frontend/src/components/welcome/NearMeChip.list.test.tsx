import { act, fireEvent, render, screen, waitFor } from "@testing-library/react";

import { NearMeChip } from "./NearMeChip";

// The town list cannot be loaded (the traveller went offline after the page loaded).
vi.mock("@/lib/nearMe/towns.json", () => {
  throw new Error("Failed to fetch dynamically imported module");
});

afterEach(() => {
  Reflect.deleteProperty(navigator, "geolocation");
});

describe("NearMeChip, with the town list unavailable", () => {
  it("says the town list could not load, with the privacy link", async () => {
    Object.defineProperty(navigator, "geolocation", {
      value: {
        getCurrentPosition: (ok: PositionCallback) =>
          ok({ coords: { latitude: 55.95, longitude: -3.19 } } as GeolocationPosition),
      },
      configurable: true,
    });
    const onTown = vi.fn();
    render(<NearMeChip onTown={onTown} disabled={false} />);
    await act(async () => {
      fireEvent.click(screen.getByRole("button", { name: "Near me" }));
    });
    await waitFor(() =>
      expect(screen.getByRole("status")).toHaveTextContent(
        "Layover could not load its town list. Check your connection, or type a town.",
      ),
    );
    expect(screen.getByRole("link", { name: "How Near me works" })).toHaveAttribute(
      "href",
      "/privacy#near-me",
    );
    expect(onTown).not.toHaveBeenCalled();
  });
});
