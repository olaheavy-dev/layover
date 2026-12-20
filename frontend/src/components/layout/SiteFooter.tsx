import Link from "next/link";

const LINK =
  "text-text-secondary hover:text-text-primary inline-flex min-h-11 items-center px-2 text-sm underline underline-offset-2";

// The footer: a small link to the privacy page (owner, 14 Dec 2026: "Footer link"), and, when `explore`
// is set, a phone-only link to Explore before it. A Server Component.
// `className` sets the width, the alignment and, on the welcome page, which screens show it.
export function SiteFooter({
  className = "justify-center",
  flush = false,
  explore = false,
}: {
  className?: string;
  // The link's text lines up with the content's left edge (its padding hangs outside it).
  flush?: boolean;
  // Below 640 px the header hides its Plan | Explore switcher (owner, 20 Dec 2026), so a page without
  // another way to Explore adds this link; from 640 px the switcher is there and the link hides.
  explore?: boolean;
}) {
  return (
    <footer className={`flex shrink-0 items-center py-1 ${className}`}>
      {explore ? (
        <Link href="/explore" className={`${LINK} ${flush ? "-ml-2" : ""} sm:hidden`}>
          Explore places
        </Link>
      ) : null}
      <Link href="/privacy" className={`${LINK} ${flush ? (explore ? "sm:-ml-2" : "-ml-2") : ""}`}>
        Privacy
      </Link>
    </footer>
  );
}
