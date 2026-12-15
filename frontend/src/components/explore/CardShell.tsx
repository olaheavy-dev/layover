import { MapPin } from "lucide-react";

// The frame every Explore card shares: a card with a small eyebrow, its name, and one button that
// selects the card's pin on the map. The selected card is drawn with a ring AND a bold name and
// `aria-current`, so the ring is never the only cue (WCAG 1.4.1).
export function CardShell({
  itemId,
  eyebrow,
  name,
  selected,
  onSelect,
  hasPin = true,
  children,
}: {
  // The id the map and the list share (explorePins.ts), so a pin can bring its card into view.
  itemId: string;
  eyebrow: string;
  name: string;
  selected: boolean;
  onSelect?: () => void;
  // False when the item has no position: it has no pin to select.
  hasPin?: boolean;
  children: React.ReactNode;
}) {
  return (
    <li
      data-item-id={itemId}
      aria-current={selected ? "true" : undefined}
      className={`bg-bg-secondary flex flex-col gap-2 rounded-2xl border p-4 ${
        selected ? "border-highlight ring-highlight ring-2" : "border-border-primary"
      }`}
    >
      <p className="text-text-secondary text-xs font-semibold tracking-widest uppercase">
        {eyebrow}
      </p>
      <h3 className={`font-display text-xl ${selected ? "font-bold" : "font-semibold"}`}>{name}</h3>
      {children}
      {hasPin && onSelect ? (
        <button
          type="button"
          aria-pressed={selected}
          onClick={onSelect}
          className="border-border-control text-text-primary hover:bg-bg-tertiary inline-flex min-h-11 items-center gap-2 self-start rounded-full border px-4 text-sm font-medium transition-colors duration-(--duration-fast) ease-(--easing-studio)"
        >
          <MapPin className="size-4" aria-hidden="true" />
          {selected ? "Shown on the map" : "Show on the map"}
          <span className="sr-only">: {name}</span>
        </button>
      ) : null}
    </li>
  );
}
