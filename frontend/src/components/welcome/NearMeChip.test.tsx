import { createRef } from "react";
import { act, fireEvent, render, screen, waitFor } from "@testing-library/react";

import { Composer, type InsertWord } from "./Composer";
import { NearMeChip } from "./NearMeChip";

vi.mock("@/lib/nearMe/towns.json", () => ({
  default: {
    box: [49.0, -11.0, 61.5, 2.5],
    towns: [
      ["Edinburgh", 55.9533, -3.1883, 1],
      ["Calais", 50.9475, 1.8556, 0],
    ],
  },
}));

function fakeGeolocation() {
  const requests: { ok: PositionCallback; fail: PositionErrorCallback }[] = [];
  const getCurrentPosition = vi.fn((ok: PositionCallback, fail: PositionErrorCallback) => {
    requests.push({ ok, fail });
  });
  Object.defineProperty(navigator, "geolocation", {
    value: { getCurrentPosition },
    configurable: true,
  });
  const request = (index: number) => {
    const found = requests[index];
    if (!found) throw new Error(`no location request number ${index}`);
    return found;
  };
  return { request, getCurrentPosition };
}

const position = (latitude: number, longitude: number) =>
  ({ coords: { latitude, longitude } }) as GeolocationPosition;

// The chip in the composer's footer, as the welcome page draws it.
function renderBox(busy = false) {
  const insertWord = createRef<InsertWord>();
  render(
    <Composer
      onSend={vi.fn()}
      busy={busy}
      insertRef={insertWord}
      footer={<NearMeChip onTown={(town) => insertWord.current?.(town) ?? false} disabled={busy} />}
    />,
  );
}
const box = () => screen.getByLabelText("Message to Layover") as HTMLTextAreaElement;
const tap = async () => {
  await act(async () => {
    fireEvent.click(screen.getByRole("button", { name: "Near me" }));
  });
};

afterEach(() => {
  Reflect.deleteProperty(navigator, "geolocation");
  vi.unstubAllGlobals();
});

describe("NearMeChip", () => {
  it("does not ask for the location until tapped", () => {
    const geo = fakeGeolocation();
    renderBox();
    expect(geo.getCurrentPosition).not.toHaveBeenCalled();
    expect(screen.getByRole("status")).toBeEmptyDOMElement();
    // Hidden only visually while empty, never with display: none, so its first line is announced.
    expect(screen.getByRole("status")).toHaveClass("empty:sr-only");
    expect(screen.getByRole("status")).not.toHaveClass("empty:hidden");
  });

  it("has a 44 px chip and a helper that links to the privacy page", () => {
    fakeGeolocation();
    renderBox();
    expect(screen.getByRole("button", { name: "Near me" })).toHaveClass("min-h-11");
    expect(screen.getByRole("link", { name: "Nearest town only, on tap" })).toHaveAttribute(
      "href",
      "/privacy#near-me",
    );
  });

  it("puts only the town name in the composer", async () => {
    const geo = fakeGeolocation();
    renderBox();
    fireEvent.change(box(), { target: { value: "Weekend from" } });
    box().setSelectionRange(12, 12);
    await tap();
    expect(screen.getByRole("status")).toHaveTextContent("Finding the nearest town…");
    await act(async () => geo.request(0).ok(position(55.95, -3.19)));
    await waitFor(() => expect(box()).toHaveValue("Weekend from Edinburgh"));
    expect(box().value).not.toMatch(/\d/); // no coordinate reaches the box
    expect(screen.getByRole("status")).toHaveTextContent(
      "Added Edinburgh, the nearest town on Layover's list.",
    );
    expect(box()).toHaveFocus();
    expect(box().selectionStart).toBe("Weekend from Edinburgh".length);
  });

  it("is disabled while Layover answers", () => {
    fakeGeolocation();
    renderBox(true);
    expect(screen.getByRole("button", { name: "Near me" })).toBeDisabled();
  });

  it("asks once while a request is open", async () => {
    const geo = fakeGeolocation();
    renderBox();
    await tap();
    await tap();
    expect(geo.getCurrentPosition).toHaveBeenCalledTimes(1);
  });

  it.each([
    ["denied", 1, "Location is turned off for Layover. You can type a town instead."],
    ["unavailable", 2, "Your device could not find where you are. You can type a town instead."],
    ["timeout", 3, "Finding where you are took too long. Try again, or type a town."],
  ])("announces %s with its line and the privacy link", async (_name, code, line) => {
    const geo = fakeGeolocation();
    renderBox();
    await tap();
    await act(async () => geo.request(0).fail({ code, message: "x" } as GeolocationPositionError));
    expect(screen.getByRole("status")).toHaveTextContent(line);
    expect(screen.getByRole("link", { name: "How Near me works" })).toHaveAttribute(
      "href",
      "/privacy#near-me",
    );
    expect(box()).toHaveValue("");
  });

  it.each([
    [
      "none",
      57.0,
      -4.0,
      "There is no town on Layover's list near you. You can type a place instead.",
    ],
    ["abroad", 50.95, 1.86, "Near me works only in the UK for now. You can type a place instead."],
  ])("announces %s with its line and the privacy link", async (_name, lat, lon, line) => {
    const geo = fakeGeolocation();
    renderBox();
    await tap();
    await act(async () => geo.request(0).ok(position(lat, lon)));
    await waitFor(() => expect(screen.getByRole("status")).toHaveTextContent(line));
    expect(screen.getByRole("link", { name: "How Near me works" })).toBeInTheDocument();
    expect(box()).toHaveValue("");
  });

  it("announces a browser with no location support", async () => {
    renderBox();
    await tap();
    expect(screen.getByRole("status")).toHaveTextContent(
      "This browser cannot share a location. You can type a town instead.",
    );
    expect(screen.getByRole("link", { name: "How Near me works" })).toBeInTheDocument();
  });

  it("says so when there is no room for the town, and does not claim it was added", async () => {
    const geo = fakeGeolocation();
    renderBox();
    fireEvent.change(box(), { target: { value: "a".repeat(4000) } });
    await tap();
    await act(async () => geo.request(0).ok(position(55.95, -3.19)));
    await waitFor(() =>
      expect(screen.getByRole("status")).toHaveTextContent(
        "There is no room in your message for a town. Remove some text and try again.",
      ),
    );
    expect(box()).toHaveValue("a".repeat(4000));
  });

  it("makes no network request while resolving", async () => {
    const fetchSpy = vi.fn();
    vi.stubGlobal("fetch", fetchSpy);
    const geo = fakeGeolocation();
    renderBox();
    await tap();
    await act(async () => geo.request(0).ok(position(55.95, -3.19)));
    await waitFor(() => expect(box()).toHaveValue("Edinburgh"));
    expect(fetchSpy).not.toHaveBeenCalled();
  });
  it("drops the result when a message is sent while the position is pending", async () => {
    const geo = fakeGeolocation();
    const insertWord = createRef<InsertWord>();
    const chip = (busy: boolean) => (
      <Composer
        onSend={vi.fn()}
        busy={busy}
        insertRef={insertWord}
        footer={
          <NearMeChip onTown={(town) => insertWord.current?.(town) ?? false} disabled={busy} />
        }
      />
    );
    const { rerender } = render(chip(false));
    await tap();
    rerender(chip(true)); // a message was sent: Layover is answering
    await act(async () => geo.request(0).ok(position(55.95, -3.19)));
    rerender(chip(false));
    await waitFor(() => expect(screen.getByRole("status")).toBeEmptyDOMElement());
    expect(box()).toHaveValue("");
  });

  it("is a filled pill with no border, at least 44 px high", () => {
    fakeGeolocation();
    renderBox();
    const button = screen.getByRole("button", { name: "Near me" });
    expect(button).toHaveClass("bg-bg-tertiary", "min-h-11");
    expect(button).not.toHaveClass("border");
  });
});
