import { render, screen } from "@testing-library/react";

import type { components } from "@/lib/api/schema";

import { cachedAges } from "./testing";
import { cachedAge, SourceLabel } from "./SourceLabel";
import { TimeProvider } from "./TimeContext";

type Label = components["schemas"]["SourceLabel"];

// A fixed "now" passed as a prop, so no test depends on the clock.
const NOW = new Date("2026-11-18T09:00:00Z");

describe("SourceLabel", () => {
  it("adds the as-of date, from a full ISO timestamp, to a live label", () => {
    // Working: NOW is 2026-11-18T09:00:00Z, so the date part is 18 Nov 2026 (UTC).
    render(
      <TimeProvider now={NOW} asOf>
        <SourceLabel
          label={{ status: "live", source: "Frankfurter", date_kind: "released" as const }}
        />
      </TimeProvider>,
    );
    expect(screen.getByText("Live")).toHaveAccessibleDescription("as of 18 Nov 2026");
  });

  it("shows the age of a cached label", () => {
    // Working: 18 Nov 2026 09:00 minus 15 Nov 2026 09:00 = 3 whole days.
    // Source: schemas/samples/README.md ("3 days old" is a captured_at of 15 Nov 2026 at 09:00 UTC).
    const label: Label = {
      status: "cached",
      source: "Travelpayouts",
      date_kind: "released" as const,
      captured_at: "2026-11-15T09:00:00Z",
    };
    render(<SourceLabel label={label} now={NOW} />);
    expect(cachedAges(screen)).toEqual(["3 days old"]);
  });

  it("keeps the source name beside the status (its words wrap in place) and the icon its size", () => {
    const label: Label = {
      status: "cached",
      source: "Travelpayouts",
      date_kind: "released" as const,
      captured_at: "2026-11-15T09:00:00Z",
    };
    const { container } = render(<SourceLabel label={label} now={NOW} />);
    // 3b: the source name no longer drops under the status; each part's words wrap in place, so
    // the dot stays on the first line (see the next test).
    expect(container.firstElementChild).not.toHaveClass("flex-wrap");
    expect(container.querySelector("svg")).toHaveClass("shrink-0");
  });

  it("aligns the dot to the first line", () => {
    const label: Label = {
      status: "cached",
      source: "Travelpayouts",
      date_kind: "released" as const,
      captured_at: "2026-11-15T09:00:00Z",
    };
    const { container } = render(<SourceLabel label={label} now={NOW} />);
    expect(container.firstElementChild).toHaveClass("items-start", "flex-nowrap");
    expect(container.querySelector("svg")?.parentElement).toHaveClass("items-start");
  });

  // The boxes' top padding is what puts the two first lines level; the pixels are checked in the
  // browser (e2e/wave-1-screens.spec.ts). 24 px box: 4 px above a 16 px line. 44 px box: 14 px.
  const LINKED: Label = {
    status: "cached",
    source: "Wikidata",
    source_url: "https://www.wikidata.org/",
    date_kind: "downloaded" as const,
    data_date: "2026-12-13",
  };
  const statusBox = (container: HTMLElement) => container.firstElementChild!.firstElementChild;

  it("starts an unlinked source name where the status word starts, touch or not", () => {
    for (const touch of [false, true]) {
      const { container, unmount } = render(
        <SourceLabel label={{ ...LINKED, source_url: null }} now={NOW} touch={touch} />,
      );
      expect(screen.getByText("Wikidata")).toHaveClass("py-1");
      expect(statusBox(container)).toHaveClass("py-1");
      unmount();
    }
  });

  it("starts a linked source name where the status word starts", () => {
    const { container } = render(<SourceLabel label={LINKED} now={NOW} />);
    expect(screen.getByRole("link", { name: "Wikidata" })).toHaveClass("items-start", "py-1");
    expect(statusBox(container)).toHaveClass("py-1");
  });

  it("in a touch row, keeps the 44 px link and pads the status to its first line", () => {
    const { container } = render(<SourceLabel label={LINKED} now={NOW} touch />);
    const link = screen.getByRole("link", { name: "Wikidata" });
    expect(link).toHaveClass("min-h-11", "items-start", "py-3.5");
    expect(container.firstElementChild).toHaveClass("items-start");
    expect(statusBox(container)).toHaveClass("py-3.5");
  });

  it("in a tight row, pulls the link up and leaves the status where it is", () => {
    const { container } = render(<SourceLabel label={LINKED} now={NOW} touch tight />);
    // Working: 14 px of padding less the 10 px the box is pulled up is the status's 4 px.
    expect(screen.getByRole("link", { name: "Wikidata" })).toHaveClass("py-3.5", "-my-2.5");
    expect(statusBox(container)).toHaveClass("py-1");
  });

  it("shows a cached data_date given as a full timestamp the same as a plain date", () => {
    // Working: both forms name 18 Nov 2026 (UTC); the time of day is dropped.
    const plain: Label = {
      status: "cached",
      source: "S",
      date_kind: "released" as const,
      data_date: "2026-11-18",
    };
    const full: Label = {
      status: "cached",
      source: "S",
      date_kind: "released" as const,
      data_date: "2026-11-18T09:30:00Z",
    };
    const first = render(<SourceLabel label={plain} now={NOW} />);
    const plainText = first.container.textContent;
    first.unmount();
    const second = render(<SourceLabel label={full} now={NOW} />);
    expect(second.container.textContent).toBe(plainText);
    expect(cachedAges(screen)).toEqual(["data released 18 Nov 2026"]);
  });

  it("a downloaded file says downloaded", () => {
    // Working: a label with date_kind "downloaded" and data_date 9 Dec 2026 is a file Layover
    // downloaded that day, so it reads "downloaded 9 Dec 2026", never "released".
    const label: Label = {
      status: "cached",
      source: "Wikidata",
      data_date: "2026-12-09",
      date_kind: "downloaded",
    };
    render(<SourceLabel label={label} now={NOW} />);
    expect(cachedAges(screen)).toEqual(["downloaded 9 Dec 2026"]);
  });

  it("a publisher's date still says released", () => {
    const label: Label = {
      status: "cached",
      source: "Frankfurter",
      data_date: "2026-11-18",
      date_kind: "released",
    };
    render(<SourceLabel label={label} now={NOW} />);
    expect(cachedAges(screen)).toEqual(["data released 18 Nov 2026"]);
  });

  it("says 1 day old, not 1 days old", () => {
    const label: Label = {
      status: "cached",
      source: "S",
      date_kind: "released" as const,
      captured_at: "2026-11-17T09:00:00Z",
    };
    render(<SourceLabel label={label} now={NOW} />);
    expect(cachedAges(screen)).toEqual(["1 day old"]);
  });

  it("shows the release date when a cached label has only a data date", () => {
    const label: Label = {
      status: "cached",
      source: "Foursquare",
      date_kind: "released" as const,
      data_date: "2026-11-04",
    };
    render(<SourceLabel label={label} now={NOW} />);
    expect(cachedAges(screen)).toEqual(["data released 4 Nov 2026"]);
  });

  it("a saved label without date_kind still says released", () => {
    // An older saved trip has no date_kind: it reads as before (#263).
    const label = { status: "cached", source: "S", data_date: "2026-11-04" } as unknown as Label;
    render(<SourceLabel label={label} now={NOW} />);
    expect(cachedAges(screen)).toEqual(["data released 4 Nov 2026"]);
  });

  it("never invents an age when a cached label has neither", () => {
    render(
      <SourceLabel
        label={{ status: "cached", source: "S", date_kind: "released" as const }}
        now={NOW}
      />,
    );
    expect(cachedAges(screen)).toEqual(["age not known"]);
  });

  it.each([
    ["live", "Live"],
    ["fallback", "Fallback"],
    ["unavailable", "Unavailable"],
  ] as const)("shows %s as the word %s", (status, word) => {
    render(
      <SourceLabel
        label={{ status, source: "Frankfurter", date_kind: "released" as const }}
        now={NOW}
      />,
    );
    expect(screen.getByText(word)).toBeInTheDocument();
    expect(screen.getByText("Frankfurter")).toBeInTheDocument();
  });

  it("shows the Web search label with its retrieval date, never Live or Cached", () => {
    // Decision 0017. Working: captured_at 2026-11-18T09:00:00Z is 18 Nov 2026 (UTC).
    const label: Label = {
      status: "web_search",
      source: "Tavily web search",
      date_kind: "released" as const,
      captured_at: "2026-11-18T09:00:00Z",
    };
    const { container } = render(
      <TimeProvider now={NOW} asOf>
        <SourceLabel label={label} />
      </TimeProvider>,
    );
    expect(
      screen.getByText("From a web search, not checked by Layover, retrieved 18 Nov 2026"),
    ).toBeInTheDocument();
    expect(screen.getByText("Tavily web search")).toBeInTheDocument();
    expect(container.textContent).not.toMatch(/Live|Cached|as of/);
  });

  it("never invents a retrieval date for a Web search label without one", () => {
    const label: Label = {
      status: "web_search",
      source: "Tavily web search",
      date_kind: "released" as const,
      captured_at: "bad",
    };
    render(<SourceLabel label={label} now={NOW} />);
    expect(screen.getByText("From a web search, not checked by Layover")).toBeInTheDocument();
  });

  it("never prints NaN or throws for an unparseable captured_at or data_date", () => {
    const bad: Label = {
      status: "cached",
      source: "S",
      date_kind: "released" as const,
      captured_at: "bad",
      data_date: "bad",
    };
    expect(() => render(<SourceLabel label={bad} now={NOW} />)).not.toThrow();
    expect(cachedAges(screen)).toEqual(["age not known"]);
  });

  it("falls back to a valid data_date when captured_at is unparseable", () => {
    const label: Label = {
      status: "cached",
      source: "S",
      date_kind: "released" as const,
      captured_at: "bad",
      data_date: "2026-11-04",
    };
    render(<SourceLabel label={label} now={NOW} />);
    expect(cachedAges(screen)).toEqual(["data released 4 Nov 2026"]);
  });

  it("does not claim freshness for a captured_at in the future", () => {
    const label: Label = {
      status: "cached",
      source: "S",
      date_kind: "released" as const,
      captured_at: "2026-11-19T09:00:00Z",
    };
    render(<SourceLabel label={label} now={NOW} />);
    expect(cachedAges(screen)).toEqual(["age not known"]);
  });

  it("small clock skew: a captured_at 2 minutes ahead counts as age 0", () => {
    // Working: 2 minutes ahead is inside the 5 minute allowance, so the age is 0 whole days.
    const label: Label = {
      status: "cached",
      source: "S",
      date_kind: "released" as const,
      captured_at: "2026-11-18T09:02:00Z",
    };
    render(<SourceLabel label={label} now={NOW} />);
    expect(cachedAges(screen)).toEqual(["less than a day old"]);
  });

  it("large clock skew: a captured_at 2 hours ahead says age not known", () => {
    // Working: 2 hours = 120 minutes, past the 5 minute allowance.
    const label: Label = {
      status: "cached",
      source: "S",
      date_kind: "released" as const,
      captured_at: "2026-11-18T11:00:00Z",
    };
    render(<SourceLabel label={label} now={NOW} />);
    expect(cachedAges(screen)).toEqual(["age not known"]);
  });

  it("links the source name", () => {
    const label: Label = {
      status: "cached",
      source: "Wikidata",
      date_kind: "downloaded" as const,
      source_url: "https://www.wikidata.org/wiki/Property:P38",
      data_date: "2026-12-09",
    };
    render(<SourceLabel label={label} now={NOW} />);
    const link = screen.getByRole("link", { name: "Wikidata" });
    expect(link).toHaveAttribute("href", "https://www.wikidata.org/wiki/Property:P38");
    expect(link).toHaveAttribute("rel", "noopener noreferrer");
  });

  it("no link for a non-http address", () => {
    const label = {
      status: "live",
      source: "Frankfurter",
      source_url: "javascript:alert(1)",
    } as Label;
    render(<SourceLabel label={label} now={NOW} />);
    expect(screen.queryByRole("link")).not.toBeInTheDocument();
    expect(screen.getByText("Frankfurter")).toBeInTheDocument();
  });

  it("no source_url, no link", () => {
    render(
      <SourceLabel
        label={{ status: "live", source: "Frankfurter", date_kind: "released" as const }}
        now={NOW}
      />,
    );
    expect(screen.queryByRole("link")).not.toBeInTheDocument();
  });
});

// cachedAge (decision 0025): the age phrase that sits in the tooltip, without the word "Cached".
// Rounding rule: whole days, rounded down (Math.floor), as the old inline text did (decision 0011
// rule 2, "with its age"). Every case is worked by hand from the fixed NOW, 18 Nov 2026 09:00 UTC.
describe("cachedAge", () => {
  const base = { status: "cached", source: "S", date_kind: "released" } as const;
  const at = (captured_at: string): Label => ({ ...base, captured_at });

  it.each([
    // Working: 09:00 on 17 Nov to 09:00 on 18 Nov is 24 h = exactly 1 day.
    ["exactly 24 hours", "2026-11-17T09:00:00Z", "1 day old"],
    // Working: 17 Nov 09:01 to 18 Nov 09:00 is 23 h 59 min, under a day, so floor gives 0.
    ["one minute short of a day", "2026-11-17T09:01:00Z", "less than a day old"],
    // Working: 16 Nov 09:01 to 18 Nov 09:00 is 47 h 59 min, so floor(1.99..) = 1 day.
    ["one minute short of two days", "2026-11-16T09:01:00Z", "1 day old"],
    // Working: 16 Nov 09:00 to 18 Nov 09:00 is 48 h = 2 days.
    ["exactly 48 hours", "2026-11-16T09:00:00Z", "2 days old"],
    // Working: 15 Nov 09:00 to 18 Nov 09:00 is 72 h = 3 days.
    ["three days", "2026-11-15T09:00:00Z", "3 days old"],
    // Working: 18 Nov 09:00 is now, so 0 days.
    ["captured now", "2026-11-18T09:00:00Z", "less than a day old"],
    // Working: 5 minutes ahead is the allowance edge (CLOCK_SKEW_MS), counted as age 0.
    ["exactly on the skew allowance", "2026-11-18T09:05:00Z", "less than a day old"],
  ])("%s", (_name, captured, expected) => {
    // Source: the rounding rule in the comment above and CLOCK_SKEW_MS (5 minutes) in SourceLabel.tsx.
    expect(cachedAge(at(captured), NOW)).toBe(expected);
  });

  it("a capture time one second past the skew allowance is never turned into an age", () => {
    // Working: 09:05:01 is 5 min 1 s ahead, past the 5 minute allowance; no data_date, so unknown.
    expect(cachedAge(at("2026-11-18T09:05:01Z"), NOW)).toBe("age not known");
  });

  it("an unparseable capture time falls to the release date, then to age not known", () => {
    // Working: "bad" does not parse, so the next value is used: data_date 4 Nov 2026.
    expect(cachedAge({ ...base, captured_at: "bad", data_date: "2026-11-04" }, NOW)).toBe(
      "data released 4 Nov 2026",
    );
    expect(cachedAge({ ...base, captured_at: "bad", data_date: "bad" }, NOW)).toBe("age not known");
  });

  it("a future capture time falls to the download date", () => {
    // Working: 19 Nov is a day ahead, past the allowance; data_date 9 Dec 2026, downloaded.
    expect(
      cachedAge(
        {
          ...base,
          date_kind: "downloaded",
          captured_at: "2026-11-19T09:00:00Z",
          data_date: "2026-12-09",
        },
        NOW,
      ),
    ).toBe("downloaded 9 Dec 2026");
  });
});

describe("SourceLabel Cached word and tooltip", () => {
  it("shows only the word Cached, with the age as its description", () => {
    // Working: 18 Nov 09:00 minus 15 Nov 09:00 = 3 whole days.
    // Source: schemas/samples/README.md ("3 days old" is a captured_at of 15 Nov 2026 at 09:00 UTC).
    render(
      <SourceLabel
        label={{
          status: "cached",
          source: "Travelpayouts",
          date_kind: "released",
          captured_at: "2026-11-15T09:00:00Z",
        }}
        now={NOW}
      />,
    );
    const word = screen.getByText("Cached");
    expect(word).toBeVisible();
    expect(word).toHaveAccessibleDescription("3 days old");
    // The age is not printed beside the word: its only text is in the (closed) tooltip.
    expect(screen.getByText("3 days old")).not.toBeVisible();
  });

  it("a future capture time gives a description with no age", () => {
    render(
      <SourceLabel
        label={{
          status: "cached",
          source: "S",
          date_kind: "released",
          captured_at: "2027-01-01T00:00:00Z",
        }}
        now={NOW}
      />,
    );
    expect(screen.getByText("Cached")).toHaveAccessibleDescription("age not known");
  });
});

describe("SourceLabel target size", () => {
  it("a stacked label is a 24 px target, so two stacked links never overlap", () => {
    const label: Label = {
      status: "cached",
      source: "OurAirports",
      source_url: "https://ourairports.com/",
      date_kind: "released" as const,
      captured_at: "2026-11-15T09:00:00Z",
    };
    render(<SourceLabel label={label} now={NOW} />);
    expect(screen.getByRole("link", { name: "OurAirports" })).toHaveClass("min-h-6");
  });
});

describe("SourceLabel touch", () => {
  const label: Label = {
    status: "live",
    source: "Frankfurter",
    source_url: "https://www.frankfurter.app/",
    date_kind: "released" as const,
  };

  it("a touch label's link is a 44 px target with real room, never a negative margin", () => {
    render(<SourceLabel label={label} now={NOW} touch />);
    const classes = screen.getByRole("link", { name: "Frankfurter" }).className;
    // min-h-11 is 2.75rem = 44 px. No negative margin: a box that overlapped its neighbour's
    // would fail axe's target-size rule.
    expect(classes).toContain("min-h-11");
    expect(classes).not.toMatch(/-m[yt b]?-/);
  });

  it("the default link is unchanged", () => {
    render(<SourceLabel label={label} now={NOW} />);
    expect(screen.getByRole("link", { name: "Frankfurter" }).className).not.toContain("min-h-11");
  });
});
