import { CircleAlert } from "lucide-react";

import type { WidgetState } from "./WidgetFrame";

// The place widgets write their own error text (the board says what could not be checked), so the
// frame is given "filled" for an error and the body below. Every other state is the frame's own.
export function frameState(state: WidgetState): WidgetState {
  return state === "error" ? "filled" : state;
}

// "Unavailable" in words with an icon, and what could not be checked. Only these two sit in the
// error box; the links stay outside it. The box has no live role: the chat log is the one live
// region and reads a new card once (#317). There is no "Try again": a resend
// replays the saved reply, so the button could not re-run anything (#203; the real retry is #275).
export function ErrorNote({ message, children }: { message: string; children?: React.ReactNode }) {
  return (
    <div className="flex flex-col items-start gap-2">
      <div className="flex flex-col items-start gap-2">
        <p className="text-status-warning inline-flex items-center gap-1.5 text-sm font-medium">
          <CircleAlert className="size-4" aria-hidden="true" />
          <span>Unavailable</span>
        </p>
        <p className="text-sm">{message}</p>
      </div>
      {children}
    </div>
  );
}
