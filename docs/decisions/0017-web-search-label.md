# 0017. A fifth source label, Web search, for web search results

Status: Accepted (3 Dec 2026). Amends rule 2 of [0011](0011-product-integrity-rules.md); the other rules of 0011 stand.

## Context

[0011](0011-product-integrity-rules.md) rule 2 says every outside value is labelled Live, Cached (with its age), Fallback or Unavailable. Build step 2 adds a web search for travel questions that Layover doesn't otherwise answer: the `web_results` widget shows short quotes from web pages, with their links and the date they were found ([build step 2 design](../superpowers/specs/2026-11-29-build-step-2-design.md), 6b.5). The design already shows them as "From a web search, not checked by Layover", never as Live or Cached ([brief](../design/brief.md), `web_results`), because Layover has not checked them and a web page is not a live or cached dataset.

None of the four labels fits that wording. Until now, the `web_results` samples carried `live` only as a marked gap ([samples README](../../schemas/samples/README.md), before this change), and the status file listed the choice as an owner to-do before build step 2's PR D (#157).

## Decision

Rule 2 of 0011 gains a fifth label: **Web search**.

1. Web search is used only for web search results (the `web_results` widget). No other widget may use it, and web search results never use Live, Cached or Fallback. A search that fails is labelled Unavailable, as before.
2. It is shown as "From a web search, not checked by Layover", with the date the results were found (the retrieval date). A Web search label without a retrieval date is not valid.
3. In the contract it is the status `web_search` (`SourceStatus` in `backend/src/app/contract/common.py`). Web results saved before this decision carry `live`; they are read as `web_search`, so those trips still load.

The owner chose "Add a 5th label (Recommended)" in a prompt window on 3 Dec 2026: a new decision record amends 0011 rule 2 to add one more label, "Web search", shown as "From a web search, not checked by Layover" plus the date found. No further reason was given.

## Consequences

- `.claude/rules/product-integrity.md` rule 2 lists five labels, and its checks cover the new one: the contract tests (`backend/tests/contract/test_common.py`, `test_widgets.py`) and the website's label (`SourceLabel.test.tsx`).
- The `web_results` samples use `web_search`, so the marked gap is closed.
- The design docs that list the labels name the fifth one too. The "How it works" page's rule card ("Live, Cached with its age, Fallback or Unavailable") is approved wording, so it is not changed here: whether it names the fifth label is left to the owner's copy review (#157's PR lists it).

## Alternatives considered

- **Label web results Unavailable or Fallback:** both say something false. The search worked, and it doesn't stand in for another source.
- **Label web results Live:** Live says the value came straight from a data source Layover uses. A quote from a web page that Layover hasn't checked is not that, and the design says "never Live or Cached".
- **No source label on web results** (like `brief_summary`): the results do come from outside Layover, so rule 2 applies to them.

## Sources

- Owner's answer in a prompt window, 3 Dec 2026 (build step 2, PR D, #157).
- [0011](0011-product-integrity-rules.md) rule 2.
- [Brief](../design/brief.md): the `web_results` widget states and the Tavily source row.
- [Build step 2 design](../superpowers/specs/2026-11-29-build-step-2-design.md), 6b.5.
