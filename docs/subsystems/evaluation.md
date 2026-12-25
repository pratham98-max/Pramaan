---
title: Evaluation scripts and published results
type: subsystem
created: 2026-12-16
updated: 2026-12-16
sources:
  - code: scripts/run_eval_suite.py
  - code: ml/common/metrics.py
  - code: ml/common/calibration.py
  - code: ml/common/seed.py
  - code: ml/common/data_utils.py
  - code: ml/explain/eval_explanations.py
  - code: ml/explain/compare_xlmr.py
  - code: ml/fusion/train_fusion.py
  - code: ml/fusion/build_features.py
  - code: ml/fusion/models.py
  - code: ml/fusion/ablations.py
  - code: ml/text/eval_true_claims.py
verified_at: 1dfaeb8
---

# Evaluation scripts and published results

Every file in `docs/results/` is written by a script; **never edit one by hand** (`AGENTS.md`).
Each results file names its rebuild command in its first lines.

## Real measurements

| Result | Script | Page |
|---|---|---|
| `text_style_comparison.md` | `python -m ml.text.compare` | [[text-branch]] |
| `explain_xlmr.md` | `python -m ml.explain.compare_xlmr` | [[text-branch]] |
| `image_casia.md` | `python -m ml.image.train_casia` | [[image-branch]] |
| `gradcam_casia.md` | `python -m ml.image.gradcam_pointing` | [[image-branch]] |
| `clip_factdrill.md` | `python -m ml.consistency.factdrill_pairs` | [[consistency-branch]] |
| `docs/results/retrieval_factdrill.json`, `docs/results/stance_eval.json` | `python -m ml.text.eval_evidence` | [[evidence-index]] |
| `true_claims_live.md` | `python -m ml.text.eval_true_claims` | [[verdict-and-evidence]] |
| `clip_via_english.md` | `python -m ml.consistency.via_english` | [[adr-0015-captions-in-english]] |
| `held_out_posts.md` | `python -m ml.text.eval_held_out` | [[adr-0014-what-a-fact-check-proves]] |
| `regional_search.md` | `python -m ml.text.eval_regional_search` | [[adr-0013-search-in-english-too]] |

`eval_true_claims` sends 50 Tamil X-Fact claims rated true through the real API in-process
(2 s apart, needs `GOOGLE_FACTCHECK_API_KEY`). Failed requests are counted separately and left
out of the rate. Last run: 0 called misleading, but 0 got a rating, so wrong matches are untested.

## Smoke runs only

> ⚠️ `make eval` (`scripts/run_eval_suite.py`) writes `eval_summary.md`, `text_summary.md`,
> `fusion_ablation_sample.md`, `image_crossdataset_sample.md` and the latency sample from 8 to
> 12 row fixtures. They test that the code runs, not model quality; do not quote them as results.

## Shared helpers

`ml/common/metrics.py` (per-language macro-F1, fake-class recall), `ml/common/calibration.py`
(temperature scaling and ECE), `ml/common/seed.py` (`set_seed`), and
`ml/explain/eval_explanations.py` (deletion and insertion faithfulness).

## Learned fusion: built, not used

`ml/fusion/` has an early-fusion MLP and a cross-attention model with cached frozen features
and an ablation runner. They were only run on a synthetic 12-row sample: there is no labelled
multimodal data. The API uses the rules in `apps/api/fusion/early.py` instead
([[adr-0001-rating-only-verdict]]).
