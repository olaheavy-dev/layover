import Link from "next/link";

// The footer: one small link to the privacy page (owner, 14 Dec 2026: "Footer link"). A Server
// Component. `className` sets the width, the alignment and, on the welcome page, which screens show it.
export function SiteFooter({ className = "justify-center" }: { className?: string }) {
  return (
    <footer className={`flex shrink-0 py-1 ${className}`}>
      <Link
        href="/privacy"
        className="text-text-secondary hover:text-text-primary inline-flex min-h-11 items-center px-2 text-sm underline underline-offset-2"
      >
        Privacy
      </Link>
    </footer>
  );
}
