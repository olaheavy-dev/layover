// The six promises as pills (Page 4 review v7). The one-line explanations are gone (owner's answer
// to Q1, 14 Dec 2026: "Drop them"); decision 0011 and the product-integrity rules keep the full wording.
// A pill is its words and an amber dot, which is a picture only.
export function PromisePills({ promises }: { promises: readonly string[] }) {
  return (
    <ul aria-label="The six promises" className="flex flex-wrap gap-2">
      {promises.map((promise) => (
        <li
          key={promise}
          className="border-border-primary bg-bg-secondary inline-flex min-h-11 items-center gap-2 rounded-full border px-4 text-sm"
        >
          <span
            data-promise-dot
            aria-hidden="true"
            className="size-1.5 shrink-0 rounded-full bg-(--color-highlight)"
          />
          {promise}
        </li>
      ))}
    </ul>
  );
}
