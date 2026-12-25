# Pramaan

**Pramaan** (Hindi/Marathi: *"proof, evidence"*) is a Chrome Extension (MV3) and FastAPI backend that verifies social-media posts across text, image, and metadata in **Marathi, Hindi, Tamil, Bengali, and English**, returning a `0–100` veracity score, plain-language reasons, and validated credible source links.

## Documentation

- [PRD.md](PRD.md) — Product requirements, user flows, metrics, and scope
- [ARCHITECTURE.md](ARCHITECTURE.md) — Monorepo layout, data flow, and tech stack
- [DESIGN_SYSTEM.md](DESIGN_SYSTEM.md) — Visual tokens, typography, components, and accessibility
- [AGENTS.md](AGENTS.md) — Engineering standards, security boundaries, and commands
- [docs/IMPLEMENTATION_PLAN.md](docs/IMPLEMENTATION_PLAN.md) — Phased roadmap, with a status table of what is built
- [docs/index.md](docs/index.md) — Project wiki: request flow, each branch, API and configuration reference, setup, and reading routes
- [docs/decisions/](docs/decisions/) — Decision records (ADR-0001 to ADR-0016) and [known defects](docs/decisions/known-defects.md): why the running system differs from the design, and its open bugs
- [docs/report/FINAL_REPORT.md](docs/report/FINAL_REPORT.md) and [docs/report/ERROR_ANALYSIS.md](docs/report/ERROR_ANALYSIS.md) — Measured results and failure cases
- [docs/artifacts.md](docs/artifacts.md) — Where models, indexes and datasets live and how to rebuild them

## Quickstart

### Backend (FastAPI)

```bash
python -m venv .venv
# Linux/macOS: source .venv/bin/activate
# Windows PowerShell: .venv\Scripts\Activate.ps1
pip install -r requirements-dev.txt
cp .env.example .env
uvicorn apps.api.main:app --reload --port 8000 --no-proxy-headers
```

### Extension (Chrome MV3)

```bash
cd apps/extension
npm ci
npm run build
```

Load `apps/extension/dist` as an unpacked extension in `chrome://extensions`.

## Models and evidence

The API runs without any of this: with `models/` or `retrieval/index/` missing it falls back to a
smoke-data text classifier and an empty evidence index.

```bash
pip install -r requirements-ml.txt   # for a GPU, install the CUDA build of torch 2.5.1
```

Put the base models in `models/pretrained/` (`xlm-roberta-base`, `multilingual-e5-base`,
`vit-base-patch16-224`, `clip-ViT-B-32-multilingual-v1`, `clip-ViT-B-32`; also `muril-base-cased`
and `mDeBERTa-v3-base-mnli-xnli` to repeat the comparisons) and the datasets in `data/raw/`
(`xfact/`, `factdrill/`, `casia_v2/`). All of these are git-ignored; sources are in
[docs/artifacts.md](docs/artifacts.md). FactDrill and the CASIA copy state no licence: research
use only, do not redistribute.

```bash
# 1. Prepare data
python -m ml.text.prepare --xfact
# 2. Train the writing-style model (writes models/style_xlmr and its calibration.json)
python -m ml.text.train --config ml/text/configs/style_xlmr.yaml
# Optional comparison: TF-IDF baseline, MuRIL, then the table
python -m ml.text.train --config ml/text/configs/style_xlmr.yaml --baseline-only
python -m ml.text.train --config ml/text/configs/style_muril.yaml
python -m ml.text.compare
# 3. Build the evidence index and measure it
python -m retrieval.factdrill
python -m retrieval.factcheck_feed         # optional: Google's fact-check file, searched by meaning
python -m ml.text.eval_evidence --retrieval
python -m ml.text.eval_evidence --stance
# 4. Images: TruFor finds edited photos (non-profit licence; about 250 MB from a slow server)
python -m ml.image.trufor
# Our earlier image model (writes models/image_vit, not used by the app) and the image-caption check
python -m ml.image.prepare_casia
python -m ml.image.train_casia            # --eval-only re-measures a trained model
python -m ml.image.gradcam_pointing       # does the heatmap point at the edit?
python -m ml.consistency.factdrill_pairs   # downloads ~200 public images, 1 request a second
python -m retrieval.image_index            # fact-checked images for the reused-image check
# 5. Explanation comparison (SHAP library, LIME, word removal)
python -m ml.explain.compare_xlmr
# 6. True claims through the live pipeline (needs GOOGLE_FACTCHECK_API_KEY)
python -m ml.text.eval_true_claims
```

A live demo needs `GOOGLE_FACTCHECK_API_KEY` in `.env`. Tested demo posts and steps:
[docs/operations/demo.md](docs/operations/demo.md).

`config/models.yaml` (`text.model_dir`, `retrieval.embedder`) says what the API loads; each
response's `model_versions` says what actually ran.

### What is measured, and what is not

| Part | Measured | Meaning |
|---|---|---|
| Evidence search | Whole claim text: Recall@5 0.837, Recall@1 0.607. First sentence only: Recall@5 0.525, Recall@1 0.343 ([results](docs/results/retrieval_factdrill.json)) | How often a claim's own fact-check is in the top 5 (or first) of 22,371 FactDrill documents, on 2,000 sampled claims in the fact-checker's wording, so optimistic for real posts. 48% of own fact-checks clear the similarity cut-off for a first sentence, against 95% for the whole text. The app shows at most 3 stored fact-checks above that cut-off, and they are often about other stories |
| Agreement model (NLI) | **Gate failed** ([results](docs/results/stance_eval.json)) | It could not reliably tell whether a fact-check refutes a post, so it is not used. Matches are shown as "related" and do not change the verdict |
| Writing-style model | **Weak**: macro-F1 0.58, chance 0.50 ([comparison](docs/results/text_style_comparison.md)) | Calls 33% of real test claims misleading, and is no better overall than TF-IDF. Shown as experimental with its highlighted words; **no effect on score, band or reasons** |
| Marathi target | Not measured on the PRD gold set; on 87 X-Fact claims (all misleading) recall is 0.575, below 0.75 ([comparison](docs/results/text_style_comparison.md)) | False alarms in Marathi are not measured |
| Hindi / other language targets | **Not met or not measurable** | Hindi, Marathi and Bangla X-Fact data has almost no true claims, so no macro-F1 for them |
| Final 0-100 score | **Not measured** | It comes from hand-set rules, not a trained or calibrated model |
| Edited photos ([TruFor](https://github.com/grip-unina/TruFor), GRIP-UNINA, CVPR 2023; not our model) | On 38 ordinary photos: 27 pasted and 24 copied edits caught, 1 real photo wrongly flagged | Small test with edits we made, and the threshold was chosen on it. On careful CASIA edits it never saw it caught 65 of 150. Non-profit licence |
| Our earlier image model (ViT), no longer used | Accuracy 0.781, macro-F1 0.753 on held-out CASIA v2; **no better than the ELA baseline** (0.781 / 0.753) ([results](docs/results/image_casia.md)) | On the same 38 ordinary photos it wrongly flagged 13 real ones. Its heatmap pointed at the edit no more often than chance ([results](docs/results/gradcam_casia.md)) |
| Image-caption match (CLIP) | ROC-AUC 0.85 (95% CI 0.79-0.91) for en, hi and mr together; en 0.96, hi 0.83, mr 0.76 (0.59-0.90); ta 0.39 (no better than chance); Bengali untested ([results](docs/results/clip_factdrill.md)) | About 20 images per language, with fact-checkers' headlines, which is easier than real posts. The app checks only en, hi, mr (chosen from these results, so optimistic); there it catches 64% of mismatches and flags 10% of matched pairs |
| Explanations | Similar deletion drop for word removal, LIME and the SHAP library, but word removal's insertion gain is about 25-30% lower; it is 4 to 26 times faster ([results](docs/results/explain_xlmr.md)) | 60 claims, no confidence intervals. The app uses word removal for speed. No user study was done |
| Fusion | **Not trained** | No labelled text-and-image data was found; the score comes from rules. Files named `*_sample*`, `eval_summary.md` and `text_summary.md` in `docs/results/` are smoke tests on tiny or synthetic samples |

Only a fact-checker's rating (Google Fact Check, or a labelled stored document) can mark a post as
supported or contradicted. News reports and unrated fact-checks are shown as "related" and never
move the verdict, a post whose matching sentence contains a recognised denial word is not given the
checked rumour's rating (some forms are missed; see `docs/report/ERROR_ANALYSIS.md`, EA-14),
and ratings that disagree read "uncertain". **Without a Google Fact Check API key
(`GOOGLE_FACTCHECK_API_KEY`) nearly every post reads "uncertain".** Besides ratings, only two things
lift that: an attached image found to be reused from an earlier date, or the optional MM-LLM
finding the image AI-generated or manipulated (if the news itself is supported, the post reads
"uncertain" and says the image looks fake). The local tampering check does not.

**Known false alarm:** a rating for a different claim that shares most of the post's words can still set
the verdict. A Google rating counts only if its checked claim covers half the content words of the post's
first claim sentence (the text that is searched), and at least two of them; that stopped ratings of fake landing videos, but "Chandrayaan-3 landed on the Moon's
south pole" (true) still scores 28 from a BOOM rating of "China was first to land on the south pole".
See `docs/report/ERROR_ANALYSIS.md`, EA-21. On 50 true Tamil claims none was called misleading, but none
got a rating either, so that test says little ([results](docs/results/true_claims_live.md)).

Link checks accept HTTP 403 only for ratings from Google Fact Check, because some fact-checkers (BOOM)
block every automated check; a missing page is still rejected. This relaxes the PRD's "HTTP 200" rule
(FR3), with the team's approval.
