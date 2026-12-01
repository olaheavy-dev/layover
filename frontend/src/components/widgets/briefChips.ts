import type { components } from "@/lib/api/schema";

import { formatMoney, plural } from "./format";

type Brief = components["schemas"]["BriefSummary"];

// The chips come only from fields the brief has. A missing field gets no chip: the chat asks for
// it, and the widget never guesses one (journey board, "Your brief").
export function chipsOf(brief: Brief): { key: string; text: string }[] {
  const chips: { key: string; text: string }[] = [];
  if (brief.origin) chips.push({ key: "origin", text: `From ${brief.origin}` });
  const trip = [
    brief.when ?? null,
    brief.nights != null ? plural(brief.nights, "night") : null,
  ].filter(Boolean);
  if (trip.length > 0) chips.push({ key: "when", text: trip.join(" · ") });
  // Children join the adults chip. Zero is something the traveller said, so it is shown; a brief
  // that never gave the number says nothing about children.
  const people = [
    brief.adults != null ? plural(brief.adults, "adult") : null,
    brief.children == null
      ? null
      : brief.children === 0
        ? "no children"
        : `${brief.children} ${brief.children === 1 ? "child" : "children"}`,
  ].filter(Boolean);
  if (people.length > 0) chips.push({ key: "adults", text: people.join(", ") });
  const budget = brief.budget ? formatMoney(brief.budget) : null;
  if (budget) chips.push({ key: "budget", text: `${budget} in total` });
  if (brief.feel) chips.push({ key: "feel", text: brief.feel });
  return chips;
}
