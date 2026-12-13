"use client";

import { createContext, useContext } from "react";

// Whether a widget error is announced by a screen reader (#290). `role="alert"` is a live region:
// right for an error that appears while the traveller waits in the chat, but a saved trip that
// opens with several error cards would announce each one at load. So a card is an alert only when
// it arrived in the live stream. A saved card gets no role at all: `role="status"` is itself a
// polite live region. Source: https://www.w3.org/TR/wai-aria-1.2/#alert
const AnnounceContext = createContext(false);

export function AnnounceErrors({ live, children }: { live: boolean; children: React.ReactNode }) {
  return <AnnounceContext.Provider value={live}>{children}</AnnounceContext.Provider>;
}

// The box around a widget's error text: an alert for a live card, a plain box for a saved one. It
// is a component rather than a hook so the widgets, which also render in Server Components (a
// saved trip), do not need "use client" themselves.
export function ErrorText({
  as: Tag = "div",
  className,
  children,
}: {
  as?: "div" | "p";
  className?: string;
  children: React.ReactNode;
}) {
  const role = useContext(AnnounceContext) ? "alert" : undefined;
  return (
    <Tag className={className} role={role}>
      {children}
    </Tag>
  );
}
