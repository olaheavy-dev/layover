"use client"; // Error boundaries are Client Components.

import "./globals.css";

import { ErrorMessage } from "./error-message";
import { sourceSans, sourceSerif } from "./fonts";

// Replaces the root layout when the layout itself throws, so it brings its own document. It has no
// header and uses a plain link and image, so a broken layout cannot break it again.
// It sets the two font classes itself, as the root layout does, so the serif heading does not fall back.
export default function GlobalError({ error, retry }: { error: unknown; retry: () => void }) {
  return (
    <html lang="en" className={`${sourceSerif.variable} ${sourceSans.variable}`}>
      <body className="bg-bg-primary text-text-primary antialiased">
        <ErrorMessage error={error} retry={retry} plain />
      </body>
    </html>
  );
}
