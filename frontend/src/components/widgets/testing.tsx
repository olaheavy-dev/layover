import { render, screen } from "@testing-library/react";
import type { ReactElement } from "react";

import { getSampleWidgets, type SampleWidget } from "@/lib/samples";

// The box around a card's error text ("Unavailable" and what could not be checked). It has no
// live role: the chat log announces a new card (#317), so a test finds the box by its words.
// The source label can also say "Unavailable", so the box is the one outside any footer.
export function errorBox(): HTMLElement {
  const word = screen.getAllByText("Unavailable").find((element) => !element.closest("footer"));
  if (!word) throw new Error('No error box: no "Unavailable" outside a footer');
  return word.closest("p")!.parentElement!;
}

// Test helper: the sample file for one kind and state, as the shared sample files define it.
export async function sampleOf<K extends SampleWidget["widget"]["kind"]>(
  kind: K,
  state: string,
): Promise<Extract<SampleWidget["widget"], { kind: K }>> {
  const all = await getSampleWidgets();
  const found = all.find((s) => s.kind === kind && s.state === state);
  if (!found) throw new Error(`No sample ${kind}/${state}`);
  return found.widget as Extract<SampleWidget["widget"], { kind: K }>;
}

export async function sampleStates(kind: string): Promise<string[]> {
  return (await getSampleWidgets()).filter((s) => s.kind === kind).map((s) => s.state);
}

// "Today" for the tests: the Lisbon fare was captured 15 Nov 2026 (3 days old) and the Wikivoyage
// page on 14 Nov (4 days old), as the journey board shows.
export const TEST_NOW = new Date("2026-11-18T09:00:00Z");

// The item at `index`, or a clear failure: keeps indexed access typed in tests.
export function nth<T>(list: readonly T[], index: number): T {
  const item = list[index];
  if (item === undefined) throw new Error(`No item at ${index}`);
  return item;
}

// Renders a fact row inside the list the trip panel puts rows in.
// It fails at once when the widget drew no row, so a card cannot pass a row test.
export function renderRow(ui: ReactElement) {
  const result = render(<ul>{ui}</ul>);
  if (!result.container.querySelector("[data-fact-row]")) {
    throw new Error("The widget drew no fact row");
  }
  return result;
}

// The ages in the tooltips of the Cached labels a query scope (`screen` or `within(...)`) holds.
// A Cached label shows only the word; its age is the tooltip text its trigger points at with
// aria-describedby (decision 0025), so a test reads the age from there, as a screen reader does.
export function cachedAges(scope: { queryAllByText: (text: string) => HTMLElement[] }): string[] {
  return scope
    .queryAllByText("Cached")
    .map(
      (word) => document.getElementById(word.getAttribute("aria-describedby") ?? "")?.textContent,
    )
    .filter((age): age is string => typeof age === "string");
}
