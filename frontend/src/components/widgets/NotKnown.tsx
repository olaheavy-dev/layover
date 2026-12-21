import { Circle } from "lucide-react";

// The words shown for a value Layover does not have, and the fallback when no reason is given.
export const NOT_KNOWN_TEXT = "Not known";

// The height of a line that holds a `NotKnownValue` (the dot makes it 2 px taller than plain
// text). A loading placeholder that stands for a line which may hold one reserves this much, so the
// two stay coupled here (#393).
export const NOT_KNOWN_LINE = "min-h-[22px]";

// An inline "Not known" for one missing value, for example inside a row (decision 0011 rule 4).
// The one place the words, the dot and the colour are written. With a `label`, it reads
// "Opening times: Not known".
export function NotKnownValue({ label }: { label?: string }) {
  return (
    <span className="text-status-not-known inline-flex items-center gap-1.5 italic">
      <Circle className="size-3" aria-hidden="true" />
      <span>{label ? `${label}: ${NOT_KNOWN_TEXT}` : NOT_KNOWN_TEXT}</span>
    </span>
  );
}

// Missing data is "Not known": never 0, N/A, TBC or a dash (decision 0011 rule 4). Quiet italic
// text with an empty dot; the words carry the meaning.
export function NotKnown({
  missing,
  reason,
  instead,
}: {
  missing?: string | null;
  reason?: string | null;
  instead?: string | null;
}) {
  return (
    <div className="flex flex-col gap-1 text-sm">
      <p className="flex">
        <NotKnownValue />
      </p>
      {missing ? <p className="text-text-primary">{missing}</p> : null}
      {reason ? <p className="text-text-secondary">{reason}</p> : null}
      {instead ? <p className="text-text-secondary">{instead}</p> : null}
    </div>
  );
}
