import { fireEvent, render, screen, within } from "@testing-library/react";

import { Daylight } from "./Daylight";
import { renderRow, sampleOf, sampleStates, TEST_NOW, errorBox } from "./testing";

beforeAll(() => {
  vi.useFakeTimers({ toFake: ["Date"] });
  vi.setSystemTime(TEST_NOW);
});
afterAll(() => vi.useRealTimers());

// Source: schemas/samples/widgets/daylight (Lisbon, 15 May 2027, dates not set, sunrise 06:25:00,
// sunset 20:42:00, 857 minutes).
// Working: 857 minutes = 14 x 60 + 17, so "14 h 17 min".
describe("Daylight", () => {
  it("is tested against every sample state", async () => {
    expect((await sampleStates("daylight")).sort()).toEqual([
      "error",
      "filled",
      "loading",
      "not_known",
    ]);
  });

  it("filled: the day, sunrise, sunset, day length, credit link and source", async () => {
    render(<Daylight widget={await sampleOf("daylight", "filled")} />);
    expect(screen.getByRole("heading", { name: "Daylight" })).toBeInTheDocument();
    expect(screen.getByText(/15 May, the middle of the month/)).toBeInTheDocument();
    const value = (term: string) => {
      const dt = screen.getByText(term, { selector: "dt" });
      return within(dt.parentElement as HTMLElement).getByText((_, el) => el?.tagName === "DD");
    };
    expect(value("Sunrise")).toHaveTextContent("06:25");
    expect(value("Sunset")).toHaveTextContent("20:42");
    expect(value("Day length")).toHaveTextContent("14 h 17 min");
    expect(
      screen.getByRole("link", { name: "Times from astral (Python library)" }),
    ).toHaveAttribute("href", "https://pypi.org/project/astral/3.2/");
    expect(screen.getByText("Cached")).toBeInTheDocument();
  });

  it("says the middle of the month", async () => {
    // Source: schemas/samples/widgets/daylight/filled.json (day 2027-05-15, dates_set false).
    render(<Daylight widget={await sampleOf("daylight", "filled")} />);
    expect(
      screen.getByText("15 May, the middle of the month: your dates are not set yet"),
    ).toBeInTheDocument();
  });

  it("when the dates are set the day shows without the not-set line", async () => {
    const widget = { ...(await sampleOf("daylight", "filled")), dates_set: true };
    render(<Daylight widget={widget} />);
    expect(screen.getByText("15 May")).toBeInTheDocument();
    expect(screen.queryByText(/not set yet/)).not.toBeInTheDocument();
  });

  it("a missing sunset is Not known in its own row, never a made-up time", async () => {
    const widget = { ...(await sampleOf("daylight", "filled")), sunset: null };
    render(<Daylight widget={widget} />);
    const dt = screen.getByText("Sunset", { selector: "dt" });
    expect(within(dt.parentElement as HTMLElement).getByText("Not known")).toBeInTheDocument();
    expect(screen.queryByText("20:42")).not.toBeInTheDocument();
  });

  it("not_known: the missing value in words and no times", async () => {
    const { container } = render(<Daylight widget={await sampleOf("daylight", "not_known")} />);
    expect(screen.getByText("Not known")).toBeInTheDocument();
    expect(
      screen.getByText("sunrise and sunset times for this place and date"),
    ).toBeInTheDocument();
    expect(container.textContent).not.toMatch(/\d{2}:\d{2}/);
  });

  it("loading: a busy status", async () => {
    render(<Daylight widget={await sampleOf("daylight", "loading")} />);
    expect(screen.getByRole("status")).toHaveTextContent("Loading Daylight");
  });

  it("error: what could not be checked, no times", async () => {
    const { container } = render(<Daylight widget={await sampleOf("daylight", "error")} />);
    expect(
      screen.getByText("Layover could not check sunrise and sunset just now. No times are shown."),
    ).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Try again" })).toBeNull();
    expect(within(errorBox()).getByText("Unavailable")).toBeInTheDocument();
    expect(container.textContent).not.toMatch(/\d{2}:\d{2}/);
  });

  it("a non-http credit link stays as plain text, so the source is still named", async () => {
    const sample = await sampleOf("daylight", "filled");
    const [label] = sample.sources;
    const widget = { ...sample, sources: [{ ...label!, source_url: "javascript:alert(1)" }] };
    render(<Daylight widget={widget} />);
    expect(screen.queryByRole("link")).toBeNull();
    expect(screen.getByText(/^Times from /)).toBeInTheDocument();
  });
});

describe("Daylight as a fact row", () => {
  it("row variant keeps the figure and its source label", async () => {
    renderRow(<Daylight variant="row" widget={await sampleOf("daylight", "filled")} />);
    expect(screen.getByRole("heading", { level: 3, name: "Daylight" })).toBeInTheDocument();
    expect(screen.getByText("14 h 17 min")).toBeInTheDocument();
    expect(screen.getByText(/Sunrise 06:25/)).toBeInTheDocument();
    expect(screen.getByText(/Sunset 20:42/)).toBeInTheDocument();
    expect(screen.getByText("Cached")).toBeInTheDocument();
    expect(screen.getByText("astral (Python library)")).toBeInTheDocument();
  });

  it("a missing time says Not known, never a clock time", async () => {
    const widget = {
      ...(await sampleOf("daylight", "filled")),
      sunset: null,
      day_length_minutes: null,
    };
    renderRow(<Daylight variant="row" widget={widget} />);
    expect(screen.getByText("Sunset: Not known")).toBeInTheDocument();
    expect(screen.getByText("Not known")).toBeInTheDocument();
  });

  it("the error row says Unavailable", async () => {
    renderRow(<Daylight variant="row" widget={await sampleOf("daylight", "error")} />);
    expect(screen.getAllByText("Unavailable").length).toBeGreaterThan(0);
  });

  it("the not_known row says Not known", async () => {
    renderRow(<Daylight variant="row" widget={await sampleOf("daylight", "not_known")} />);
    expect(screen.getByText("Not known")).toBeInTheDocument();
    expect(
      screen.getByText("sunrise and sunset times for this place and date"),
    ).toBeInTheDocument();
  });

  it("opens the full card in place, with the credit link", async () => {
    renderRow(<Daylight variant="row" widget={await sampleOf("daylight", "filled")} />);
    fireEvent.click(screen.getByRole("button", { name: "Show details Daylight" }));
    expect(
      screen.getByRole("link", { name: /Times from astral \(Python library\)/ }),
    ).toBeVisible();
  });
});

// Step 3: far north and south the sun does not rise or set on some days (spec 6b). The contract
// sends no times then.
describe("Daylight when the sun stays up or down", () => {
  const polar = async (sun: "always_up" | "always_down") => ({
    ...(await sampleOf("daylight", "filled")),
    place: "Troms\u00f8",
    sun,
    sunrise: null,
    sunset: null,
    day_length_minutes: null,
  });

  it.each([
    ["always_up", "The sun does not set on this day.", "No sunset"],
    ["always_down", "The sun does not rise on this day.", "No sunrise"],
  ] as const)(
    "%s: says so, with no times, no error and no Not known",
    async (sun, line, figure) => {
      const widget = await polar(sun);
      const { unmount } = render(<Daylight widget={widget} />);
      expect(screen.getByText(line)).toBeInTheDocument();
      expect(screen.queryByText("Sunrise")).not.toBeInTheDocument();
      expect(screen.queryByText("Not known")).not.toBeInTheDocument();
      expect(screen.queryByText("Unavailable")).not.toBeInTheDocument();
      unmount();
      renderRow(<Daylight widget={widget} variant="row" />);
      expect(screen.getByText(line)).toBeInTheDocument();
      expect(screen.getByText(figure)).toBeInTheDocument();
      expect(screen.queryByText("Not known")).not.toBeInTheDocument();
    },
  );

  it("says which town an island's times are at", async () => {
    const widget = {
      ...(await sampleOf("daylight", "filled")),
      measured_at: "Santa Cruz de Tenerife",
    };
    const { unmount } = render(<Daylight widget={widget} />);
    expect(screen.getByText("Daylight at Santa Cruz de Tenerife")).toBeInTheDocument();
    unmount();
    renderRow(<Daylight widget={widget} variant="row" />);
    expect(screen.getByText("Daylight at Santa Cruz de Tenerife")).toBeInTheDocument();
  });
});

// A far-north summer: the sunset is after midnight, so it is on the following day.
// Working: 02:55 is minute 175; 175 + 1269 = 1444 = 00:04 the day after; 1269 = 21 h 9 min.
describe("Daylight when the sun sets after midnight", () => {
  const late = async () => ({
    ...(await sampleOf("daylight", "filled")),
    place: "Reykjav\u00edk",
    sunrise: "02:55:00",
    sunset: "00:04:00",
    day_length_minutes: 1269,
  });

  it("the card says the next day", async () => {
    render(<Daylight widget={await late()} />);
    const dt = screen.getByText("Sunset", { selector: "dt" });
    expect(within(dt.parentElement as HTMLElement).getByText("00:04 the next day")).toBeVisible();
  });

  it("the row says the next day", async () => {
    renderRow(<Daylight variant="row" widget={await late()} />);
    expect(screen.getByText("Sunset 00:04 the next day")).toBeInTheDocument();
    expect(screen.getByText("21 h 9 min")).toBeInTheDocument();
  });

  it("a sunset with no sunrise is not guessed to be the next day", async () => {
    const widget = { ...(await late()), sunrise: null, day_length_minutes: null };
    render(<Daylight widget={widget} />);
    expect(screen.queryByText(/next day/)).not.toBeInTheDocument();
  });
});

// Issue #443: a day with one of the two times only. The card says so in the owner's words
// ("No sunset after that", "Already up"), so the other is never read as a time Layover does not know.
describe("Daylight on a day with only a sunrise, or only a sunset", () => {
  const oneTime = async (only: "sunrise" | "sunset") => ({
    ...(await sampleOf("daylight", "filled")),
    sunrise: only === "sunrise" ? "01:01:00" : null,
    sunset: only === "sunset" ? "23:31:00" : null,
    only,
    day_length_minutes: null,
  });

  it.each([
    ["sunrise", "01:01", "No sunset after that", ["Sunrise 01:01", "No sunset after that"]],
    ["sunset", "23:31", "Already up", ["Sunrise: Already up", "Sunset 23:31"]],
  ] as const)("only a %s: the time and the words", async (only, at, words, row) => {
    const widget = await oneTime(only);
    const { unmount } = render(<Daylight widget={widget} />);
    const value = (name: string) =>
      screen.getByText(name, { selector: "dt" }).parentElement as HTMLElement;
    const [has, lacks] = only === "sunrise" ? ["Sunrise", "Sunset"] : ["Sunset", "Sunrise"];
    expect(within(value(has!)).getByText(at)).toBeInTheDocument();
    expect(within(value(lacks!)).getByText(words)).toBeInTheDocument();
    // The day length stays as it was: Layover does not know it.
    expect(within(value("Day length")).getByText("Not known")).toBeInTheDocument();
    unmount();
    renderRow(<Daylight variant="row" widget={widget} />);
    for (const text of row) expect(screen.getByText(text)).toBeInTheDocument();
    expect(screen.queryByText(/: Not known/)).not.toBeInTheDocument();
  });
});

// A day of under a minute: both times show the same, and the day length is 0.
// Working: a rise at 11:57:40 and a set at 11:58:21 both show as 11:58.
describe("Daylight on a day of under a minute", () => {
  it("does not say the sun sets the next day", async () => {
    const widget = {
      ...(await sampleOf("daylight", "filled")),
      sunrise: "11:58:00",
      sunset: "11:58:00",
      day_length_minutes: 0,
    };
    const { unmount } = render(<Daylight widget={widget} />);
    expect(screen.queryByText(/next day/)).not.toBeInTheDocument();
    unmount();
    renderRow(<Daylight variant="row" widget={widget} />);
    expect(screen.getByText("Sunset 11:58")).toBeInTheDocument();
  });
});
