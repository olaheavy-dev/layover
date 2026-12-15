"use client"; // Error boundaries are Client Components.

import { SiteHeader } from "@/components/layout/SiteHeader";

import { ErrorMessage } from "./error-message";

// Shown in place of a page that threw while rendering, inside the root layout. The header holds no
// server-only code, so the page keeps its way home and its switcher.
export default function ErrorPage({ error, retry }: { error: unknown; retry: () => void }) {
  return <ErrorMessage error={error} retry={retry} header={<SiteHeader current={null} />} />;
}
