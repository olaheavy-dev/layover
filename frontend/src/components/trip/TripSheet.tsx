"use client";

import { ChevronUp } from "lucide-react";

import { BottomSheet, type SheetHeight } from "@/components/layout/BottomSheet";

export { dragLimits, snapHeight, type SheetHeight } from "@/components/layout/BottomSheet";

// What shows when the sheet is at peek: the trip's name, how many facts are ready (never a count of
// 0), and the button that opens the sheet. Approved render copy.
export function PeekBar({
  name,
  factsReady,
  onOpen,
}: {
  name: string;
  factsReady?: number;
  onOpen: () => void;
}) {
  return (
    <div className="flex items-center gap-3 px-5 pb-3">
      <p className="flex min-w-0 flex-1 flex-col">
        <span className="font-display truncate text-xl font-semibold">{name}</span>
        {factsReady ? (
          <span className="text-text-secondary text-sm">
            {factsReady} {factsReady === 1 ? "fact" : "facts"} ready · Tap to view details
          </span>
        ) : null}
      </p>
      <button
        type="button"
        onClick={onOpen}
        className="bg-accent-primary text-text-on-accent inline-flex min-h-11 shrink-0 items-center gap-1.5 rounded-full px-4 text-sm font-medium"
      >
        Open your trip
        <ChevronUp className="size-4" aria-hidden="true" />
      </button>
    </div>
  );
}

// The trip's sheet is the shared bottom sheet (components/layout/BottomSheet.tsx), unchanged: this
// name stays so the trip page and its tests keep their imports.
export function TripSheet(props: React.ComponentProps<typeof BottomSheet>) {
  return <BottomSheet {...props} />;
}
