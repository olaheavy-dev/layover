# 0025. A Cached label shows the word, with its age in a tooltip

Status: Accepted (20 Dec 2026). Amends rule 2 of [0011](0011-product-integrity-rules.md), as [0017](0017-web-search-label.md) did; the other rules of 0011 stand.

## Context

[0011](0011-product-integrity-rules.md) rule 2 says every outside value is labelled Live, Cached (with its age), Fallback or Unavailable. Until now the website printed the age beside the word ("Cached, 3 days old"), and the design [brief](../design/brief.md) (rule 1 of its price rules) says the label and age are visible text next to the figure and "the label is never only in a tooltip".

Two things were open in issue #376. A trip saved with a Live label still said Live, with no age, when it was read back later, although the value was then a stored copy. And the owner asked on 15 Dec 2026 for shorter labels: "Just live and cached maybe a tooltip over it to then say the days".

## Decision

1. **Every Cached label shows the word "Cached" only.** Its age sits in a tooltip on the word, in today's phrases without the word "Cached": "less than a day old", "{n} day(s) old", "downloaded {date}", "data released {date}" or "age not known". The age is still given for every Cached label, so rule 2's "with its age" is met. A capture time that is missing, unparseable or in the future (beyond a 5 minute clock-skew allowance) never produces an age: the label falls back to the release date, then to "age not known" (rule 4).
2. **The tooltip is accessible** (WCAG 2.2 success criterion 1.4.13, Content on Hover or Focus). It opens on hover, on keyboard focus and on a tap. Escape, a second tap, tapping elsewhere or moving the pointer away closes it. The pointer can move onto it without it closing: the tooltip waits 300 ms after the mouse leaves before it closes, and entering the word or the tooltip cancels the wait. Its text is also the word's accessible description (`aria-describedby`), so a screen reader reads the age whether or not it is open. It opens above the label and never covers the label's own source link.
3. **A saved Live value read back later is Cached.** A trip read back from storage (the chat's saved messages, the pinned cards, a shared trip and the sample trip) shows each value that was saved as Live as Cached, with its real capture time. Only Live changes: Cached, Fallback, Unavailable and Web search labels are read as they are.
4. **A shared trip keeps its "as of" date**, now in the tooltip ("3 days old, as of 18 Nov 2026") instead of in the printed label. First the agent's call; the owner confirmed it on 21 Dec 2026, choosing "Keep it in the tooltip (Recommended)" in a prompt window (register, 21 Dec 2026).
5. **What changes in the brief.** Price rule 1 of the brief said the label and its age are visible text next to the figure. This decision moves the age into the tooltip. The rest of that line stays: the label, the word, is never only in a tooltip.

The owner's words: on 15 Dec 2026, "Just live and cached maybe a tooltip over it to then say the days". On 20 Dec 2026, told that the brief says a label is never only in a tooltip, they chose "Your answer: tooltip only", and then "Every Cached label (Recommended)" for how widely it applies.

## Consequences

- `.claude/rules/product-integrity.md` rule 2 reads "Cached (its age in a tooltip on the word, [0025])", and its checks add `SourceLabel.test.tsx` (the age text, worked by hand), `AgeTooltip.test.tsx`, `readBack.test.ts` and the end-to-end test `frontend/e2e/cached-age.spec.ts`.
- The "How it works" page's rule card and the privacy page's line "labels it Cached with its age" stay: they are approved wording, and they are still true (the age is in the tooltip). Whether they change is left to the owner's copy review.
- The masked loading placeholders in widget footers now read "Cached" (they printed "Cached, 3 days old"), so a loading card keeps the width and height of the filled one.
- Explore's server already turns stored Live values into Cached (`backend/src/app/explore/cache.py`), so Explore needed no read-back change.

## Alternatives considered

- **Keep the age printed beside the word:** meets the brief to the letter, but the owner asked for the shorter label.
- **Tooltip on hover only:** most travellers are on phones, which have no hover, and a keyboard user could not reach it. It would hide the age from them.
- **Tooltip on Cached labels in the trip panel only:** two styles on one page. The owner chose every Cached label.
- **A tooltip library:** a new dependency (AGENTS.md rule 3) for a small piece. The component is built in the website instead.

## Sources

- Owner's answers in prompt windows, 15 Dec 2026 and 20 Dec 2026 (issue #376; the register line of 20 Dec 2026).
- [0011](0011-product-integrity-rules.md) rule 2; [0017](0017-web-search-label.md).
- [Brief](../design/brief.md), price rule 1.
- [WCAG 2.2, 1.4.13 Content on Hover or Focus](https://www.w3.org/WAI/WCAG22/Understanding/content-on-hover-or-focus.html).
