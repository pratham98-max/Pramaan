---
title: "ADR-0001: Only a fact-checker's rating moves the verdict"
type: decision
created: 2026-12-16
updated: 2026-12-19
sources:
  - code: apps/api/evidence/stance.py
  - code: apps/api/routers/verify.py
  - code: apps/api/fusion/early.py
  - code: docs/results/stance_eval.json
verified_at: dcfe23d
---

# ADR-0001: Only a fact-checker's rating moves the verdict

**Status:** accepted (PR #9). Details of the rule: [[verdict-and-evidence]].

## Context

The original code judged evidence by word overlap and treated any news story that shared words
with the post as "supports" or "contradicts". A death hoax looked credible because news about the
person existed. An NLI stance model (mDeBERTa-v3-base-mnli-xnli) was tested as the fix and
failed its gate: it called 4 of 6 fact-checks of *other* events "contradicts", and judged a
fact-check's own article "contradicts" well under the 70% required
(`docs/results/stance_eval.json`).

## Decision

Only a published rating can give `supports` or `contradicts`: a Google Fact Check `textualRating`
or a labelled corpus document (`_RATED_SOURCES`, `apps/api/evidence/stance.py:112`; applied at
`apps/api/evidence/stance.py:339`). News and unrated fact-checks are shown as `related` and never
judged. With no rating the result is "uncertain" ([[adr-0002-unrated-score-clamp]]). A stale image
or the optional MM-LLM can still lift the evidence gate when there is no rating. The MM-LLM cannot
overrule a rating; it can only say that one is about another story. Its image check can
still lower the result: confirmed news with an AI or edited image, or one that does not match, scores at
most 50 ([[adr-0011-ai-image-check]]).

## Alternatives rejected

- **Word-overlap stance.** Produced the death-hoax error.
- **NLI stance model.** Failed its own test; kept out of the API (`used_by_api: false`).
- **Learned fusion over all branches.** No labelled multimodal data to train it ([[evaluation]]).

## Consequences

- Without `GOOGLE_FACTCHECK_API_KEY` nearly every post is "uncertain" ([[demo]]).
- A rating of a *different* claim that shares the post's words can still set the verdict;
  [[adr-0003-rating-word-overlap]] narrows this, EA-21 records what is left.
- The verdict is only as good as Google's index for the claim's language.
