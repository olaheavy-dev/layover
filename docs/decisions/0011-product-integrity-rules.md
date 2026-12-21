# 0011. Product integrity rules

Status: Accepted (19 Nov 2026). Owner chose "Accept all six (Recommended)" in a prompt window. Rule 2 amended by [0017](0017-web-search-label.md) (3 Dec 2026), which adds a fifth label, Web search, for web search results. Amended by [0025](0025-cached-age-in-a-tooltip.md) (20 Dec 2026): a Cached label shows the word, with its age in a tooltip.

## Context

The rules on facts and data in the owner's earlier project, Vestagraph ([vestagraph-platform](https://github.com/olaheavy-dev/vestagraph-platform)), served it well and fit a travel product directly. A public tutorial project in the same domain shows what goes wrong without them: its flight agent asks the model for an "estimated airfare range" with no price data, so the prices are invented ([TripMate review](../reviews/2026-11-19-tripmate-reference-review.md)).

## Decision

1. **No invented facts.** Prices, entry rules, safety advice, opening times and figures come from a cited source or are not shown.
2. **Every outside value is labelled** Live, Cached (with its age), Fallback or Unavailable.
   - *Note, 3 Dec 2026:* [0017](0017-web-search-label.md) adds a fifth label, Web search, used only for web search results.
   - *Note, 20 Dec 2026:* [0025](0025-cached-age-in-a-tooltip.md) puts the age of a Cached label in a tooltip on the word, and reads a saved Live value back as Cached.
3. **The model never does the arithmetic.** Budget totals, currency conversions and comparisons come from tested code.
4. **Missing data is never shown as zero**, a favourable value or a clean result.
5. **No scraping.** Data comes from APIs and feeds used under their terms.
6. **Entry and safety advice always links to the FCDO page and shows its update date.** Layover never says a destination is "safe".

## Consequences

- Each rule needs a check (an evaluation case, a test or a review rule) once code exists, as `AGENTS.md` rule 7 requires.
- The rules are in `.claude/rules/product-integrity.md`, which Claude Code loads in every session; `AGENTS.md` names the file so Codex and other agents find it.

## Alternatives considered

- **No written rules, judged case by case:** the failure mode is the TripMate example, where the model invents airfares.
- **Copy Vestagraph's rules word for word:** they are written for property data (tax, tenancy, England only) and don't fit travel as they stand.

## Sources

- FCDO foreign travel advice: https://www.gov.uk/foreign-travel-advice
