import { act, render, screen, waitFor, within } from "@testing-library/react";

import { TOWN_ZOOM } from "./camera";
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
  // What the marks added (G2d): the style's own layers are not in this stand-in.
  sources = new Map<string, unknown>();
  layers = new Map<string, Record<string, unknown>>();
  controls: { control: { onAdd: () => HTMLElement; onRemove: () => void }; position: string }[] =
    [];
  // MapLibre throws on an id that is already there, so a double draw fails here as it would there.
  addSource(id: string, source: unknown) {
    if (this.sources.has(id)) throw new Error(`Source "${id}" already exists.`);
    this.sources.set(id, source);
  }
  addLayer(layer: Record<string, unknown>) {
    if (this.layers.has(layer.id as string)) {
      throw new Error(`Layer with id "${String(layer.id)}" already exists on this map`);
    }
    this.layers.set(layer.id as string, layer);
  }
  // The camera: `moving` is true while a move runs, and `moveend` is emitted by the test.
  moving = false;
  isMoving() {
    return this.moving;
  }
  once(name: string, handler: Handler) {
    const wrapped: Handler = (event) => {
      this.off(name, wrapped);
      handler(event);
    };
    return this.on(name, wrapped);
  }
  off(name: string, handler: Handler) {
    this.handlers.set(
      name,
      (this.handlers.get(name) ?? []).filter((candidate) => candidate !== handler),
    );
    return this;
  }
  getSource(id: string) {
    return this.sources.get(id);
  }
  getLayer(id: string) {
    return this.layers.get(id);
  }
  removeLayer(id: string) {
    this.layers.delete(id);
  }
  removeSource(id: string) {
    this.sources.delete(id);
  }
  addControl(control: { onAdd: () => HTMLElement; onRemove: () => void }, position: string) {
    this.controls.push({ control, position });
    this.getCanvasContainer().appendChild(control.onAdd());
  }
  removeControl(control: { onRemove: () => void }) {
    control.onRemove();
    this.controls = this.controls.filter((entry) => entry.control !== control);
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
  rotation: number | null = null;
  constructor(public options: { element: HTMLElement }) {
    FakeMarker.instances.push(this);
  }
  setLngLat(position: [number, number]) {
    this.position = position;
    return this;
  }
  setRotation(degrees: number) {
    this.rotation = degrees;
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

  it("names the failed-map list after its caller", async () => {
    render(<TripMap trip={lisbon} padding={{}} placesLabel="Places in the sample trip" />);
    const map = await mapOf();
    act(() => map.emit("error", { error: new Error("style blocked") }));
    const list = await screen.findByRole("list", { name: "Places in the sample trip" });
    expect(within(list).getAllByRole("listitem")).toHaveLength(2);
    expect(screen.queryByRole("list", { name: "Places from your trip" })).not.toBeInTheDocument();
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

  it("puts the failure message in the fallback's own flow above the credit, so no credit is covered", async () => {
    render(<TripMap trip={lisbon} padding={{}} />);
    const map = await mapOf();
    act(() => map.emit("error", { error: new Error("style blocked") }));
    const message = await screen.findByText("The map could not load.");
    const fallback = message.closest("[data-map-fallback]")!;
    expect(fallback).not.toBeNull();
    const credit = fallback.querySelector("a")!;
    // The message comes before the credit in the same column; it is not positioned over it.
    expect(message.compareDocumentPosition(credit) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
    expect(message).not.toHaveClass("absolute");
    // And it stays one element that a screen reader hears change: it is mounted while loading too.
  });
});

// The marks (G2d). Positions: schemas/samples/trip/sample-lisbon.json (Manchester and Lisbon
// airports from OurAirports, Valencia from the comparison, two stops of Day 1).
describe("TripMap marks", () => {
  const route = (to: [number, number]) => ({
    origin: { iata: "MAN", name: "Manchester Airport", position: { lat: 53.3494, lon: -2.2795 } },
    destination: { iata: "LIS", name: "Lisbon Airport", position: { lat: to[0], lon: to[1] } },
  });
  const marked = (extra: object = {}) =>
    ({
      ...(lisbon as object),
      chosen_place: "Lisbon",
      comparison: {
        cards: [
          {
            place: "Lisbon",
            position: { lat: 38.708, lon: -9.139 },
            route: route([38.7813, -9.1359]),
          },
          {
            place: "Valencia",
            position: { lat: 39.47, lon: -0.376 },
            route: route([39.4893, -0.4816]),
          },
          { place: "Valletta", route: null },
        ],
      },
      days: [
        {
          day_number: 1,
          stops: [
            { name: "Castelo", position: { lat: 38.71389, lon: -9.13333 } },
            { name: "Santa Luzia", position: { lat: 38.71169, lon: -9.13021 } },
            { name: "A walk", kind: "walk" },
          ],
        },
        { day_number: 2, stops: [{ name: "Belem", position: { lat: 38.69139, lon: -9.21583 } }] },
      ],
      ...extra,
    }) as never;

  beforeEach(() => {
    FakeMap.instances = [];
    FakeMarker.instances = [];
    vi.stubGlobal("matchMedia", (query: string) => ({ matches: query.includes("reduce") }));
  });
  afterEach(() => {
    vi.unstubAllGlobals();
    vi.restoreAllMocks();
  });

  async function loaded(trip: never) {
    const view = render(<TripMap trip={trip} padding={{}} />);
    const map = await mapOf();
    act(() => map.emit("load"));
    return { ...view, map };
  }
  const marks = (kind: string) =>
    FakeMarker.instances.filter((m) => m.options.element.dataset.mark === kind && !m.removed);

  it("draws the arcs: one solid, the others faint, and none for a null route", async () => {
    const { map } = await loaded(marked());
    await waitFor(() => expect(map.layers.size).toBeGreaterThan(0));
    const features = (
      map.sources.get("layover-arcs") as { data: { features: { properties: { style: string } }[] } }
    ).data.features;
    expect(features.map((f) => f.properties.style)).toEqual(["solid", "faint"]);
    expect(
      document.querySelector("[data-mark-layers]")?.getAttribute("data-mark-layers"),
    ).toContain("layover-arcs-solid");
  });

  it("draws round pins for the compared places that have a position, not the chosen one twice", async () => {
    await loaded(marked());
    await waitFor(() => expect(marks("compare")).toHaveLength(1));
    expect(marks("compare")[0]!.position).toEqual([-0.376, 39.47]);
  });

  it("draws one day's route, numbering its stops, so no two days share numbers", async () => {
    const { map } = await loaded(marked());
    await waitFor(() => expect(marks("stop")).toHaveLength(2));
    // Day 1 only: its two pinned stops, 1 and 2 (the walk has no position); Day 2 is in the panel.
    expect(marks("stop").map((m) => m.options.element.textContent)).toEqual(["1", "2"]);
    const lines = (map.sources.get("layover-routes") as { data: { features: unknown[] } }).data
      .features;
    // Day 1's two pinned stops are joined by a line.
    expect(lines).toHaveLength(1);
  });

  it("every mark is hidden from screen readers", async () => {
    await loaded(marked());
    await waitFor(() => expect(marks("plane")).toHaveLength(1));
    for (const marker of FakeMarker.instances) {
      expect(marker.options.element).toHaveAttribute("aria-hidden", "true");
    }
  });

  it("reduced motion puts the plane at the end of the arc at once", async () => {
    await loaded(marked());
    await waitFor(() => expect(marks("plane")).toHaveLength(1));
    expect(marks("plane")[0]!.position).toEqual([-9.1359, 38.7813]);
  });

  it("the plane flies once: a redraw of the same arc puts it at the end", async () => {
    vi.stubGlobal("matchMedia", () => ({ matches: false }));
    const frames: FrameRequestCallback[] = [];
    vi.stubGlobal("requestAnimationFrame", (callback: FrameRequestCallback) =>
      frames.push(callback),
    );
    vi.stubGlobal("cancelAnimationFrame", () => {});
    const { rerender } = await loaded(marked());
    await waitFor(() => expect(marks("plane")).toHaveLength(1));
    // The first time, it starts at Manchester and a frame is waiting.
    expect(marks("plane")[0]!.position).toEqual([-2.2795, 53.3494]);
    expect(frames.length).toBeGreaterThan(0);
    const waiting = frames.length;
    rerender(<TripMap trip={marked()} padding={{}} />);
    await waitFor(() => expect(marks("plane")[0]!.position).toEqual([-9.1359, 38.7813]));
    expect(frames).toHaveLength(waiting);
  });

  it("puts the captions in a control beside the credit, only for what is drawn", async () => {
    const { map, unmount } = await loaded(marked());
    await waitFor(() => expect(map.controls).toHaveLength(1));
    expect(map.controls[0]!.position).toBe("bottom-right");
    expect(document.querySelector("[data-map-caption]")?.textContent).toBe(
      "Arc is a symbol, not the flight path · Order of stops, not a walking route",
    );
    unmount();
    const { map: plain } = await loaded(lisbon);
    expect(plain.controls).toHaveLength(0);
  });

  it("the banner variant is a fixed map framed on the hotel and Day 1, with the chosen flight arc and no compared places", async () => {
    // Source: schemas/samples/trip/sample-lisbon.json: the hotel (38.71177, -9.12838) and Day 1's
    // two pinned stops (38.71389, -9.13333) and (38.71169, -9.13021).
    render(<TripMap trip={marked()} padding={{}} variant="banner" />);
    const map = await mapOf();
    expect(map.options.interactive).toBe(false);
    expect(map.options.cooperativeGestures).toBeUndefined();
    const [[west, south], [east, north]] = map.options.bounds as [
      [number, number],
      [number, number],
    ];
    // The hotel, Day 1's two stops and the arrival airport (the arc's near end, Lisbon, 38.7813,
    // -9.1359) are inside the fitted box. The Lisbon centre pin and the far end (Manchester, 53.3494,
    // -2.2795) are not asked for: the box stays at city scale (owner's answer, 15 Dec 2026: "Arc,
    // framed on the city"), and the arc enters from its top edge.
    for (const [lon, lat] of [
      [-9.12838, 38.71177],
      [-9.13333, 38.71389],
      [-9.13021, 38.71169],
      [-9.1359, 38.7813],
    ] as const) {
      expect(lon).toBeGreaterThanOrEqual(west);
      expect(lon).toBeLessThanOrEqual(east);
      expect(lat).toBeGreaterThanOrEqual(south);
      expect(lat).toBeLessThanOrEqual(north);
    }
    expect(west).toBeGreaterThan(-9.14);
    expect(east).toBeLessThan(-9.12);
    // City scale: about 8 km from the hotel to the airport, nowhere near Manchester.
    expect(north).toBeLessThan(38.8);
    act(() => map.emit("load"));
    await waitFor(() => expect(marks("stop")).toHaveLength(2));
    // Only the chosen arc is drawn (the compared places' faint arcs are not), and no plane flies.
    const features = (
      map.sources.get("layover-arcs") as { data: { features: { properties: { style: string } }[] } }
    ).data.features;
    expect(features.map((f) => f.properties.style)).toEqual(["solid"]);
    expect(marks("compare")).toHaveLength(0);
    expect(marks("plane")).toHaveLength(0);
    expect(document.querySelector("[data-map-caption]")?.textContent).toBe(
      "Arc is a symbol, not the flight path · Order of stops, not a walking route",
    );
    // The hotel pin carries its name, as the render does (the panel's map leaves its pins bare).
    const hotels = FakeMarker.instances.filter((m) => m.options.element.dataset.pin === "hotel");
    expect(hotels).toHaveLength(1);
    expect(hotels[0]!.options.element.textContent).toBe("Sample Hotel Alfama");
    expect(
      FakeMarker.instances.filter((m) => m.options.element.dataset.pin === "centre"),
    ).toHaveLength(0);
  });

  it("takes the marks down when the trip no longer has them", async () => {
    const { map, rerender } = await loaded(marked());
    await waitFor(() => expect(map.layers.size).toBeGreaterThan(0));
    rerender(<TripMap trip={lisbon} padding={{}} />);
    await waitFor(() => expect(map.layers.size).toBe(0));
    expect(map.sources.size).toBe(0);
    expect(marks("stop")).toHaveLength(0);
    expect(document.querySelector("[data-map-caption]")).toBeNull();
  });

  it("a trip with no marks draws none and adds no control", async () => {
    const { map } = await loaded(lisbon);
    expect(map.layers.size).toBe(0);
    expect(map.controls).toHaveLength(0);
  });

  const flying = async (moving = false) => {
    vi.stubGlobal("matchMedia", () => ({ matches: false }));
    const requests: FrameRequestCallback[] = [];
    const cancel = vi.fn();
    vi.stubGlobal("requestAnimationFrame", (callback: FrameRequestCallback) => {
      requests.push(callback);
      return requests.length;
    });
    vi.stubGlobal("cancelAnimationFrame", cancel);
    vi.spyOn(performance, "now").mockReturnValue(1000);
    const view = render(<TripMap trip={marked()} padding={{}} />);
    const map = await mapOf();
    map.moving = moving;
    act(() => map.emit("load"));
    await waitFor(() => expect(marks("plane")).toHaveLength(1));
    return { ...view, map, requests, cancel };
  };

  it("the plane waits for the camera to stop before it flies", async () => {
    const { map, requests } = await flying(true);
    expect(requests).toHaveLength(0);
    expect(marks("plane")[0]!.position).toEqual([-2.2795, 53.3494]);
    act(() => map.emit("moveend"));
    expect(requests).toHaveLength(1);
  });

  it("the plane is lifted above the point it flies to, so the pin stays visible", async () => {
    await flying();
    expect(marks("plane")[0]!.options).toMatchObject({ offset: [0, -22] });
  });

  it("leaving the page mid-flight cancels the next frame", async () => {
    const { unmount, cancel, requests } = await flying();
    expect(requests).toHaveLength(1);
    unmount();
    expect(cancel).toHaveBeenCalled();
  });

  it("a flight that runs to the end asks for no more frames and rests at the destination", async () => {
    const { requests } = await flying();
    // Four seconds on (the flight lasts 4 s, under WCAG 2.2.2's 5 s).
    act(() => requests[0]!(1000 + 4000));
    expect(requests).toHaveLength(1);
    expect(marks("plane")[0]!.position).toEqual([-9.1359, 38.7813]);
  });

  it("keeps the camera clear of the caption and the credit in the bottom right", async () => {
    const onOverlayHeight = vi.fn();
    render(<TripMap trip={lisbon} padding={{ bottom: 300 }} onOverlayHeight={onOverlayHeight} />);
    const map = await mapOf();
    const controls = document.createElement("div");
    controls.className = "maplibregl-ctrl-bottom-right";
    Object.defineProperty(controls, "offsetHeight", { value: 96 });
    map.getCanvasContainer().parentElement!.appendChild(controls);
    act(() => map.emit("load"));
    await waitFor(() => expect(onOverlayHeight).toHaveBeenCalledWith(96));
    // The sheet's 300 px plus the controls' 96 px.
    await waitFor(() => expect(map.fits.at(-1)?.[1]).toMatchObject({ padding: { bottom: 396 } }));
  });
});

// Step 3 (spec 6b.6): after a yes the map moves to the place, even if the traveller had moved it.
describe("TripMap and the trip's place", () => {
  beforeEach(() => {
    FakeMap.instances = [];
    FakeMarker.instances = [];
    FakeMap.throwOnCreate = false;
  });

  const lisbonPlace = { id: "Q597", kind: "town", position: { lat: 38.708, lon: -9.139 } } as const;
  const empty = { place_widgets: [] } as never;

  it("moves to the place after a yes, though the traveller has dragged the map", async () => {
    const { rerender } = render(<TripMap trip={empty} padding={{}} />);
    const map = await mapOf();
    act(() => map.emit("load"));
    await waitFor(() => expect(map.fits.length).toBeGreaterThan(0));
    act(() => map.emit("dragstart"));
    rerender(<TripMap trip={empty} padding={{}} place={lisbonPlace} />);
    await waitFor(() => expect(map.flights).toHaveLength(1));
    expect(map.flights[0]).toMatchObject({ center: [-9.139, 38.708], zoom: TOWN_ZOOM });
    expect(map.flights[0]).not.toHaveProperty("essential");
  });

  // An island's zoom comes from the free map area, its width and its height (spec 6b.6).
  // Working: MapLibre's tiles are 512 px, so a pixel at zoom z covers
  // 40,075,016.686 m × cos(latitude) / (512 × 2^z). The camera must hold 360 km by 300 km, so a
  // pixel covers the larger of 360,000 m / free width and 300,000 m / free height, and
  // z = log2(40,075,016.686 × cos(latitude) / (512 × metres per pixel)), never closer than 6.5.
  // Sizes: the free map at 390, 768, 1024 and 1440 px wide (390×240, 768×250, 1024×210, 570×840).
  // At 390, 768 and 1024 the height decides: 300,000/240 = 1,250, /250 = 1,200, /210 = 1,428.6 m.
  // At 1440 the width decides (631.6 m), which gives more than 6.5.
  // Source: https://wiki.openstreetmap.org/wiki/Zoom_levels (the formula, for 256 px tiles),
  // src/camera/projected_camera.ts in maplibre/maplibre-gl-js (MapLibre's world is 512 px × 2^z); each
  // island's latitude is its Wikidata position in trip_islands.json.
  const ISLANDS = [
    ["Sicily", 37.5667, 14.2667, [5.633, 5.692, 5.441, 6.5]],
    ["Sardinia", 40.0, 9.0, [5.584, 5.643, 5.391, 6.5]],
    ["Crete", 35.3097, 24.8933, [5.675, 5.734, 5.483, 6.5]],
    ["Tenerife", 28.2686, -16.6056, [5.785, 5.844, 5.593, 6.5]],
  ] as const;
  // The map's box, and what the sheet (below 1280 px) or the panel (from it) covers of it.
  const LAYOUTS = [
    { at: 390, width: 390, height: 640, padding: { bottom: 400 } },
    { at: 768, width: 768, height: 650, padding: { bottom: 400 } },
    { at: 1024, width: 1024, height: 510, padding: { bottom: 300 } },
    { at: 1440, width: 1010, height: 840, padding: { left: 440 } },
  ];
  it.each(
    ISLANDS.flatMap(([name, lat, lon, zooms]) =>
      LAYOUTS.map((layout, index) => ({ name, lat, lon, zoom: zooms[index]!, ...layout })),
    ),
  )("holds the whole of $name at $at px", async ({ lat, lon, zoom, width, height, padding }) => {
    vi.spyOn(HTMLElement.prototype, "clientWidth", "get").mockReturnValue(width);
    vi.spyOn(HTMLElement.prototype, "clientHeight", "get").mockReturnValue(height);
    const island = { id: "island", kind: "island", position: { lat, lon } };
    render(<TripMap trip={empty} padding={padding} place={island} />);
    const map = await mapOf();
    act(() => map.emit("load"));
    await waitFor(() => expect(map.flights.length).toBeGreaterThan(0));
    const flown = map.flights.at(-1) as { center: number[]; zoom: number };
    expect(flown.center).toEqual([lon, lat]);
    expect(flown.zoom).toBeCloseTo(zoom, 2);
    vi.restoreAllMocks();
  });

  // Working: as above, for Sicily. 1010×840 less the panel's 440 is 570×840: 6.5 (the closest).
  // At 640×650 the free map is 200×650: 360,000/200 = 1,800 m a pixel, so
  // log2(40,075,016.686 × cos(37.5667°) / 512 / 1,800) = 5.107.
  it("zooms an island again when the window changes size under the same padding", async () => {
    const width = vi.spyOn(HTMLElement.prototype, "clientWidth", "get").mockReturnValue(1010);
    const height = vi.spyOn(HTMLElement.prototype, "clientHeight", "get").mockReturnValue(840);
    const island = { id: "island", kind: "island", position: { lat: 37.5667, lon: 14.2667 } };
    render(<TripMap trip={empty} padding={{ left: 440 }} place={island} />);
    const map = await mapOf();
    act(() => map.emit("load"));
    await waitFor(() => expect(map.flights.length).toBeGreaterThan(0));
    width.mockReturnValue(640);
    height.mockReturnValue(650);
    act(() => map.emit("resize"));
    await waitFor(() =>
      expect((map.flights.at(-1) as { zoom: number }).zoom).toBeCloseTo(5.107, 2),
    );
    vi.restoreAllMocks();
  });

  // A phone on its side, the sheet at half, leaves a strip of map. 844×240 less 180: 844×60, so
  // 300,000/60 = 5,000 m a pixel and Sicily's zoom is log2(40,075,016.686 × cos(37.5667°) / 512 /
  // 5,000) = 3.633.
  it("zooms out far enough for an island on a phone on its side", async () => {
    vi.spyOn(HTMLElement.prototype, "clientWidth", "get").mockReturnValue(844);
    vi.spyOn(HTMLElement.prototype, "clientHeight", "get").mockReturnValue(240);
    const island = { id: "island", kind: "island", position: { lat: 37.5667, lon: 14.2667 } };
    render(<TripMap trip={empty} padding={{ bottom: 180 }} place={island} />);
    const map = await mapOf();
    act(() => map.emit("load"));
    await waitFor(() => expect(map.flights.length).toBeGreaterThan(0));
    expect((map.flights.at(-1) as { zoom: number }).zoom).toBeCloseTo(3.633, 2);
    vi.restoreAllMocks();
  });

  // The sheet and the caption can cover all of a short window's map. Framing into no room gives
  // MapLibre a camera of NaN, so it waits for a size that leaves some.
  it("does not frame into no room, and frames once the window gives some", async () => {
    const height = vi.spyOn(HTMLElement.prototype, "clientHeight", "get").mockReturnValue(240);
    vi.spyOn(HTMLElement.prototype, "clientWidth", "get").mockReturnValue(844);
    render(<TripMap trip={lisbon} padding={{ bottom: 240 }} />);
    const map = await mapOf();
    act(() => map.emit("load"));
    await waitFor(() => expect(map.paddings.length).toBeGreaterThan(0));
    expect(map.fits).toHaveLength(0);
    expect(map.paddings.at(-1)).toEqual({ top: 0, right: 0, bottom: 0, left: 0 });
    height.mockReturnValue(640);
    act(() => map.emit("resize"));
    await waitFor(() => expect(map.fits.length).toBeGreaterThan(0));
    vi.restoreAllMocks();
  });

  it("keeps the view for a place with no position", async () => {
    const { rerender } = render(<TripMap trip={empty} padding={{}} place={lisbonPlace} />);
    const map = await mapOf();
    act(() => map.emit("load"));
    await waitFor(() => expect(map.flights.length).toBeGreaterThan(0));
    const moves = map.flights.length + map.fits.length;
    rerender(
      <TripMap trip={empty} padding={{}} place={{ id: "Q1", kind: "town", position: null }} />,
    );
    await waitFor(() => expect(map.paddings.length).toBeGreaterThan(0));
    expect(map.flights.length + map.fits.length).toBe(moves);
  });
});
