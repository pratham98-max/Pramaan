---
title: "ADR-0017: Every regional-language post is also searched in English"
type: decision
created: 2026-12-22
updated: 2026-12-22
sources:
  - code: apps/api/routers/verify.py
  - code: tests/unit/test_verification_state.py
verified_at: a598ca4
---

# ADR-0017: Every regional-language post is also searched in English

**Status:** accepted (user approval). Changes when [[adr-0013-search-in-english-too]] searches in English;
the rest of that decision stands.

## Context

[[adr-0013-search-in-english-too]] searched in English only when the post's own language found no rated
fact-check. A rating found in the post's language is often about a different claim, and Gemini then rejects it
([[adr-0012-same-claim-check]]), so the right English fact-check was never looked for. The Tamil post "garlic
cures the coronavirus" scored 28 in one run and 52 in two others, depending on what the Tamil search returned.

## Decision

- A post not in English is always searched in English as well, if Gemini is on
  (`_search_fact_checks`, `apps/api/routers/verify.py:117`).
- If only the translation or the English search fails, and the post's own search already found a rating, the
  result still counts as complete and is cached: it is no worse than before this change.

## Measured (2026-12-22, live, scratch run)

The 35 posts of `ml/text/eval_regional_search.py`, with `gemini-3.1-flash-lite` and no Groq, run once before and
once after:

- False posts called misleading: 16 of 21 before, 17 of 21 after (the Tamil garlic post).
- True posts called misleading: 1 of 14 before, 0 of 14 after. The one change was a translation that failed in
  the second run, not this fix.

Live runs vary by a post or two, so this shows the fix does no harm, not how much it helps.

## Consequences

> ⚠️ Every regional post now uses two Gemini requests, not only the ones with no rating. The free plan allows
> 500 a day and 15 a minute.

> ⚠️ About 6 of the 35 translations failed in both runs with `TypeError` (Gemini's reply was not the JSON
> asked for). Such a post falls back to its own-language search. Not fixed here.

Related: [[verdict-and-evidence]].
