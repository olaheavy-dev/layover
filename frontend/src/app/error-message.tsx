"use client";

import Link from "next/link";

import {
  PRIMARY_PILL,
  RecoveryShell,
  RecoveryStage,
  SECONDARY_PILL,
} from "@/components/recovery/RecoveryStage";

/**
 * What error.tsx and global-error.tsx show. Never the error's message: from a Server Component it
 * is a generic one anyway, and from a Client Component it may hold anything. The digest is the id
 * the server logged the real error under, so a user can quote it.
 *
 * `plain` is for global-error, which replaces the whole layout: it uses a plain link and image, so
 * the page does not depend on anything the broken layout provided.
 */
export function ErrorMessage({
  error,
  retry,
  header,
  plain = false,
  embedded = false,
}: {
  error: unknown;
  retry: () => void;
  header?: React.ReactNode;
  plain?: boolean;
  // For the widget gallery: the stage alone, with no page shell, no <title> and no h1.
  embedded?: boolean;
}) {
  const digest =
    error instanceof Error && "digest" in error && typeof error.digest === "string"
      ? error.digest
      : undefined;
  const stage = (
    <RecoveryStage
      art="paused-journey"
      title="Something went wrong"
      titleAs={embedded ? "h3" : "h1"}
      compact={false}
      plain={plain}
      actions={
        <>
          <button type="button" onClick={() => retry()} className={PRIMARY_PILL}>
            Try again
          </button>
          {plain ? (
            // eslint-disable-next-line @next/next/no-html-link-for-pages -- global-error has no layout or router; a plain link reloads the page, which is what it needs
            <a href="/" className={SECONDARY_PILL}>
              Back to Layover
            </a>
          ) : (
            <Link href="/" className={SECONDARY_PILL}>
              Back to Layover
            </Link>
          )}
        </>
      }
    >
      <p>
        This page couldn&apos;t be shown. Try again; if it keeps happening, tell us what you were
        doing{digest ? " and quote the reference below" : ""}.
      </p>
      {digest ? (
        <p>
          Reference:{" "}
          <code className="bg-bg-tertiary rounded-full px-3 py-1 font-mono text-sm">{digest}</code>
        </p>
      ) : null}
    </RecoveryStage>
  );
  if (embedded) return stage;
  return (
    <RecoveryShell header={header}>
      {/* React 19 moves this into <head>; the page needs a name for screen readers. */}
      <title>Something went wrong · Layover</title>
      {stage}
    </RecoveryShell>
  );
}
