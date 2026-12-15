import type { Filter } from "./explorePins";

const LABELS: Record<Filter, string> = {
  all: "All",
  events: "Events",
  dining: "Dining",
  sights: "Sights",
};

// The filter pills. Events (P6c) are left out until the page offers them: the pill would promise
// something Explore cannot show yet (owner's answer to Q4, 14 Dec 2026).
export function CategoryFilter({
  value,
  onChange,
  events = false,
}: {
  value: Filter;
  onChange: (next: Filter) => void;
  events?: boolean;
}) {
  const items = (Object.keys(LABELS) as Filter[]).filter((id) => events || id !== "events");
  return (
    <div role="group" aria-label="Show" className="flex flex-wrap gap-2">
      {items.map((id) => (
        <button
          key={id}
          type="button"
          aria-pressed={value === id}
          onClick={() => onChange(id)}
          className={`inline-flex min-h-11 items-center rounded-full px-5 text-sm font-medium transition-colors duration-(--duration-fast) ease-(--easing-studio) ${
            value === id
              ? "bg-accent-primary text-text-on-accent"
              : "bg-bg-secondary text-text-primary border-border-primary hover:bg-bg-tertiary border"
          }`}
        >
          {LABELS[id]}
        </button>
      ))}
    </div>
  );
}
