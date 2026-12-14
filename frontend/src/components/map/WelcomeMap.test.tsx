import { act, render, screen, waitFor } from "@testing-library/react";

import {
  HIDDEN_LIBERTY_LAYERS,
  LIBERTY_STYLE_URL,
  MAP_LOAD_TIMEOUT_MS,
  WELCOME_BOUNDS,
  hideLayers,
} from "./mapConfig";
import { WelcomeMap } from "./WelcomeMap";

// maplibre-gl draws with WebGL, which jsdom does not have: a stand-in records how the page uses it.
type Handler = (event?: unknown) => void;
class FakeMap {
  static instances: FakeMap[] = [];
  static throwOnCreate = false;
  handlers = new Map<string, Handler[]>();
  canvas = document.createElement("canvas");
  removed = false;
  layers = new Set<string>();
  hidden: string[] = [];
  constructor(public options: Record<string, unknown>) {
    if (FakeMap.throwOnCreate) throw new Error("WebGL is not supported");
    order.push("map");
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
  emit(name: string, event?: unknown) {
    for (const handler of this.handlers.get(name) ?? []) handler(event);
  }
  getCanvas() {
    return this.canvas;
  }
  getCanvasContainer() {
    return this.options.container as HTMLElement;
  }
  getLayer(id: string) {
    return this.layers.has(id) ? { id } : undefined;
  }
  setLayoutProperty(id: string, name: string, value: string) {
    if (name === "visibility" && value === "none") this.hidden.push(id);
  }
  getLayoutProperty(id: string, name: string) {
    return name === "visibility" && this.hidden.includes(id) ? "none" : "visible";
  }
  remove() {
    this.removed = true;
  }
}
const order: string[] = [];
const setWorkerUrl = vi.fn(() => order.push("worker"));
vi.mock("maplibre-gl", () => ({ Map: FakeMap, setWorkerUrl }));
vi.mock("maplibre-gl/dist/maplibre-gl.css", () => ({}));

async function mapOf() {
  await waitFor(() => expect(FakeMap.instances.length).toBeGreaterThan(0));
  return FakeMap.instances.at(-1)!;
}

describe("WelcomeMap", () => {
  beforeEach(() => {
    FakeMap.instances = [];
    FakeMap.throwOnCreate = false;
    order.length = 0;
    setWorkerUrl.mockClear();
  });
  afterEach(() => vi.useRealTimers());

  it("creates a map on the Liberty style fitted to the welcome bounds", async () => {
    render(<WelcomeMap variant="frame" />);
    const map = await mapOf();
    expect(map.options.style).toBe(LIBERTY_STYLE_URL);
    expect(LIBERTY_STYLE_URL).toBe("https://tiles.openfreemap.org/styles/liberty");
    expect(map.options.bounds).toEqual(WELCOME_BOUNDS);
    expect(map.options.attributionControl).toEqual({ compact: false });
  });

  it("is fixed below 1280 px", async () => {
    render(<WelcomeMap variant="preview" />);
    const map = await mapOf();
    expect(map.options.interactive).toBe(false);
  });

  it("can be dragged and zoomed from 1280 px", async () => {
    render(<WelcomeMap variant="frame" />);
    const map = await mapOf();
    expect(map.options.interactive).toBe(true);
    expect(map.options.cooperativeGestures).toBe(true);
    expect(map.options.keyboard).toBe(true);
    expect(map.canvas).toHaveAttribute("aria-label", "Map of the UK and Europe");
  });

  it("sets the worker URL before the first map", async () => {
    render(<WelcomeMap variant="frame" />);
    await mapOf();
    expect(setWorkerUrl).toHaveBeenCalledTimes(1);
    expect(order).toEqual(["worker", "map"]);
  });

  it("the fixed map below 1280 px is aria-hidden", async () => {
    const { container } = render(<WelcomeMap variant="preview" />);
    await mapOf();
    expect(container.querySelector('[aria-hidden="true"]')).toContainElement(
      container.querySelector("canvas"),
    );
  });

  it("the interactive map from 1280 px has no aria-hidden ancestor and a named, focusable canvas", async () => {
    render(<WelcomeMap variant="frame" />);
    const map = await mapOf();
    expect(map.canvas.closest('[aria-hidden="true"]')).toBeNull();
    // MapLibre makes the canvas of an interactive map focusable itself; the stand-in does not, so
    // this checks that the page does not take focus away (no tabindex="-1").
    expect(map.canvas).not.toHaveAttribute("tabindex", "-1");
  });

  it("hides the four Liberty layers the owner chose", async () => {
    expect(HIDDEN_LIBERTY_LAYERS).toEqual(["poi_r1", "poi_r7", "poi_r20", "building-3d"]);
    render(<WelcomeMap variant="frame" />);
    const map = await mapOf();
    for (const id of HIDDEN_LIBERTY_LAYERS) map.layers.add(id);
    act(() => map.emit("load"));
    expect(map.hidden).toEqual([...HIDDEN_LIBERTY_LAYERS]);
    // The page records what the map really hides, read back from it.
    expect(map.options.container).toHaveAttribute(
      "data-hidden-layers",
      HIDDEN_LIBERTY_LAYERS.join(" "),
    );
  });

  it("skips a layer the style no longer has", () => {
    const map = new FakeMap({ container: document.createElement("div") });
    map.layers.add("poi_r7");
    hideLayers(map as never, ["poi_r1", "poi_r7"]);
    expect(map.hidden).toEqual(["poi_r7"]);
  });

  it("shows the static credit when the style fails", async () => {
    render(<WelcomeMap variant="frame" />);
    const map = await mapOf();
    act(() => map.emit("error", { error: new Error("style blocked") }));
    expect(await screen.findByText("The map could not load.")).toBeVisible();
    expect(screen.getByRole("link", { name: "OpenFreeMap" })).toHaveAttribute(
      "href",
      "https://openfreemap.org",
    );
    expect(map.removed).toBe(true);
  });

  it("keeps one status region from the start, empty until the map fails", async () => {
    render(<WelcomeMap variant="frame" />);
    const map = await mapOf();
    const region = screen.getByRole("status");
    expect(region).toBeEmptyDOMElement();
    act(() => map.emit("error", { error: new Error("blocked") }));
    expect(screen.getByRole("status")).toBe(region);
    expect(region).toHaveTextContent("The map could not load.");
  });

  it("ignores a tile error once the map has loaded", async () => {
    render(<WelcomeMap variant="frame" />);
    const map = await mapOf();
    act(() => map.emit("load"));
    act(() => map.emit("error", { error: new Error("one tile failed") }));
    expect(screen.queryByText("The map could not load.")).not.toBeInTheDocument();
    expect(map.removed).toBe(false);
  });

  it("gives up after 10 s", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    render(<WelcomeMap variant="frame" />);
    await mapOf();
    expect(MAP_LOAD_TIMEOUT_MS).toBe(10_000);
    // The clock started a few ms before this line, so stop well short of the limit first.
    act(() => void vi.advanceTimersByTime(MAP_LOAD_TIMEOUT_MS - 1000));
    expect(screen.queryByText("The map could not load.")).not.toBeInTheDocument();
    act(() => void vi.advanceTimersByTime(1000));
    expect(screen.getByText("The map could not load.")).toBeInTheDocument();
  });

  it("shows the static credit when WebGL is missing", async () => {
    FakeMap.throwOnCreate = true;
    render(<WelcomeMap variant="frame" />);
    expect(await screen.findByText("The map could not load.")).toBeVisible();
    expect(screen.getByRole("link", { name: "OpenStreetMap" })).toBeVisible();
  });

  it("treats a lost WebGL context as a failure", async () => {
    render(<WelcomeMap variant="frame" />);
    const map = await mapOf();
    act(() => void map.canvas.dispatchEvent(new Event("webglcontextlost")));
    expect(await screen.findByText("The map could not load.")).toBeVisible();
  });

  it("removes the map when unmounted", async () => {
    const { unmount } = render(<WelcomeMap variant="frame" />);
    const map = await mapOf();
    unmount();
    expect(map.removed).toBe(true);
  });

  it("shows the static credit until the map has loaded, then leaves the credit to MapLibre", async () => {
    render(<WelcomeMap variant="frame" />);
    const map = await mapOf();
    expect(screen.getByRole("link", { name: "OpenMapTiles" })).toBeInTheDocument();
    act(() => map.emit("load"));
    expect(screen.queryByRole("link", { name: "OpenMapTiles" })).not.toBeInTheDocument();
  });
});
