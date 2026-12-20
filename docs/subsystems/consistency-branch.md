---
title: Consistency branch (does the caption match the image)
type: subsystem
created: 2026-12-16
updated: 2026-12-20
sources:
  - code: apps/api/branches/consistency.py
  - code: ml/consistency/clip_score.py
  - code: ml/consistency/factdrill_pairs.py
  - code: ml/consistency/cosmos_eval.py
  - code: ml/consistency/synth_ooc.py
  - code: config/models.yaml
  - code: config/thresholds.yaml
  - code: docs/results/clip_factdrill.md
verified_at: 475380c
---

# Consistency branch (does the caption match the image)

Multilingual CLIP (`clip-ViT-B-32-multilingual-v1` for text and `clip-ViT-B-32` for images, from
`models/pretrained/`, `config/models.yaml`) scores how well the post text matches its image (`ml/consistency/clip_score.py`).

## At run time

`ConsistencyBranch.predict` (`apps/api/branches/consistency.py:22`) returns:

- `skipped` when there is no image;
- `unavailable` when the models are not in the local folders of `config/models.yaml`, or the
  language is not in `consistency.languages` ([[adr-0007-clip-languages]]). A Tamil or Bengali caption is put
  into English first, so it is unavailable only without Gemini ([[adr-0015-captions-in-english]]);
- otherwise the cosine similarity, with `low_clip_sim` below `consistency.min_similarity`
  (0.2127).

> ⚠️ A low match never sets a verdict alone: without a rating the score stays 40-59
> ([[adr-0002-unrated-score-clamp]]). Do not raise its weight to "make the demo work": on Marathi
> it flags 19% of correctly captioned images.

## Test set (offline)

`python -m ml.consistency.factdrill_pairs` downloads FactDrill images to
`data/raw/clip_eval/images/`, pairs each with its own headline and with another headline in the
same language, calibrates the threshold on one half (by id) and reports on the other, with
bootstrap intervals. `--eval-only` re-scores the saved pairs.

> ⚠️ A full run overwrites `docs/results/clip_factdrill.json` and `.md` with a new network
> sample. The same download feeds the reused-image index ([[evidence-index]]); restore the
> results with git if you ran it only for the images.

`ml/consistency/cosmos_eval.py` and `ml/consistency/synth_ooc.py` target COSMOS and synthetic pairs for a fusion model that was
never trained ([[evaluation]]).
