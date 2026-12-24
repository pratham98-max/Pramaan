---
title: "ADR-0013: Regional-language posts are also searched in English"
type: decision
created: 2026-12-20
updated: 2026-12-22
sources:
  - code: apps/api/routers/verify.py
  - code: apps/api/llm/mm_verifier.py
  - code: ml/text/eval_regional_search.py
verified_at: 1dfaeb8
---

# ADR-0013: Regional-language posts are also searched in English

**Status:** accepted (user approval). Since 2026-12-22 the English search runs for every regional post, not only
those with no rating: [[adr-0017-english-search-for-every-regional-post]].

## Context

Google's fact-check search is literal, so a Marathi post only finds Marathi fact-checks, though an English one
often exists. Many false regional posts therefore got no rating and read "uncertain".

## Decision

- When a post is not in English and no rated fact-check was found, Gemini puts its claim into English and
  Google is searched once more with that (`_search_fact_checks`, `apps/api/routers/verify.py`).
- A rating found this way counts only if Gemini also says the fact-check is about the post's claim
  ([[adr-0012-same-claim-check]]). With no answer it is shown as "related".
- With `USE_MM_LLM` off, or without a Gemini key, nothing changes.
- If the translation or the second search fails, the result is not cached.

## Measured (2026-12-20, live)

35 Hindi, Marathi, Tamil and Bengali posts through the whole app (`docs/results/regional_search.md`):

- False posts called misleading: 5 of 21 without, 13 of 21 with the English search.
- True posts called misleading: 0 of 14 both times.

The sets are small and hand-written, and the false claims are well-known rumours, so this is not an accuracy
figure. Posts still missed have no English fact-check that Google finds, or one Gemini calls a different claim.

## Alternatives rejected

Compared offline on one saved set of Google answers (scratch run; unverified: no saved record). Before the
same-claim check:

- **Merging all searches instead of stopping at the first hit.** False English posts with a refuting rating went
  from 15 to 19 of 28, but true ones from 5 to 11 of 24.
- **Matching word stems ("charging" = "charge").** 16 instead of 15 of 28, and one more true post hit.

## Consequences

> ⚠️ Do not let a translated search count without Gemini's yes. Before that check, 2 of 8 true regional posts
> matched a fact-check about something else.

> ⚠️ Such a post now uses two Gemini requests, and the free plan allows 15 a minute.

Related: [[verdict-and-evidence]], [[adr-0003-rating-word-overlap]].
