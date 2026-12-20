---
title: "ADR-0006: The image model flags an edit at 0.60, not 0.50"
type: decision
created: 2026-12-16
updated: 2026-12-20
sources:
  - code: ml/image/train_casia.py
  - code: docs/results/image_casia.md
verified_at: a5f3a3d
---

# ADR-0006: The image model flags an edit at 0.60, not 0.50

**Status:** replaced on 2026-12-20 by [[adr-0016-trufor-finds-edits]]: the app no longer uses this model.

## Context

The ViT was fine-tuned on CASIA v2 with a split by source photo (`ml/image/prepare_casia.py`).
On the held-out test split at 0.5 it catches 0.677 of edited images but flags 0.168 of real ones;
its accuracy (0.781) equals the ELA + EXIF baseline (`docs/results/image_casia.md`). Real
social-media photos are untested, and a false "edited" is worse for a user than a miss.

## Decision

`VIT_FLAG_THRESHOLD = 0.60` (now in `ml/image/train_casia.py`). At that threshold tampered recall
is 0.499 and real images flagged 0.110; `ml/image/train_casia.py` reports this as its own row so
the published number is what the app does. See [[image-branch]].

## Alternatives rejected

- **0.5.** One real photo in six flagged.
- **ELA only.** Same accuracy, but no Grad-CAM view; kept as the fallback when no ViT is present.

## Consequences

- Half of CASIA edits are missed. An image flag never sets the verdict alone: without a rating
  the score stays 40-59 ([[adr-0002-unrated-score-clamp]]).
- Cross-dataset transfer (CASIA v1, Columbia, COVER) is unmeasured; those sets were not available.
