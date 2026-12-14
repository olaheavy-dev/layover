import { cameraTo } from "./camera";

describe("cameraTo", () => {
  it("never passes essential: true, so reduced motion jumps", () => {
    const flyTo = vi.fn();
    cameraTo(
      { flyTo } as never,
      { center: [-9.139, 38.708], zoom: 12 },
      { padding: { left: 400 } },
    );
    expect(flyTo).toHaveBeenCalledOnce();
    const options = flyTo.mock.calls[0]![0];
    expect(options).not.toHaveProperty("essential");
    expect(options.center).toEqual([-9.139, 38.708]);
    expect(options.padding).toEqual({ top: 0, right: 0, bottom: 0, left: 400 });
  });

  it("fits bounds with the padding, also without essential", () => {
    const fitBounds = vi.fn();
    cameraTo(
      { fitBounds } as never,
      {
        bounds: [
          [-9.2, 38.7],
          [-9.1, 38.8],
        ],
      },
      { padding: { bottom: 300 } },
    );
    const [bounds, options] = fitBounds.mock.calls[0]!;
    expect(bounds).toEqual([
      [-9.2, 38.7],
      [-9.1, 38.8],
    ]);
    expect(options).not.toHaveProperty("essential");
    expect(options.padding.bottom).toBe(300);
  });
});
