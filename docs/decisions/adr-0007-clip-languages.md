---
title: "ADR-0007: The image-caption check runs only for English, Hindi and Marathi"
type: decision
created: 2026-12-16
updated: 2026-12-16
sources:
  - code: config/thresholds.yaml
  - code: apps/api/branches/consistency.py
  - code: ml/consistency/factdrill_pairs.py
  - code: docs/results/clip_factdrill.md
verified_at: 1dfaeb8
---

# ADR-0007: The image-caption check runs only for English, Hindi and Marathi

**Status:** accepted. Since [[adr-0015-captions-in-english]] a Tamil or Bengali caption is compared in English.

## Context

COSMOS was not available, so a small test set was built from FactDrill: each fact-check image
with its own headline or another headline in the same language
(`ml/consistency/factdrill_pairs.py`). On the report half multilingual CLIP reached ROC-AUC 0.852
for en+hi+mr together, but 0.386 for Tamil, which is no better than chance. Bengali had no pairs
(`docs/results/clip_factdrill.md`).

## Decision

`consistency.languages: ["en", "hi", "mr"]` and `min_similarity: 0.2127`
(`config/thresholds.yaml:35` and `:38`). The threshold flags 10% of matched pairs in the
calibration half. For other languages the branch reports itself unavailable. See
[[consistency-branch]].

## Alternatives rejected

- **All five languages.** Tamil would flag 44% of correctly captioned images.
- **Recalibrate on en/hi/mr only (0.2255).** Chosen languages and threshold from the same data
  would make the reported numbers more optimistic still; the gap is documented instead.

## Consequences

- The en+hi+mr row is optimistic: the languages were chosen from this table.
- The test pairs are easier than real out-of-context posts, where the wrong caption is about a
  similar event.
