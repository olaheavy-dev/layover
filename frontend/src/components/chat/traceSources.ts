import type { components } from "@/lib/api/schema";
import type { ChatWidget } from "@/lib/chat/client";

export type SourceLabelData = components["schemas"]["SourceLabel"];
export type TraceSource = { name: string; label: SourceLabelData };

/**
 * The sources behind one reply, for its trace row: one entry per distinct source name across the
 * reply's widgets, in the order first seen. A widget with no source label adds nothing. If the same
 * source is Unavailable in a later widget, that label replaces the earlier one, so the row never
 * hides a failed check behind a clean one (decision 0011, rules 2 and 4).
 */
export function traceSources(widgets: ChatWidget[]): TraceSource[] {
  const found = new Map<string, TraceSource>();
  for (const widget of widgets) {
    const labels = (widget as { sources?: SourceLabelData[] }).sources ?? [];
    for (const label of labels) {
      const earlier = found.get(label.source);
      if (!earlier) found.set(label.source, { name: label.source, label });
      else if (label.status === "unavailable" && earlier.label.status !== "unavailable") {
        found.set(label.source, { name: label.source, label });
      }
    }
  }
  return [...found.values()];
}
