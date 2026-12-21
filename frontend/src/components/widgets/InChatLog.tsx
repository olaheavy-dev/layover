"use client";

import { createContext, useContext } from "react";

// True inside the chat log, which is already a live region (`role="log"`). A loading placeholder
// there must not be a live region of its own, or a screen reader may read it twice (#378). The
// trip panel is outside the log, so a placeholder there keeps `role="status"`.
export const InChatLog = createContext(false);

// The role a loading placeholder takes: none inside the chat log, `status` anywhere else.
export function useLoadingRole(): "status" | undefined {
  return useContext(InChatLog) ? undefined : "status";
}

// A box for a loading placeholder with the right role. A component (not the hook) so that cards
// drawn on the server, such as the sample trip's, can use it: only this file is client code.
export function LoadingRegion({
  className,
  children,
}: {
  className?: string;
  children: React.ReactNode;
}) {
  return (
    <div role={useLoadingRole()} className={className}>
      {children}
    </div>
  );
}
