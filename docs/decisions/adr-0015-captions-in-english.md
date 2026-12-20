---
title: "ADR-0015: Tamil and Bengali captions are compared with the image in English"
type: decision
created: 2026-12-20
updated: 2026-12-20
sources:
  - code: apps/api/routers/verify.py
  - code: apps/api/branches/consistency.py
  - code: ml/consistency/via_english.py
  - code: docs/results/clip_via_english.md
verified_at: 475380c
---

# ADR-0015: Tamil and Bengali captions are compared with the image in English

**Status:** accepted (user request). Extends [[adr-0007-clip-languages]], which still holds for the caption as
written.

## Context

Multilingual CLIP cannot match Tamil or Bengali captions (ROC-AUC about 0.53, where 0.5 is a coin toss), so
those posts had no image-caption check. Gemini already puts their claim into English for the fact-check search.

## Decision

- For a language outside `consistency.languages`, the check compares the image with the claim in English
  (`_check_caption`, `apps/api/routers/verify.py`). The threshold is the same.
- The translation is asked for once per post and shared with the search (`_translate_once`).
- Without Gemini, or when it fails, the check is "unavailable" as before.

## Measured

`docs/results/clip_via_english.md`, 80 image-caption pairs each: Tamil 0.527 as written, 0.791 in English;
Bengali 0.547 and 0.893. At the app's threshold it catches about half of the wrong captions and flags 5 of 40
(Tamil) and 0 of 40 (Bengali) right ones.

## Consequences

> ⚠️ There are no Bengali pairs, so the Bengali captions are English headlines translated into Bengali and back.
> Expect less on real Bengali posts.

> ⚠️ A Tamil or Bengali post with an image uses two Gemini requests, also when the search alone would not have
> needed the translation.

Related: [[consistency-branch]].
