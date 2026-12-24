---
title: "ADR-0003: A Google rating counts only if it covers half the searched claim"
type: decision
created: 2026-12-16
updated: 2026-12-19
sources:
  - code: apps/api/evidence/live_lookup.py
  - code: apps/api/routers/verify.py
  - code: apps/api/evidence/stance.py
verified_at: a8f8374
---

# ADR-0003: A Google rating counts only if it covers half the searched claim

**Status:** accepted (PR #9 review; option "Every rating, 50% + 2 words").

## Context

Google Fact Check search is literal, so the lookup falls back to 6 and then 3 keywords
(`apps/api/evidence/live_lookup.py:116`). Keyword searches return any checked claim sharing a word:
fake landing videos for "Chandrayaan-3 landed", animal cells for "a photo of an animal". Their
ratings then set the verdict for a post about something else.

## Decision

Every Google hit keeps its rating only if the checked claim shares at least
`max(2, 0.5 × content words)` of the **searched claim**, which is the post's first claim sentence
(`claims[0]`, `apps/api/routers/verify.py:139`). Otherwise the hit is shown as `related`
(`RATING_MIN_OVERLAP` and `RATING_MIN_SHARED_WORDS`, `apps/api/evidence/live_lookup.py:187`).
Content words come from `content_tokens` in `apps/api/evidence/stance.py`.

## Alternatives rejected

- **Check only keyword-search hits.** Full-query hits also returned other claims.
- **Compare against the whole post.** The rest of the post was never searched, so the rating is
  not about it (CodeRabbit accepted this reasoning).
- **A claim-matching model.** The right fix, but no labelled pairs and no time; future work.

## Consequences

- "A photo of an animal" went from 30 to 59 (uncertain); the fake-video ratings (overlap 0.40)
  no longer count.
- Word overlap still passes some different claims: Chandrayaan scores 28 from "China first to land
  on the south pole" (EA-21, open). It is on the do-not-demo list ([[demo]]).
