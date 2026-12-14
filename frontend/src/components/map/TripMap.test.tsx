import { act, render, screen, waitFor, within } from "@testing-library/react";

import { MAP_LOAD_TIMEOUT_MS, WELCOME_BOUNDS } from "./mapConfig";
import { TripMap } from "./TripMap";

// maplibre-gl draws with WebGL, which jsdom does not have: a stand-in records how the page uses it.
type Handler = (event?: unknown) => void;
class FakeMap {
  static instances: FakeMap[] = [];
  static throwOnCreate = false;
  handlers = new Map<string, Handler[]>();
  canvas = document.createElement("canvas");
  removed = false;
  flights: Record<string, unknown>[] = [];
  fits: unknown[][] = [];
  constructor(public options: Record<string, unknown>) {
    if (FakeMap.throwOnCreate) throw new Error("WebGL is not supported");
    FakeMap.instances.push(this);
    (options.container as HTMLElement).appendChild(this.canvas);
  }
  on(name: string, handler: Handler) {
    this.handlers.set(name, [...(this.handlers.get(name) ?? []), handler]);
    return this;
  }
  emit(name: string, event?: unknown) {
    for (const handler of this.handlers.get(name) ?? []) handler(event);
  }
  getCanvas() {
    return this.canvas;
  }
  getCanvasContainer() {
    return this.options.container as HTMLElement;
  }
  getLayer() {
    return undefined;
  }
  setLayoutProperty() {}
  getLayoutProperty() {
    return "visible";
  }
  flyTo(options: Record<string, unknown>) {
    this.flights.push(options);
  }
  paddings: unknown[] = [];
  setPadding(padding: unknown) {
    this.paddings.push(padding);
  }
  fitBounds(...args: unknown[]) {
    this.fits.push(args);
  }
  remove() {
    this.removed = true;
  }
}
class FakeMarker {
  static instances: FakeMarker[] = [];
  removed = false;
  position: [number, number] | null = null;
  constructor(public options: { element: HTMLElement }) {
    FakeMarker.instances.push(this);
  }
  setLngLat(position: [number, number]) {
    this.position = position;
    return this;
  }
  addTo(map: FakeMap) {
    map.getCanvasContainer().appendChild(this.options.element);
    return this;
  }
  remove() {
    this.removed = true;
    this.options.element.remove();
  }
}
vi.mock("maplibre-gl", () => ({ Map: FakeMap, Marker: FakeMarker, setWorkerUrl: vi.fn() }));
vi.mock("maplibre-gl/dist/maplibre-gl.css", () => ({}));

const place = (name: string, lat: number, lon: number) => ({ name, lat, lon, url: null });
const withMap = (map: object) => ({
  place_widgets: [{ kind: "map", state: "filled", sources: [], ...map }],
});
// Source: schemas/samples/widgets/map/filled.json.
const lisbon = withMap({
  centre: place("Lisbon centre", 38.708, -9.139),
  hotel: place("Sample Hotel Alfama", 38.71177, -9.12838),
}) as never;

async function mapOf() {
  await waitFor(() => expect(FakeMap.instances.length).toBeGreaterThan(0));
  return FakeMap.instances.at(-1)!;
}

describe("TripMap", () => {
  beforeEach(() => {
    FakeMap.instances = [];
    FakeMarker.instances = [];
    FakeMap.throwOnCreate = false;
  });
  afterEach(() => vi.useRealTimers());

  it("names the canvas and points to the panel for the places", async () => {
    render(<TripMap trip={lisbon} padding={{}} />);
    const map = await mapOf();
    expect(map.canvas).toHaveAttribute(
      "aria-label",
      "Map of your trip. The places are listed in the trip panel.",
    );
  });

  it("pins are hidden from screen readers", async () => {
    render(<TripMap trip={lisbon} padding={{}} />);
    const map = await mapOf();
    act(() => map.emit("load"));
    await waitFor(() => expect(FakeMarker.instances).toHaveLength(2));
    for (const marker of FakeMarker.instances) {
      expect(marker.options.element).toHaveAttribute("aria-hidden", "true");
    }
    expect(FakeMarker.instances.map((m) => m.position)).toEqual([
      [-9.139, 38.708],
      [-9.12838, 38.71177],
    ]);
  });

  it("frames the pins, with the panel's padding, and the Europe view with no pins", async () => {
    render(<TripMap trip={lisbon} padding={{ left: 444 }} />);
    const map = await mapOf();
    expect(map.options.bounds).toEqual([
      [-9.139, 38.708],
      [-9.12838, 38.71177],
    ]);
    expect(map.options.fitBoundsOptions).toMatchObject({ padding: { left: 444 } });
    render(<TripMap trip={{ place_widgets: [] } as never} padding={{}} />);
    await waitFor(() => expect(FakeMap.instances).toHaveLength(2));
    expect(FakeMap.instances[1]!.options.bounds).toEqual(WELCOME_BOUNDS);
    act(() => FakeMap.instances[1]!.emit("load"));
    expect(FakeMarker.instances).toHaveLength(0);
  });

  it("moves the camera when the padding changes, without essential", async () => {
    const { rerender } = render(<TripMap trip={lisbon} padding={{ left: 444 }} />);
    const map = await mapOf();
    act(() => map.emit("load"));
    await waitFor(() => expect(FakeMarker.instances).toHaveLength(2));
    rerender(<TripMap trip={lisbon} padding={{ left: 0 }} />);
    await waitFor(() => expect(map.fits.length).toBeGreaterThan(0));
    const options = map.fits.at(-1)![1] as Record<string, unknown>;
    expect(options).not.toHaveProperty("essential");
    expect(options.padding).toMatchObject({ left: 0 });
  });

  it("shows the frame while loading, with the credit", async () => {
    render(<TripMap trip={lisbon} padding={{}} />);
    await mapOf();
    expect(screen.getByRole("link", { name: "OpenFreeMap" })).toBeVisible();
    expect(screen.queryByText("The map could not load.")).not.toBeInTheDocument();
  });

  it("keeps the places list and the credit when the map fails", async () => {
    render(<TripMap trip={lisbon} padding={{}} />);
    const map = await mapOf();
    act(() => map.emit("error", { error: new Error("style blocked") }));
    expect(await screen.findByText("The map could not load.")).toBeVisible();
    expect(screen.getByRole("link", { name: "OpenStreetMap" })).toBeVisible();
    const list = screen.getByRole("list", { name: "Places from your trip" });
    expect(
      within(list)
        .getAllByRole("listitem")
        .map((item) => item.textContent),
    ).toEqual(["Lisbon centre", "Sample Hotel Alfama"]);
  });

  it("treats a lost WebGL context as a failure and keeps the places list", async () => {
    render(<TripMap trip={lisbon} padding={{}} />);
    const map = await mapOf();
    act(() => void map.canvas.dispatchEvent(new Event("webglcontextlost")));
    expect(await screen.findByText("The map could not load.")).toBeVisible();
    expect(screen.getByRole("list", { name: "Places from your trip" })).toBeInTheDocument();
  });

  it("places the failure list beyond the panel's clearance, not under the panel", async () => {
    render(<TripMap trip={lisbon} padding={{ left: 444 }} />);
    const map = await mapOf();
    act(() => map.emit("error", { error: new Error("style blocked") }));
    const list = await screen.findByRole("list", { name: "Places from your trip" });
    // 444 px of clearance plus the list's own 12 px margin.
    expect(list).toHaveStyle({ left: "456px" });
  });

  it("falls back when WebGL is missing and when 10 s pass", async () => {
    FakeMap.throwOnCreate = true;
    const { unmount } = render(<TripMap trip={lisbon} padding={{}} />);
    expect(await screen.findByText("The map could not load.")).toBeVisible();
    unmount();
    FakeMap.throwOnCreate = false;
    vi.useFakeTimers({ shouldAdvanceTime: true });
    render(<TripMap trip={lisbon} padding={{}} />);
    await mapOf();
    act(() => void vi.advanceTimersByTime(MAP_LOAD_TIMEOUT_MS + 10));
    expect(screen.getByText("The map could not load.")).toBeInTheDocument();
  });

  it("shows no places list when the map works", async () => {
    render(<TripMap trip={lisbon} padding={{}} />);
    const map = await mapOf();
    act(() => map.emit("load"));
    expect(screen.queryByRole("list")).not.toBeInTheDocument();
  });

  it("frames the followed pins instead of all of them", async () => {
    const pins = [
      {
        id: "hotel",
        kind: "hotel" as const,
        name: "Sample Hotel Alfama",
        lat: 38.71177,
        lon: -9.12838,
      },
    ];
    const { rerender } = render(<TripMap trip={lisbon} padding={{}} />);
    const map = await mapOf();
    act(() => map.emit("load"));
    await waitFor(() => expect(FakeMarker.instances).toHaveLength(2));
    rerender(<TripMap trip={lisbon} padding={{ bottom: 380 }} frame={{ pins, seq: 1 }} />);
    await waitFor(() => expect(map.fits.length).toBeGreaterThan(0));
    const [bounds, options] = map.fits.at(-1)! as [unknown, { padding: unknown }];
    expect(bounds).toEqual([
      [-9.12838, 38.71177],
      [-9.12838, 38.71177],
    ]);
    expect(options.padding).toMatchObject({ bottom: 380, left: 0 });
  });

  it("new content never moves the camera once a target is followed", async () => {
    const pins = [
      { id: "centre", kind: "centre" as const, name: "Lisbon centre", lat: 38.708, lon: -9.139 },
    ];
    const { rerender } = render(<TripMap trip={lisbon} padding={{}} frame={{ pins, seq: 1 }} />);
    const map = await mapOf();
    act(() => map.emit("load"));
    await waitFor(() => expect(map.fits.length).toBeGreaterThan(0));
    const before = map.fits.length;
    const more = withMap({
      centre: place("Lisbon centre", 38.708, -9.139),
      hotel: place("Sample Hotel Alfama", 38.71177, -9.12838),
      stops: [place("Time Out Market", 38.7068, -9.1456)],
    }) as never;
    rerender(<TripMap trip={more} padding={{}} frame={{ pins, seq: 1 }} />);
    await waitFor(() => expect(FakeMarker.instances.length).toBeGreaterThan(2));
    expect(map.fits).toHaveLength(before);
  });

  it("reports a drag by hand as a pan, so following can pause", async () => {
    const onPan = vi.fn();
    render(<TripMap trip={lisbon} padding={{}} onPan={onPan} />);
    const map = await mapOf();
    act(() => map.emit("load"));
    expect(onPan).not.toHaveBeenCalled();
    act(() => map.emit("dragstart"));
    expect(onPan).toHaveBeenCalledTimes(1);
  });

  it("a padding change after a pan does not refit, so the map keeps the traveller's view", async () => {
    const { rerender } = render(<TripMap trip={lisbon} padding={{ bottom: 380 }} />);
    const map = await mapOf();
    act(() => map.emit("load"));
    await waitFor(() => expect(map.fits.length).toBeGreaterThan(0));
    act(() => map.emit("dragstart"));
    const fits = map.fits.length;
    rerender(<TripMap trip={lisbon} padding={{ bottom: 104 }} />);
    await waitFor(() => expect(map.paddings.length).toBeGreaterThan(0));
    expect(map.fits).toHaveLength(fits);
    expect(map.paddings.at(-1)).toMatchObject({ bottom: 104 });
  });

  it("a pick after a pan refits even when the pins are the same", async () => {
    const pins = [
      { id: "centre", kind: "centre" as const, name: "Lisbon centre", lat: 38.708, lon: -9.139 },
    ];
    const { rerender } = render(<TripMap trip={lisbon} padding={{}} frame={{ pins, seq: 1 }} />);
    const map = await mapOf();
    act(() => map.emit("load"));
    await waitFor(() => expect(map.fits.length).toBeGreaterThan(0));
    act(() => map.emit("dragstart"));
    const fits = map.fits.length;
    rerender(<TripMap trip={lisbon} padding={{}} frame={{ pins, seq: 2 }} />);
    await waitFor(() => expect(map.fits.length).toBe(fits + 1));
  });

  it("marks the failure message and the fallback credit, so a phone's sheet can clear them", async () => {
    render(<TripMap trip={lisbon} padding={{}} />);
    const map = await mapOf();
    // While loading, the static credit is in a marked overlay.
    expect(document.querySelector("[data-map-fallback]")).not.toBeNull();
    act(() => map.emit("error", { error: new Error("style blocked") }));
    const message = await screen.findByText("The map could not load.");
    expect(message).toHaveAttribute("data-map-failure");
    expect(document.querySelector("[data-map-fallback] a")).not.toBeNull();
  });
});
