import type { components } from "@/lib/api/schema";
import type { ChatWidget } from "@/lib/chat/client";

export type SourceLabelData = components["schemas"]["SourceLabel"];
export type TraceSource = { name: string; label: SourceLabelData };

const SEVERITY: Record<SourceLabelData["status"], number> = {
  live: 0,
  web_search: 1,
  cached: 2,
  fallback: 3,
  unavailable: 4,
};

// Whether `next` is a worse label than `earlier`: a higher severity, or, between two cached labels,
// an older capture (a missing capture time is an unknown age, so it counts as the oldest).
function isWorse(next: SourceLabelData, earlier: SourceLabelData): boolean {
  if (SEVERITY[next.status] !== SEVERITY[earlier.status]) {
    return SEVERITY[next.status] > SEVERITY[earlier.status];
  }
  if (next.status !== "cached") return false;
  const time = (label: SourceLabelData) =>
    label.captured_at ? new Date(label.captured_at).getTime() : Number.NEGATIVE_INFINITY;
  return time(next) < time(earlier);
}

/**
 * The sources behind one reply, for its trace row: one entry per distinct source name across the
 * reply's widgets, in the order first seen. A widget with no source label adds nothing. A source
 * that appears more than once keeps its worst label (unavailable, then fallback, then the oldest
 * cached, then live), so the row never hides a failed or stale check behind a clean one
 * (decision 0011, rules 2 and 4).
 */
export function traceSources(widgets: ChatWidget[]): TraceSource[] {
  const found = new Map<string, TraceSource>();
  for (const widget of widgets) {
    const labels = (widget as { sources?: SourceLabelData[] }).sources ?? [];
    for (const label of labels) {
      const earlier = found.get(label.source);
      if (!earlier || isWorse(label, earlier.label)) {
        found.set(label.source, { name: label.source, label });
      }
    }
  }
  return [...found.values()];
}
