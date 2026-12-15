export type SectionId = "brief" | "compare" | "place" | "stay" | "days" | "booking";

// The journey order (information architecture, "Navigation model").
export const ORDER: SectionId[] = ["brief", "compare", "place", "stay", "days", "booking"];

// The shared trip's centred container: 1200 px with 16, 24 and 32 px of padding (Page 3 review).
export const CONTAINER = "max-w-[1200px] px-4 sm:px-6 lg:px-8";

const LABELS: Record<Exclude<SectionId, "place">, string> = {
  brief: "Brief",
  compare: "Compare",
  stay: "Stay",
  days: "Days",
  booking: "Booking",
};

// Jumps between the canvas sections. `sections` is the sections that have content; the index lists
// only those, always in journey order. The chosen place is named by `place`. The current section is
// bold and underlined and has aria-current, so colour is never the only cue.
//
// `order` is for a page whose index follows its own layout: the shared trip lists the place, Stay,
// Days and Compare (owner's answer to Question S1), and `contained` lines the links up with that
// page's centred container.
export function SectionIndex({
  sections,
  place,
  current,
  order = ORDER,
  contained = false,
}: {
  sections: SectionId[];
  place?: string;
  current?: SectionId;
  order?: SectionId[];
  contained?: boolean;
}) {
  const shown = order.filter((id) => sections.includes(id));
  if (shown.length === 0) return null;
  return (
    <nav
      aria-label="Sections of the trip"
      className="bg-bg-primary border-border-primary sticky top-0 z-10 shrink-0 overflow-x-auto border-b"
    >
      <ul className={`flex gap-1 ${contained ? `mx-auto w-full ${CONTAINER}` : "px-4"}`}>
        {shown.map((id) => {
          const isCurrent = id === current;
          return (
            <li key={id} className="shrink-0">
              <a
                href={`#${id}`}
                aria-current={isCurrent ? "true" : undefined}
                className={`inline-flex min-h-11 min-w-11 items-center justify-center px-2 text-sm ${
                  isCurrent ? "text-text-primary font-bold underline" : "text-text-link"
                }`}
              >
                {id === "place" ? (place ?? "Place") : LABELS[id]}
              </a>
            </li>
          );
        })}
      </ul>
    </nav>
  );
}
