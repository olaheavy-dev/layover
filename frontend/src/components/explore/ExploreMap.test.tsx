import { render, waitFor } from "@testing-library/react";
import { vi } from "vitest";

import type { Pin } from "@/components/map/pins";

import { ExploreMap, pinElement } from "./ExploreMap";

// The map core needs WebGL: this stand-in hands the page a fake map as soon as it draws.
const fake = vi.hoisted(() => ({
  fits: [] as unknown[],
  flights: [] as unknown[],
  markers: [] as { element: HTMLElement; lngLat?: number[]; removed: boolean }[],
  status: "ready" as "ready" | "failed",
}));
vi.mock("@/components/map/BaseMap", () => ({
  BaseMap: ({
    onReady,
    onStatus,
  }: {
    onReady?: (map: unknown) => void;
    onStatus?: (status: string) => void;
  }) => {
    queueMicrotask(() => {
      if (fake.status === "failed") return onStatus?.("failed");
      onReady?.({
        fitBounds: (...a: unknown[]) => fake.fits.push(a),
        flyTo: (o: unknown) => fake.flights.push(o),
        zoomIn: () => {},
        zoomOut: () => {},
      });
    });
    return <div data-testid="base-map" />;
  },
}));
vi.mock("maplibre-gl", () => ({
  Marker: class {
    record: { element: HTMLElement; lngLat?: number[]; removed: boolean };
    constructor(options: { element: HTMLElement }) {
      this.record = { element: options.element, removed: false };
      fake.markers.push(this.record);
    }
    setLngLat(point: number[]) {
      this.record.lngLat = point;
      return this;
    }
    addTo() {
      return this;
    }
    remove() {
      this.record.removed = true;
    }
  },
}));

const PINS: Pin[] = [
  { id: "dining:a", kind: "dining", name: "Sample Taberna", lat: 38.7, lon: -9.1 },
  { id: "sight:b", kind: "sight", name: "Sample Castle", lat: 38.71, lon: -9.13 },
];

beforeEach(() => {
  fake.fits.length = 0;
  fake.flights.length = 0;
  fake.markers.length = 0;
  fake.status = "ready";
});

describe("ExploreMap", () => {
  it("draws a hidden marker for each pin at its own position, and frames them", async () => {
    render(
      <ExploreMap pins={PINS} selectedId={null} onSelect={() => {}} center={null} padding={{}} />,
    );
    await waitFor(() => expect(fake.markers).toHaveLength(2));
    expect(fake.markers[0]?.lngLat).toEqual([-9.1, 38.7]);
    expect(fake.markers.every((m) => m.element.getAttribute("aria-hidden") === "true")).toBe(true);
    await waitFor(() => expect(fake.fits).toHaveLength(1));
  });

  it("looks at the place when there are no pins, and at Europe when it has no position", async () => {
    const { unmount } = render(
      <ExploreMap
        pins={[]}
        selectedId={null}
        onSelect={() => {}}
        center={{ lat: 1, lon: 2 }}
        padding={{}}
      />,
    );
    await waitFor(() => expect(fake.flights).toHaveLength(1));
    expect(fake.flights[0]).toMatchObject({ center: [2, 1] });
    unmount();
    fake.fits.length = 0;
    render(
      <ExploreMap pins={[]} selectedId={null} onSelect={() => {}} center={null} padding={{}} />,
    );
    await waitFor(() => expect(fake.fits).toHaveLength(1));
    expect(fake.markers).toHaveLength(0);
  });

  it("has 44 px zoom buttons", () => {
    const { getByRole } = render(
      <ExploreMap pins={[]} selectedId={null} onSelect={() => {}} center={null} padding={{}} />,
    );
    expect(getByRole("button", { name: "Zoom in" }).className).toMatch(/size-11/);
    expect(getByRole("button", { name: "Zoom out" }).className).toMatch(/size-11/);
  });
});

describe("the zoom buttons", () => {
  it("are left out when the page asks, so they never sit over the credit", () => {
    const { queryByRole } = render(
      <ExploreMap
        pins={[]}
        selectedId={null}
        onSelect={() => {}}
        center={null}
        padding={{}}
        zoomControls={false}
      />,
    );
    expect(queryByRole("button", { name: "Zoom in" })).not.toBeInTheDocument();
    expect(queryByRole("button", { name: "Zoom out" })).not.toBeInTheDocument();
  });

  it("are left out when the map has failed, as they would do nothing", async () => {
    fake.status = "failed";
    const { queryByRole } = render(
      <ExploreMap pins={[]} selectedId={null} onSelect={() => {}} center={null} padding={{}} />,
    );
    await waitFor(() => expect(queryByRole("button", { name: "Zoom in" })).not.toBeInTheDocument());
  });
});

describe("pinElement", () => {
  it("draws the selected pin larger, with its name, so the ring never stands alone", () => {
    const plain = pinElement(PINS[0] as Pin, false, () => {});
    const chosen = pinElement(PINS[0] as Pin, true, () => {});
    expect(plain.textContent).toBe("");
    expect(chosen.textContent).toBe("Sample Taberna");
    expect(chosen.dataset.selected).toBe("true");
    expect((chosen.firstChild as HTMLElement).className).toMatch(/size-6/);
    // The ring is Tailwind's own 4 px ring in the highlight colour, not a typed width.
    expect((chosen.firstChild as HTMLElement).className).toMatch(/ring-4/);
    expect((chosen.firstChild as HTMLElement).style.boxShadow).toBe("");
    expect((plain.firstChild as HTMLElement).className).toMatch(/size-4/);
  });

  it("selects its card when clicked", () => {
    const onSelect = vi.fn();
    pinElement(PINS[1] as Pin, false, onSelect).click();
    expect(onSelect).toHaveBeenCalledWith("sight:b");
  });
});
