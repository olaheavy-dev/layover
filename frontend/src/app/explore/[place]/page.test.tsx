import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { Component, type ReactNode } from "react";
import { vi } from "vitest";

import { result, UNAVAILABLE } from "@/components/explore/fixtures";
import { getExplorePlace, type PlaceLookup } from "@/lib/explorePlace";
import { expectNoEmDash } from "@/test/copy";
import { pathOf } from "@/test/requests";

import ExplorePlace from "./page";

vi.mock("@/lib/explorePlace", () => ({ getExplorePlace: vi.fn() }));

vi.mock("next/navigation", async (original) => ({
  ...(await original<object>()),
  useRouter: () => ({ push: () => {}, replace: replaceSpy }),
}));
// The map needs WebGL: the page is tested without it (the map has its own tests).
vi.mock("@/components/explore/ExploreMap", () => ({ ExploreMap: () => <div data-testid="map" /> }));
const replaceSpy = vi.fn();

// What Next.js's not-found boundary catches: an error whose digest says 404.
class Boundary extends Component<{ children: ReactNode }, { digest: string | null }> {
  override state = { digest: null as string | null };
  static getDerivedStateFromError(error: { digest?: string }) {
    return { digest: error.digest ?? "error" };
  }
  override render() {
    return this.state.digest ? <p>caught {this.state.digest}</p> : this.props.children;
  }
}

function answer(status: number, body?: unknown) {
  return vi
    .spyOn(globalThis, "fetch")
    .mockImplementation(
      async () => new Response(body === undefined ? null : JSON.stringify(body), { status }),
    );
}

async function open(place: string, query: { from?: string; to?: string } = {}) {
  const page = await ExplorePlace({
    params: Promise.resolve({ place }),
    searchParams: Promise.resolve(query),
  });
  return render(<Boundary>{page}</Boundary>);
}

// The place list says the place is Lisbon unless a test says otherwise.
function listSays(lookup?: PlaceLookup) {
  vi.mocked(getExplorePlace).mockResolvedValue(lookup ?? { kind: "place", place: result().place });
}

beforeEach(() => listSays());

afterEach(() => {
  vi.restoreAllMocks();
  replaceSpy.mockReset();
});

describe("/explore/{place}", () => {
  it("shows the place from the API's answer, with one h1 and the source-labelled cards", async () => {
    const spy = answer(200, result());
    const { container } = await open("lisbon");
    await screen.findByRole("heading", { level: 3, name: "Sample Taberna" });
    expect(screen.getAllByRole("heading", { level: 1 })).toHaveLength(1);
    expect(screen.getByRole("heading", { level: 1 })).toHaveTextContent("Lisbon, Portugal");
    expect(pathOf(spy.mock.calls[0]?.[0])).toBe("/api/v1/explore/lisbon");
    expect(screen.getByRole("link", { name: /Plan a trip/ })).toHaveAttribute(
      "href",
      "/?q=" + encodeURIComponent("A trip to Lisbon"),
    );
    // Events are not offered yet.
    expect(screen.queryByRole("button", { name: "Events" })).not.toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Privacy" })).toHaveAttribute("href", "/privacy");
    expectNoEmDash(container);
    expect(container.textContent).not.toMatch(/\bsafe\b/i);
  });

  it("an unknown place is not found, and the dining is never asked for", async () => {
    listSays({ kind: "missing" });
    const spy = answer(200, result());
    await expect(open("nowhere")).rejects.toMatchObject({
      digest: "NEXT_HTTP_ERROR_FALLBACK;404",
    });
    expect(getExplorePlace).toHaveBeenCalledWith("nowhere");
    expect(spy).not.toHaveBeenCalled();
  });

  it("a malformed address is not found and never reaches the API", async () => {
    const spy = answer(200, result());
    await expect(open("Not A Slug")).rejects.toMatchObject({
      digest: "NEXT_HTTP_ERROR_FALLBACK;404",
    });
    expect(spy).not.toHaveBeenCalled();
    expect(getExplorePlace).not.toHaveBeenCalled();
  });

  it("shows the place's name and the search box's text before the answer arrives", async () => {
    vi.spyOn(globalThis, "fetch").mockImplementation(() => new Promise(() => {}));
    await open("lisbon");
    expect(screen.getByRole("heading", { level: 1 })).toHaveTextContent("Lisbon, Portugal");
    expect(screen.queryByText("Loading the place")).not.toBeInTheDocument();
    expect(screen.getByRole("combobox")).toHaveValue("Lisbon, Portugal");
  });

  it("a bare name opens the one place the list has, under that place's own slug", async () => {
    listSays({ kind: "place", place: { ...result().place, slug: "parana-argentina" } });
    const spy = answer(200, result());
    await open("parana");
    await screen.findByRole("heading", { level: 3, name: "Sample Taberna" });
    expect(pathOf(spy.mock.calls[0]?.[0])).toBe("/api/v1/explore/parana-argentina");
  });

  it("a shared name offers its countries, under a neutral title, and asks nothing else", async () => {
    const spy = answer(200, result());
    listSays({
      kind: "choices",
      detail: "Which country is Valencia in?",
      choices: [
        {
          qid: "Q8818",
          name: "Valencia",
          country: "Spain",
          slug: "valencia-spain",
          position: null,
        },
        {
          qid: "Q54880",
          name: "Valencia",
          country: "Venezuela",
          slug: "valencia-venezuela",
          position: null,
        },
      ],
    });
    await open("valencia");
    expect(
      await screen.findByRole("heading", { level: 2, name: "Which country is Valencia in?" }),
    ).toBeInTheDocument();
    expect(screen.getByRole("heading", { level: 1 })).toHaveTextContent("Choose a place");
    expect(screen.queryByText("Loading the place")).not.toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Valencia, Spain" })).toHaveAttribute(
      "href",
      "/explore/valencia-spain",
    );
    expect(screen.getByRole("link", { name: "Valencia, Venezuela" })).toHaveAttribute(
      "href",
      "/explore/valencia-venezuela",
    );
    expect(spy).not.toHaveBeenCalled();
  });

  it("sends the dates from the address, and only when both are real dates", async () => {
    const spy = answer(200, result());
    await open("lisbon", { from: "2027-05-10", to: "2027-05-14" });
    await screen.findByRole("heading", { level: 3, name: "Sample Taberna" });
    expect(pathOf(spy.mock.calls[0]?.[0])).toBe(
      "/api/v1/explore/lisbon?from=2027-05-10&to=2027-05-14",
    );
    spy.mockClear();
    await open("lisbon", { from: "2027-05-10", to: "soon" });
    await waitFor(() => expect(spy).toHaveBeenCalled());
    expect(pathOf(spy.mock.calls[0]?.[0])).toBe("/api/v1/explore/lisbon");
  });

  it("changing the dates puts them in the address", async () => {
    answer(200, result());
    await open("lisbon");
    await screen.findByRole("heading", { level: 3, name: "Sample Taberna" });
    fireEvent.click(screen.getByRole("button", { name: /Change dates/ }));
    fireEvent.change(screen.getByLabelText("To"), { target: { value: "2027-06-01" } });
    fireEvent.change(screen.getByLabelText("From"), { target: { value: "2027-05-20" } });
    fireEvent.click(screen.getByRole("button", { name: "Apply" }));
    expect(replaceSpy).toHaveBeenCalledWith("/explore/lisbon?from=2027-05-20&to=2027-06-01", {
      scroll: false,
    });
  });

  it("when the API can't be reached it says so and offers Try again", async () => {
    const spy = vi.spyOn(globalThis, "fetch").mockRejectedValueOnce(new Error("offline"));
    await open("lisbon");
    const alert = await screen.findByRole("alert");
    expect(alert).toHaveTextContent("Explore could not load this place");
    spy.mockResolvedValue(new Response(JSON.stringify(result()), { status: 200 }));
    fireEvent.click(within(alert).getByRole("button", { name: "Try again" }));
    await screen.findByRole("heading", { level: 3, name: "Sample Taberna" });
  });

  it("refused dates give a way back to the default", async () => {
    answer(422);
    await open("lisbon", { from: "2020-01-01", to: "2020-01-02" });
    expect(await screen.findByText("Those dates can't be used")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Use the next 30 days" })).toHaveAttribute(
      "href",
      "/explore/lisbon",
    );
  });

  it("a Try again that ends after the dates change leaves the new answer in place", async () => {
    const base = result();
    const failed = {
      ...base,
      dining: { ...base.dining, state: "error" as const, venues: [], sources: [UNAVAILABLE] },
    };
    const spy = vi
      .spyOn(globalThis, "fetch")
      .mockResolvedValue(new Response(JSON.stringify(failed), { status: 200 }));
    const view = await open("lisbon");
    const banner = await screen.findByRole("alert");
    // The retry hangs until the dates have changed and their answer has arrived.
    let finish: (response: Response) => void = () => {};
    spy.mockImplementationOnce(() => new Promise((resolve) => (finish = resolve)));
    fireEvent.click(within(banner).getByRole("button", { name: "Try again" }));
    spy.mockResolvedValue(new Response(JSON.stringify(base), { status: 200 }));
    const page = await ExplorePlace({
      params: Promise.resolve({ place: "lisbon" }),
      searchParams: Promise.resolve({ from: "2027-05-20", to: "2027-06-01" }),
    });
    view.rerender(<Boundary>{page}</Boundary>);
    await screen.findByRole("heading", { level: 3, name: "Sample Taberna" });
    finish(new Response(JSON.stringify(failed), { status: 200 }));
    await waitFor(() => expect(spy).toHaveBeenCalledTimes(3));
    await new Promise((resolve) => setTimeout(resolve, 0));
    expect(screen.queryByText("Loading the places")).not.toBeInTheDocument();
    expect(screen.getByRole("heading", { level: 3, name: "Sample Taberna" })).toBeInTheDocument();
  });

  it("Try again on one failed section asks again and keeps the other", async () => {
    const base = result();
    const failed = {
      ...base,
      dining: { ...base.dining, state: "error" as const, venues: [], sources: [UNAVAILABLE] },
    };
    const spy = vi
      .spyOn(globalThis, "fetch")
      .mockResolvedValue(new Response(JSON.stringify(failed), { status: 200 }));
    await open("lisbon");
    const banner = await screen.findByRole("alert");
    expect(banner).toHaveTextContent("Dining unavailable right now");
    expect(screen.getByRole("heading", { level: 3, name: "Sample Castle" })).toBeInTheDocument();
    spy.mockResolvedValue(new Response(JSON.stringify(base), { status: 200 }));
    fireEvent.click(within(banner).getByRole("button", { name: "Try again" }));
    await screen.findByRole("heading", { level: 3, name: "Sample Taberna" });
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
    expect(screen.getByRole("heading", { level: 3, name: "Sample Castle" })).toBeInTheDocument();
  });

  it("selecting a card shows its selected-pin card, and closing it clears the selection", async () => {
    answer(200, result());
    await open("lisbon");
    await screen.findByRole("heading", { level: 3, name: "Sample Taberna" });
    fireEvent.click(screen.getByRole("button", { name: /Sample Taberna/ }));
    const card = screen.getByRole("region", { name: "Selected: Sample Taberna" });
    expect(within(card).getByRole("link", { name: "Add to a new trip" })).toBeInTheDocument();
    fireEvent.click(within(card).getByRole("button", { name: "Close the selected place" }));
    expect(
      screen.queryByRole("region", { name: "Selected: Sample Taberna" }),
    ).not.toBeInTheDocument();
  });
});
