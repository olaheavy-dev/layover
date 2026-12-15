"use client";

import { ErrorMessage } from "@/app/error-message";

// The error page, for the gallery. A Client Component, because the page's retry is a function, which
// a Server Component cannot hand over. The reference is made up, to show the layout; the error's
// message is never shown.
export function ErrorSpecimen() {
  return (
    <ErrorMessage
      error={Object.assign(new Error("never shown"), { digest: "err-4a9c2f" })}
      retry={() => {}}
      embedded
    />
  );
}
