---
title: "ADR-0014: A rating counts only if the fact-check proves the post true or false"
type: decision
created: 2026-12-20
updated: 2027-01-01
sources:
  - code: apps/api/llm/mm_verifier.py
  - code: apps/api/routers/verify.py
  - code: apps/api/main.py
  - code: retrieval/factcheck_feed.py
  - code: ml/text/eval_held_out.py
verified_at: 9a162ba
---

# ADR-0014: A rating counts only if the fact-check proves the post true or false

**Status:** accepted (user request). Changes the question of [[adr-0012-same-claim-check]].

## Context

Gemini was asked whether a fact-check is about the post's claim. It said yes to fact-checks of the same
event that checked something else: a fake photo of the Ram temple, an old note rumour that came true later, a
fake landing video. True posts about such events were called false. Google's downloadable fact-check file finds
many more ratings for regional posts, and made this worse (3 of 38 true posts instead of 1).

## Decision

- For each rated fact-check Gemini now answers: taking it as correct, does it alone show that the post is
  true or false, or neither? (`effect`: `confirms`, `refutes` or `neither`, `apps/api/llm/mm_verifier.py`; until
  2026-12-25 `post_is`: `true`, `false` or `unknown`)

> ⚠️ Do not name the answers "true" and "false" again. Next to ratings with the same names Gemini sometimes meant "this
> fact-check is right", so a correct rating was set aside. Measured on 2026-12-25 with saved evidence: 2 of 10 answers
> for the Bill Gates microchip post were wrong with the old words, 0 of 10 with the new ones; 0 of 37 on 12 posts.

- A refuting rating counts only with `refutes`, a supporting one only with `confirms` (`_rating_counts`,
  `apps/api/routers/verify.py`). Anything else becomes "related". The AI can still only set ratings aside.
- Since 2026-12-25 no rating confirms a post when the AI's overall answer is that the evidence is insufficient, even if
  its list leaves that fact-check out. "An animal in the park" had read "Likely credible" (77) in 2 of 5 checks because
  of a "True" rating about a zoo's monorail.
- The words in a fact-check's link are its title, because "animation-video-shared-as-landing" says what was
  checked when the claim text does not.
- `python -m retrieval.factcheck_feed` builds an optional index of Google's file (size: [[evidence-index]]), rated claims
  from our allowlisted publishers, searched by meaning with the e5 model. Its top 4 matches join the live results.
- A match by meaning counts only with Gemini's answer. With `USE_MM_LLM` off the file cannot change a score.

## Measured (2026-12-20)

Both questions got the same saved evidence, from `gemini-3.1-flash-lite`. The wording was changed only on old
posts; the 50 new ones were written before and used once (scratch run; the posts are in
`ml/text/eval_held_out.py`).

| 50 new posts, with Google's file | Old question | New question |
|---|---|---|
| True posts with a rating counted against them | 6 of 27 | 1 of 27 |
| False posts with a rating counted against them | 20 of 23 | 20 of 23 |

The same posts through the whole live app (`docs/results/held_out_posts.md`): 1 of 27 true posts called
misleading, 26 uncertain; 21 of 23 false posts called misleading, 2 uncertain.

The one left is "Manmohan Singh died in December 2024", matched to a fact-check of his "last photograph".

Repeated on 2027-01-01 with YouTurn in the index: none of the 27 true posts called misleading, 21 of 23 false ones.

## Alternatives rejected

- **Ignoring fact-checks older than the event.** The app does not know when the event was.
- **Ignoring fact-checks about a photo or video.** Their wording differs too much for a word list.

## Consequences

> ⚠️ The sets are small, hand-written and about well-known events: this is not an accuracy figure. Do not tune
> the question on the posts in `ml/text/eval_held_out.py`; write new ones.

> ⚠️ When Gemini does not answer, a rating found by the post's own words still counts unchecked
> ([[known-defects]], D1).

> ⚠️ The licence of Google's file was not found on the pages we checked. Do not redistribute it or the index,
> and confirm it before a public release. Run the build again for newer fact-checks.

Related: [[verdict-and-evidence]], [[evidence-index]], [[adr-0013-search-in-english-too]].
