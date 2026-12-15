import { act, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { vi } from "vitest";

import { expectNoEmDash } from "@/test/copy";
import { pathOf } from "@/test/requests";

import { PlaceSearch } from "./PlaceSearch";

const push = vi.fn();
vi.mock("next/navigation", () => ({ useRouter: () => ({ push }) }));
vi.mock("@/lib/nearMe/towns.json", () => ({
  default: { box: [49.0, -11.0, 61.5, 2.5], towns: [["Edinburgh", 55.9533, -3.1883, 1]] },
}));

const LISBON = { qid: "Q597", name: "Lisbon", country: "Portugal", slug: "lisbon", position: null };

afterEach(() => {
  vi.restoreAllMocks();
  push.mockReset();
});

function answerWith(places: unknown[]) {
  return vi
    .spyOn(globalThis, "fetch")
    .mockResolvedValue(new Response(JSON.stringify(places), { status: 200 }));
}

describe("PlaceSearch", () => {
  it("offers places as you type and opens the one you choose", async () => {
    const spy = answerWith([LISBON]);
    const { container } = render(<PlaceSearch />);
    fireEvent.change(screen.getByRole("combobox", { name: "Search any city or UK town" }), {
      target: { value: "Lis" },
    });
    const option = await screen.findByRole("option", { name: "Lisbon, Portugal" });
    expect(pathOf(spy.mock.calls[0]?.[0])).toBe("/api/v1/places?q=Lis");
    fireEvent.click(option);
    expect(push).toHaveBeenCalledWith("/explore/lisbon");
    expectNoEmDash(container);
  });

  it("works from the keyboard", async () => {
    answerWith([LISBON]);
    render(<PlaceSearch />);
    const box = screen.getByRole("combobox");
    fireEvent.change(box, { target: { value: "Lis" } });
    await screen.findByRole("option");
    fireEvent.keyDown(box, { key: "ArrowDown" });
    expect(box).toHaveAttribute("aria-activedescendant", expect.stringMatching(/-0$/));
    fireEvent.keyDown(box, { key: "Enter" });
    expect(push).toHaveBeenCalledWith("/explore/lisbon");
  });

  it("sends nothing for a single letter", async () => {
    const spy = answerWith([]);
    render(<PlaceSearch />);
    fireEvent.change(screen.getByRole("combobox"), { target: { value: "L" } });
    await act(async () => {
      await new Promise((resolve) => setTimeout(resolve, 400));
    });
    expect(spy).not.toHaveBeenCalled();
  });

  it("says so when nothing on the list matches", async () => {
    answerWith([]);
    render(<PlaceSearch />);
    fireEvent.change(screen.getByRole("combobox"), { target: { value: "Zzzz" } });
    await waitFor(() =>
      expect(screen.getByText(/No town or city on Layover's list/)).toBeInTheDocument(),
    );
  });

  it("says it could not search, with Try again, and never says nothing matches", async () => {
    const spy = vi.spyOn(globalThis, "fetch").mockRejectedValue(new Error("offline"));
    const { container } = render(<PlaceSearch />);
    fireEvent.change(screen.getByRole("combobox"), { target: { value: "Zzzz" } });
    expect(
      await screen.findByText("Layover could not search its place list just now."),
    ).toBeInTheDocument();
    expect(container.textContent).not.toMatch(/matches/);
    expectNoEmDash(container);
    const retry = screen.getByRole("button", { name: "Try again" });
    expect(retry.className).toMatch(/min-h-11/);
    spy.mockResolvedValue(new Response(JSON.stringify([]), { status: 200 }));
    fireEvent.click(retry);
    await waitFor(() =>
      expect(screen.getByText(/No town or city on Layover's list/)).toBeInTheDocument(),
    );
    expect(screen.queryByText(/could not search/)).not.toBeInTheDocument();
  });

  it("a server error is also a failed search, not an empty one", async () => {
    vi.spyOn(globalThis, "fetch").mockResolvedValue(new Response("{}", { status: 500 }));
    render(<PlaceSearch />);
    fireEvent.change(screen.getByRole("combobox"), { target: { value: "Zzzz" } });
    expect(await screen.findByText(/could not search/)).toBeInTheDocument();
    expect(screen.queryByText(/matches/)).not.toBeInTheDocument();
  });

  it("Near me fills the box with the town's name only", async () => {
    answerWith([]);
    const getCurrentPosition = vi.fn((ok: PositionCallback) =>
      ok({ coords: { latitude: 55.95, longitude: -3.19 } } as GeolocationPosition),
    );
    Object.defineProperty(navigator, "geolocation", {
      value: { getCurrentPosition },
      configurable: true,
    });
    render(<PlaceSearch />);
    fireEvent.click(screen.getByRole("button", { name: "Near me" }));
    await waitFor(() => expect(screen.getByRole("combobox")).toHaveValue("Edinburgh"));
    expect(screen.getByText(/only the nearest town/i)).toBeInTheDocument();
  });

  it("keeps the Near me privacy note and a link to how it works", () => {
    render(<PlaceSearch />);
    expect(screen.getByRole("link", { name: "How Near me works" })).toHaveAttribute(
      "href",
      "/privacy#near-me",
    );
  });
});
