import { act, render, screen, waitFor, within } from "@testing-library/react";

import { TimeProvider } from "@/components/widgets/TimeContext";
import { getSampleTrip, SAMPLE_TODAY, type Trip } from "@/lib/samples";

import { SharedDossier } from "./SharedDossier";
import { SharedMasthead } from "./SharedMasthead";

// maplibre-gl draws with WebGL, which jsdom does not have: a small stand-in, as TripMap.test.tsx has.
type Handler = (event?: unknown) => void;
class FakeMap {
  static instances: FakeMap[] = [];
  handlers = new Map<string, Handler[]>();
  canvas = document.createElement("canvas");
  constructor(public options: Record<string, unknown>) {
    FakeMap.instances.push(this);
    (options.container as HTMLElement).appendChild(this.canvas);
  }
  on(name: string, handler: Handler) {
    this.handlers.set(name, [...(this.handlers.get(name) ?? []), handler]);
    return this;
  }
  once(name: string, handler: Handler) {
    return this.on(name, handler);
  }
  off() {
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
  sources = new Map<string, unknown>();
  layers = new Map<string, unknown>();
  addSource(id: string, source: unknown) {
    this.sources.set(id, source);
  }
  addLayer(layer: { id: string }) {
    this.layers.set(layer.id, layer);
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
  addControl(control: { onAdd: () => HTMLElement }) {
    this.getCanvasContainer().appendChild(control.onAdd());
  }
  removeControl(control: { onRemove: () => void }) {
    control.onRemove();
  }
  isMoving() {
    return false;
  }
  setLayoutProperty() {}
  getLayoutProperty() {
    return "visible";
  }
  setPadding() {}
  fitBounds() {}
  flyTo() {}
  remove() {}
}
class FakeMarker {
  constructor(public options: { element: HTMLElement }) {}
  setLngLat() {
    return this;
  }
  setRotation() {
    return this;
  }
  addTo(map: FakeMap) {
    map.getCanvasContainer().appendChild(this.options.element);
    return this;
  }
  remove() {
    this.options.element.remove();
  }
}
vi.mock("maplibre-gl", () => ({ Map: FakeMap, Marker: FakeMarker, setWorkerUrl: vi.fn() }));
vi.mock("maplibre-gl/dist/maplibre-gl.css", () => ({}));

function intro(trip: Trip) {
  return trip.place_widgets.find((widget) => widget.kind === "place_intro")!;
}

async function open(change: (trip: Trip) => Trip = (trip) => trip, withDossier = false) {
  const trip = change(await getSampleTrip());
  const view = render(
    <TimeProvider now={SAMPLE_TODAY} asOf>
      <SharedMasthead trip={trip} />
      {withDossier ? <SharedDossier trip={trip} /> : null}
    </TimeProvider>,
  );
  return { ...view, trip };
}

// Source: schemas/samples/trip/sample-lisbon.json: the Lisbon photo is João Reguengos's, Unsplash
// Licence (docs/assets/README.md); Day 1 has two stops with a position.
describe("SharedMasthead", () => {
  beforeEach(() => {
    FakeMap.instances = [];
  });

  it("the sample's photo shows its credit", async () => {
    await open();
    expect(screen.getByRole("heading", { level: 1, name: "Lisbon, May" })).toBeInTheDocument();
    expect(screen.getByRole("img", { name: /Red roofs of Alfama/ })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "João Reguengos" })).toHaveAttribute(
      "href",
      "https://unsplash.com/@yey_eye",
    );
    expect(screen.getByRole("link", { name: "Unsplash Licence" })).toBeInTheDocument();
  });

  it("a shared trip with no photo shows the title band only", async () => {
    // A real shared trip's photo is always null (owner's answer to N1).
    const { container } = await open((trip) => ({
      ...trip,
      is_sample: false,
      place_widgets: trip.place_widgets.map((widget) =>
        widget.kind === "place_intro" ? { ...widget, photo: null } : widget,
      ),
    }));
    expect(screen.getByRole("heading", { level: 1, name: "Lisbon, May" })).toBeInTheDocument();
    expect(screen.queryByRole("img")).not.toBeInTheDocument();
    expect(container.querySelector("[data-photo-scrim]")).toBeNull();
    expect(screen.queryByText(/^Photo:/)).not.toBeInTheDocument();
  });

  it("a title band with no photo sits at the top of its row, not at the foot of the map's height", async () => {
    await open((trip) => ({ ...trip, is_sample: false }));
    const band = screen.getByRole("heading", { level: 1 }).parentElement!;
    expect(band).toHaveClass("self-start");
    expect(band).not.toHaveClass("justify-end");
  });

  it("a filled introduction with no source labels says Source: Not known, never nothing", async () => {
    await open((trip) => ({
      ...trip,
      place_widgets: trip.place_widgets.map((widget) =>
        widget.kind === "place_intro" ? { ...widget, sources: [] } : widget,
      ),
    }));
    expect(screen.getByText("Portugal’s capital, on the river Tagus.")).toBeInTheDocument();
    expect(screen.getByText("Source: Not known")).toBeInTheDocument();
    expect(screen.queryByText(/Wikivoyage/)).not.toBeInTheDocument();
  });

  it("a real trip never shows the photo, even if its intro carries one", async () => {
    expect(intro(await getSampleTrip())).toBeTruthy();
    await open((trip) => ({ ...trip, is_sample: false }));
    expect(screen.queryByRole("img")).not.toBeInTheDocument();
  });

  it("the banner map shows the route caption and credit", async () => {
    await open();
    await waitFor(() => expect(FakeMap.instances).toHaveLength(1));
    const map = FakeMap.instances[0]!;
    // Not a map to move: the banner is fixed (the camera is fitted to the hotel and Day 1).
    expect(map.options.interactive).toBe(false);
    // Before the map draws, the OpenFreeMap credit is in the page (MapLibre's own takes over after).
    expect(screen.getByRole("link", { name: "OpenStreetMap" })).toBeInTheDocument();
    act(() => map.emit("load"));
    await waitFor(() =>
      expect(document.querySelector("[data-map-caption]")?.textContent).toBe(
        "Arc is a symbol, not the flight path · Order of stops, not a walking route",
      ),
    );
    expect(screen.getByRole("link", { name: "Explore Lisbon" })).toHaveAttribute(
      "href",
      "/explore/lisbon",
    );
  });

  it("keeps the day list when the map fails", async () => {
    await open((trip) => trip, true);
    await waitFor(() => expect(FakeMap.instances).toHaveLength(1));
    act(() => FakeMap.instances[0]!.emit("error", { error: new Error("style blocked") }));
    expect(await screen.findByText("The map could not load.")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "OpenStreetMap" })).toBeInTheDocument();
    expect(screen.getByText("Castelo de São Jorge")).toBeInTheDocument();
    expect(screen.getAllByText(/Sample Hotel Alfama/).length).toBeGreaterThan(0);
  });

  it("names the failed-map list after the shared trip", async () => {
    await open();
    await waitFor(() => expect(FakeMap.instances).toHaveLength(1));
    act(() => FakeMap.instances[0]!.emit("error", { error: new Error("style blocked") }));
    const list = await screen.findByRole("list", { name: "Places in this trip" });
    expect(within(list).getAllByRole("listitem").length).toBeGreaterThan(0);
  });

  it("with no position for the hotel or a stop, draws no map and keeps the title", async () => {
    await open((trip) => ({
      ...trip,
      place_widgets: trip.place_widgets.filter((widget) => widget.kind !== "map"),
      days: trip.days.map((day) =>
        day.kind === "itinerary_day"
          ? { ...day, stops: day.stops?.map((stop) => ({ ...stop, position: null })) }
          : day,
      ) as Trip["days"],
    }));
    expect(FakeMap.instances).toHaveLength(0);
    expect(screen.getByRole("heading", { level: 1, name: "Lisbon, May" })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /Explore Lisbon/ })).toBeInTheDocument();
  });
});
