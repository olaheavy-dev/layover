import { ChevronDown, ExternalLink } from "lucide-react";

import { SOURCES_CHECKED } from "@/app/how-it-works/content";

type Source = {
  name: string;
  href: string;
  gives: string;
  terms: string;
  // The links a licence asks for beside its words.
  links?: readonly { label: string; href: string }[];
  // A licence's own notice, shown in full when asked for.
  notice?: { label: string; text: string };
};

// Every data source, its link, what it gives and its terms, in a native `<details>` that starts
// closed (Page 4 review v7; parity row HW07). The count is the length of the list it is given.
// A `<details>` is keyboard and screen reader friendly with no script; its `<summary>` is the 44 px button.
// Docs: https://developer.mozilla.org/en-US/docs/Web/HTML/Reference/Elements/details
export function SourcesDrawer({ sources }: { sources: readonly Source[] }) {
  return (
    <details data-sources-drawer className="group">
      <summary className="border-border-primary bg-bg-tertiary text-text-primary hover:bg-bg-secondary flex min-h-11 w-fit cursor-pointer list-none items-center gap-2 rounded-full border px-5 text-sm font-medium transition-colors duration-(--duration-fast) ease-(--easing-studio) motion-reduce:transition-none lg:ml-auto [&::-webkit-details-marker]:hidden">
        See all {sources.length} data sources &amp; licences
        <ChevronDown
          className="size-4 transition-transform duration-(--duration-fast) group-open:rotate-180 motion-reduce:transition-none"
          aria-hidden="true"
        />
      </summary>
      <div className="flex flex-col gap-3 pt-4">
        <p className="text-text-secondary text-sm">
          Layover uses these sources, under their own terms, checked {SOURCES_CHECKED}.
        </p>
        <ul className="grid gap-3 md:grid-cols-2">
          {sources.map((source) => (
            <li
              key={source.href}
              className="bg-bg-secondary border-border-primary flex flex-col gap-1 rounded-2xl border p-4"
            >
              <h3 className="font-semibold">
                <a
                  href={source.href}
                  className="text-text-link inline-flex min-h-11 items-center gap-1.5 underline"
                >
                  {source.name}
                  <ExternalLink className="size-4" aria-hidden="true" />
                </a>
              </h3>
              <p className="text-sm">
                <span className="font-medium">Gives</span> {source.gives}
              </p>
              <p className="text-sm">
                <span className="font-medium">Terms</span> {source.terms}
              </p>
              {source.links ? (
                <p className="flex flex-wrap gap-x-4 text-sm">
                  {source.links.map((link) => (
                    <a
                      key={link.href}
                      href={link.href}
                      className="text-text-link inline-flex min-h-11 min-w-11 items-center underline"
                    >
                      {link.label}
                    </a>
                  ))}
                </p>
              ) : null}
              {source.notice ? (
                <details className="group/notice">
                  <summary className="inline-flex min-h-11 cursor-pointer list-none items-center gap-1.5 text-sm font-medium underline [&::-webkit-details-marker]:hidden">
                    {source.notice.label}
                    <ChevronDown
                      className="size-4 transition-transform duration-(--duration-fast) group-open/notice:rotate-180 motion-reduce:transition-none"
                      aria-hidden="true"
                    />
                  </summary>
                  {/* The licence's own words. Its file breaks lines to suit a terminal; here they
                      flow, with its paragraphs kept. */}
                  <div className="flex flex-col gap-2 text-xs break-words">
                    {source.notice.text.split(/\n{2,}/).map((paragraph, index) => (
                      <p key={index}>{paragraph.replace(/\n/g, " ")}</p>
                    ))}
                  </div>
                </details>
              ) : null}
            </li>
          ))}
        </ul>
      </div>
    </details>
  );
}
