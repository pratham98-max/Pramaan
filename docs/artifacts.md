# Pramaan Models, Indexes and Datasets

None of these are in git. All live inside `Pramaan/` in git-ignored folders. Sizes are as seen on
the development laptop (2026-12-15).

## Base models (`models/pretrained/`, about 3.6 GB)

| Folder | Source | Used for |
|---|---|---|
| `xlm-roberta-base` | huggingface.co/xlm-roberta-base | Style model (the one the app loads) |
| `muril-base-cased` | huggingface.co/google/muril-base-cased | Comparison run only (it did not learn) |
| `multilingual-e5-base` | huggingface.co/intfloat/multilingual-e5-base | Evidence search embeddings |
| `mDeBERTa-v3-base-mnli-xnli` | huggingface.co/MoritzLaurer/mDeBERTa-v3-base-mnli-xnli | NLI stance test only; **not used** by the app |
| `vit-base-patch16-224` | huggingface.co/google/vit-base-patch16-224 | Base for the image tampering model |
| `clip-ViT-B-32-multilingual-v1`, `clip-ViT-B-32` | huggingface.co/sentence-transformers | Image-caption match (text and image towers) |

## Trained and built artifacts

| Path | What | Rebuild |
|---|---|---|
| `models/style_xlmr/` (4.2 GB with checkpoints) | Style model plus `calibration.json`. The app loads this (`config/models.yaml`, `text.model_dir`) | `python -m ml.text.train --config ml/text/configs/style_xlmr.yaml` |
| `models/style_muril/`, `models/style_muril_zenodo/` (3.6 GB each) | Earlier comparison runs. Safe to delete; the results are in `docs/results/` | - |
| `retrieval/index/` (229 MB) | 22,371 FactDrill documents with e5 embeddings | `python -m retrieval.factdrill`. Stop the API first and do not run two builds at once: the documents, vectors and metadata are written as separate files, so an interrupted or overlapping build can leave a mix of runs. If a build is interrupted, run it again before starting the API |
| `retrieval/index/feed/` | 28,369 rated claims from Google's fact-check file (optional) | `python -m retrieval.factcheck_feed`, then restart the API |
| `retrieval/index/image_hashes.jsonl` | 162 fact-checked image hashes for the reused-image check (only links on the evidence allowlist) | First `python -m ml.consistency.factdrill_pairs` (downloads the images to `data/raw/clip_eval/images/`), then `python -m retrieval.image_index`; check that it prints about 160 entries, then restart the API. **`factdrill_pairs` also re-scores CLIP and overwrites `docs/results/clip_factdrill.json` and `.md` with the new sample**: restore them with `git checkout -- docs/results/clip_factdrill.json docs/results/clip_factdrill.md` unless you mean to publish new results |
| `data/interim/casia/` | CASIA v2 split into train, val and test folders (the demo's two test images are here) | `python -m ml.image.prepare_casia` (needs the CASIA v2 download; see the README) |
| `models/trufor/` (275 MB) | TruFor, the edited-photo detector the app uses, by GRIP-UNINA. **Licence: non-profit use only, credit required** | `python -m ml.image.trufor` (the authors' server is slow: allow up to an hour), then restart the API |
| `models/image_vit/` | Our earlier image tampering model, not used by the app (top-level weights; `checkpoint-*` can be deleted) | `python -m ml.image.prepare_casia`, then `python -m ml.image.train_casia` |

Checkpoint folders inside `models/style_*` can be deleted to save disk; the final weights sit at
the top of each folder.

## Datasets (`data/raw/`, about 515 MB)

| Folder | Source | Licence | Used for |
|---|---|---|---|
| `xfact/` | huggingface.co/datasets/utahnlp/x-fact | MIT | Style-model training and testing |
| `factdrill/` | zenodo.org/records/5854856 | Not stated: research use only, do not redistribute | Evidence corpus |
| `zenodo_indic/` | zenodo.org/records/11408513 | CC-BY-4.0 | Tried and rejected (label leak); kept for the report |
| `banfakenews2/` | huggingface.co/datasets/hrshihab/BanFakeNews-2.0 | Apache-2.0 | Tried and rejected; kept for the report |
| `casia_v2/` (3.3 GB) | huggingface.co/datasets/KhangTruong/Casia-v2.0 | Not stated: research use only | Image model; prepared copies in `data/interim/casia/` |
| `factcheck_feed/` (210 MB) | storage.googleapis.com/datacommons-feeds/factcheck/latest/data.json | Not found on the pages we checked: do not redistribute, confirm before a public release | Extra fact-checks, searched by meaning |
| `clip_eval/` | 160 images fetched from FactDrill fact-check pages | Publishers' copyright: do not redistribute | Image-caption test and the reused-image index |

Prepared splits go to `data/interim/` (also ignored). Details: [datasets.md](datasets.md).

## Keys (never committed)

`GOOGLE_FACTCHECK_API_KEY`, `NEWS_API_KEY`, `GEMINI_API_KEY` and others go in `Pramaan/.env`; see
`.env.example`. Without the Google Fact Check key nearly every post reads "uncertain".
