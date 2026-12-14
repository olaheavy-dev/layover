import { render } from "@testing-library/react";
import type { ReactElement } from "react";

import { getSampleWidgets, type SampleWidget } from "@/lib/samples";

import { AnnounceErrors } from "./announce";

// Renders a widget as a card that arrived in the live chat stream, where an error is an alert.
// A plain `render` is a saved card, which has no alert role (#290).
export function renderLive(ui: ReactElement) {
  return render(<AnnounceErrors live>{ui}</AnnounceErrors>);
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
