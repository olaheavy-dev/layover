import { SourceLabel } from "@/components/widgets/SourceLabel";
import type { SourceLabelData } from "@/lib/explore";

// One source appears once on a card, even when the section and the item both name it (Wikivoyage,
// for a sight's summary): same status and same source is the same label. The labels sit in one
// wrapping row. Each link is still a 44 px target, drawn over the space around its 24 px row; the
// 20 px between wrapped rows keeps two targets from overlapping.
export function uniqueLabels(labels: (SourceLabelData | null | undefined)[]): SourceLabelData[] {
  const seen = new Set<string>();
  const out: SourceLabelData[] = [];
  for (const label of labels) {
    if (!label) continue;
    const key = `${label.status}|${label.source}`;
    if (seen.has(key)) continue;
    seen.add(key);
    out.push(label);
  }
  return out;
}

export function SourceLabels({
  labels,
  className = "",
}: {
  labels: (SourceLabelData | null | undefined)[];
  className?: string;
}) {
  return (
    <div className={`flex flex-wrap items-center gap-x-4 gap-y-5 ${className}`}>
      {uniqueLabels(labels).map((label) => (
        <SourceLabel tight touch key={`${label.status}-${label.source}`} label={label} />
      ))}
    </div>
  );
}
