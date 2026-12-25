---
title: "ADR-0005: The writing-style model is shown but has no weight"
type: decision
created: 2026-12-16
updated: 2026-12-19
sources:
  - code: apps/api/fusion/early.py
  - code: apps/api/branches/text.py
  - code: docs/results/text_style_comparison.md
verified_at: 1dfaeb8
---

# ADR-0005: The writing-style model is shown but has no weight

**Status:** accepted (option "Better data", then evaluated).

## Context

The design made XLM-R's `p_fake_text` part of the score. No Pramaan gold set exists. The
datasets that looked ideal leaked the label: in Zenodo 11408513 "fake" items are fact-check
articles and "real" items ordinary news, so a TF-IDF baseline reached 0.99 (Hindi) and 0.98
(Marathi) macro-F1 by spotting the genre. X-Fact claims were used instead.

## Decision

XLM-R fine-tuned on 10,124 X-Fact claims (`ml/text/configs/style_xlmr.yaml`) is loaded from
`models/style_xlmr` and shown as experimental with highlighted words, but fusion gives it weight
0 (`apps/api/fusion/early.py:74`). Test macro-F1 is 0.584 (chance 0.50, bar 0.60) and it flags
33% of real claims (`docs/results/text_style_comparison.md`). See [[text-branch]].

## Alternatives rejected

- **Use it in the score.** Below the agreed bar; a third of true claims would be pushed down.
- **MuRIL.** Collapsed to one class (0.334).
- **Zenodo or BanFakeNews.** Measure genre, not misinformation.

## Consequences

- The text branch never changes a verdict; its explanation is a view into the model, not a reason.
- If a real Indian-language gold set is built, re-run the comparison before giving it weight.
