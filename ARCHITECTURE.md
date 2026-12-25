# ARCHITECTURE.md — Pramaan

## Status: design versus what runs (2026-12-24)

The rest of this document is the **design**. The running system differs in these places; the
measured results are in the README and [docs/report/FINAL_REPORT.md](docs/report/FINAL_REPORT.md).

| Design | What runs today |
|---|---|
| Text branch: XLM-R gives `p_fake_text` that feeds the score | XLM-R fine-tuned on X-Fact claims (macro-F1 0.58, chance 0.50), loaded from `models/style_xlmr`. Shown as experimental with highlighted words, **weight 0 in the score** |
| Image branch: ViT + ELA + EXIF | TruFor (pretrained, `models/trufor`, flags at 0.90) with ELA, EXIF, dHash and the file's own "made with AI" label. Our ViT fine-tuned on CASIA v2 was no better than the ELA baseline and is not used ([ADR-0016](docs/decisions/adr-0016-trufor-finds-edits.md)). AI-generated images are judged by the optional Gemini check |
| Consistency: multilingual CLIP | Loaded from `models/pretrained/clip-*`; measured only for en, hi, mr (Tamil no better than chance, Bengali untested), so a Tamil or Bengali caption is compared in English when Gemini translates it; threshold from `config/thresholds.yaml` |
| Evidence: LaBSE, FAISS, NLI stance | `multilingual-e5-base` over 22,371 FactDrill fact-checks (FAISS or NumPy). The NLI stance model **failed its test** and is not used: stored fact-checks are shown as "related" and are not judged |
| Stance for live results | Decided only by a fact-checker's rating; news and unrated fact-checks are "related". Reused images are matched against 158 fact-checked FactDrill images |
| Fusion: learned early-fusion MLP or cross-attention, then calibration | Hand-set rules in `apps/api/fusion/early.py`. The learned fusion code in `ml/fusion/` exists and is tested on synthetic data but is not used at run time. The score is not calibrated |
| Explain: SHAP/LIME, Grad-CAM | Word-removal attribution (similar deletion drop to LIME and the SHAP library, lower insertion gain, much faster) and TruFor's edit map, shown only on a photo it flags (its peak was in the edit in 100 of 120 test photos); an error-level map without TruFor |

How a verdict is decided, and the traps in it, are on the wiki page
[verdict-and-evidence](docs/subsystems/verdict-and-evidence.md). One request through the code:
[request-flow](docs/architecture/request-flow.md). Why each departure from this design was made:
the decision records in [docs/decisions/](docs/decisions/), listed in [docs/index.md](docs/index.md).

## 1. System overview

```
┌──────────────────────┐   HTTPS/JSON    ┌─────────────────────────────────────────────┐
│ Chrome extension MV3 │ ──────────────▶ │ FastAPI backend                             │
│  content script      │  POST /verify   │  ┌─────────┐ ┌─────────┐ ┌──────────────┐   │
│  popup/side panel    │ ◀────────────── │  │ Text    │ │ Image   │ │ Metadata     │   │
└──────────────────────┘  result JSON    │  │ XLM-R   │ │ ViT+ELA │ │ EXIF/date/   │   │
                                         │  │ mBERT   │ │ +CLIP   │ │ source rules │   │
                                         │  └────┬────┘ └────┬────┘ └──────┬───────┘   │
                                         │       │      parallel           │           │
                                         │  ┌────▼───────────▼─────────────▼───────┐   │
                                         │  │ Fusion (early / cross-attention)     │   │
                                         │  └────┬─────────────────────────────────┘   │
                                         │       │            ┌──────────────────────┐ │
                                         │  ┌────▼────────┐   │ Evidence engine      │ │
                                         │  │ Calibrate → │◀──│ claim → embed →FAISS │ │
                                         │  │ score+bands │   │ + live fact-check API│ │
                                         │  └────┬────────┘   │ + reverse image      │ │
                                         │       │            └──────────────────────┘ │
                                         │  ┌────▼───────────────┐ ┌─────────────────┐ │
                                         │  │ Explain (SHAP/LIME,│ │ Optional MM-LLM │ │
                                         │  │ Grad-CAM, reasons) │ │ verifier (flag) │ │
                                         │  └────────────────────┘ └─────────────────┘ │
                                         └───────────────┬─────────────────────────────┘
                                                         │
                          ┌──────────────────────────────┼──────────────────────┐
                          ▼                              ▼                      ▼
                    SQLite/Postgres               FAISS index + corpus     Object/file store
                    (feedback, cache)             (fact-checks, news)      (model weights, heatmaps)

Offline:  scraper/ → data/raw → clean+annotate → data/gold → ml/ training → models/ → W&B
          retrieval/ builder → corpus.jsonl → embeddings → FAISS index
```

## 2. Tech stack

| Layer | Choice | Notes |
|---|---|---|
| Language | Python 3.11, TypeScript 5 | |
| ML | PyTorch 2.x, HF Transformers, `sentence-transformers`, `open_clip` / multilingual CLIP | |
| Text models | `xlm-roberta-base` (primary), `bert-base-multilingual-cased` (baseline) | `muril` as optional Indic comparison |
| Image | ViT (`google/vit-base-patch16-224`), ELA via Pillow/OpenCV, EXIF via `exifread`/Pillow | |
| Consistency | Multilingual CLIP (`sentence-transformers/clip-ViT-B-32-multilingual-v1` or `xlm-roberta`-based mCLIP) | Confirm Indic coverage in eval |
| Retrieval embedder | LaBSE or `multilingual-e5-base` | |
| Vector DB | FAISS (`IndexFlatIP` / HNSW) | |
| Explainability | SHAP, LIME, Captum, pytorch-grad-cam | |
| Optional MM-LLM | Gemini (or any vision-capable LLM) behind `USE_MM_LLM` | Grounded on retrieved evidence only |
| Backend | FastAPI, Uvicorn, Pydantic v2, `httpx`, `tenacity` | |
| DB | SQLite (dev), PostgreSQL 16 (prod), SQLAlchemy 2 + Alembic | |
| Cache | In-process LRU + SQLite table; Redis optional | |
| Extension | Chrome MV3, Vite, React 18, TypeScript, Tailwind w/ tokens | |
| i18n | `i18next` (extension), `babel`/JSON (backend reason templates) | |
| Auth | None for users (v1). Admin review page uses a single bearer token from env | |
| Payments / email | Not used | |
| Analytics | None by default (privacy). Optional anonymous latency/error counters via Prometheus endpoint | |
| Experiments | Weights & Biases | |
| CI/CD | GitHub Actions; Docker; deploy to Render / Railway / HF Spaces / Cloud Run | |

## 3. Project structure

```
pramaan/
├─ AGENTS.md  PRD.md  DESIGN_SYSTEM.md  ARCHITECTURE.md  README.md  Makefile
├─ .github/        workflows/ci.yml, PULL_REQUEST_TEMPLATE.md, ISSUE_TEMPLATE/, CODEOWNERS
├─ .agent/         rules/, workflows/   (Antigravity project config)
├─ apps/
│  ├─ api/
│  │  ├─ main.py            app factory, lifespan (load models once)
│  │  ├─ routers/           verify.py, feedback.py, health.py, admin.py
│  │  ├─ schemas/           Pydantic request/response (source of truth for types)
│  │  ├─ branches/          text.py, image.py, consistency.py, metadata.py
│  │  ├─ fusion/            early.py, cross_attention.py, calibrate.py
│  │  ├─ evidence/          claim_extract.py, retrieve.py, live_lookup.py, stance.py, link_check.py, reverse_image.py
│  │  ├─ explain/           text_shap.py, text_lime.py, gradcam.py, reasons.py
│  │  ├─ llm/               mm_verifier.py (flagged)
│  │  ├─ core/              config.py, logging.py, security.py (SSRF guard), cache.py, lang.py
│  │  └─ db/                models.py, session.py, migrations/
│  └─ extension/
│     ├─ manifest.json
│     └─ src/ background/  content/  popup/  components/  lib/api.ts  i18n/  styles/tokens.css  types/
├─ ml/
│  ├─ common/       seed.py, metrics.py, calibration.py, data utils
│  ├─ text/         dataset.py, train.py, eval.py, configs/
│  ├─ image/        vit_train.py, ela.py, eval_crossdataset.py
│  ├─ consistency/  clip_score.py, cosmos_eval.py, synth_ooc.py (synthetic out-of-context pairs)
│  ├─ fusion/       build_features.py, train_fusion.py, ablations.py
│  ├─ explain/      eval_explanations.py
│  └─ notebooks/    Colab/Kaggle notebooks (thin wrappers)
├─ retrieval/       build_corpus.py, embed.py, build_index.py, eval_retrieval.py
├─ scraper/
│  ├─ sources/      factcheck_sites.py (BOOM, Alt News, Factly, Newschecker, Vishvas News…), reddit.py, youtube.py, telegram.py, mastodon_bluesky.py
│  ├─ pipeline/     dedupe.py, lang_filter.py, pii_hash.py, annotate_export.py
│  └─ README.md     legal/ethics + usage
├─ data/            raw/ interim/ gold/ (gitignored) + cards/ + samples/ (tiny, committed)
├─ config/          models.yaml, thresholds.yaml, sources.yaml, languages.yaml
├─ docs/            IMPLEMENTATION_PLAN.md, datasets.md, artifacts.md, decisions/, results/, report/
├─ tests/           unit/, integration/, e2e/
├─ docker/          api.Dockerfile, docker-compose.yml
└─ requirements.txt  requirements-dev.txt
```

## 4. Data flow

**Request: `POST /v1/verify`** (multipart: `text`, `image?`, `meta` JSON)

1. **Validate & normalise** — size/type limits, Unicode NFC, language ID (`fasttext lid` / `langdetect`), strip tracking params from URL.
2. **Fan-out in parallel**
   - *Text branch*: tokenizer → XLM-R → `p_fake_text`, token attributions (lazy).
   - *Image branch*: ViT → `p_manip`; ELA map; EXIF dump; pHash.
   - *Consistency*: mCLIP(text, image) → cosine; low similarity → mismatch signal.
   - *Metadata*: rule features — claimed date vs EXIF date, source/account age, domain reputation, URL patterns.
   - *Evidence*: claim extraction (LLM-free: sentence ranker; or MM-LLM if enabled) → embed → FAISS top-k → live lookup (Google Fact Check Tools API, news RSS/search restricted to allowlist) → dedupe → stance classification → link check.
   - *Reverse image / stale-image*: pHash against fact-check image index + reverse-image API → earliest-seen date and source. Compare with claimed date.
3. **Fusion** *(design; today a rule-based combiner, see Status)* — features `[text_emb, image_emb, clip_sim, meta_feats, evidence_stats]` → early fusion MLP or cross-attention block → logits.
4. **Calibration** *(design; today the score is not calibrated, see Status)* — temperature scaling/isotonic → probability → `score = round(100 × P(credible))`; apply evidence gate (insufficient evidence → Uncertain cap).
5. **Explain** — top tokens (SHAP/LIME), Grad-CAM for ViT, reason templates populated from flags (e.g. `STALE_IMAGE`, `LOW_CLIP_SIM`, `NO_SUPPORTING_SOURCES`), localised.
6. **Optional MM-LLM** — given post + retrieved evidence snippets only, returns structured JSON (`claim`, `supported?`, `rationale`); cross-checked against the classifier; disagreement widens uncertainty. Never allowed to introduce new URLs.
7. **Respond** — JSON per `schemas/VerifyResponse`; heavy explanations streamed via `GET /v1/verify/{id}/explain` if > 2 s.

**Feedback**: `POST /v1/feedback` → DB `feedback` (status=`pending`) → admin review → `approved` → `ml/` export script appends to training set → retrain → new model version in `config/models.yaml`.

**Training**: `data/` → `ml/*/train.py` → W&B run → weights to HF Hub/Drive → referenced in `config/models.yaml` (not committed).

## 5. Database & storage

| Store | Content |
|---|---|
| Postgres/SQLite `verifications` | id, post_hash (salted SHA-256), lang, score, band, model_versions, created_at — **no raw post text** |
| `feedback` | id, verification_id, user_label, note, status (pending/approved/rejected), reviewer, created_at |
| `evidence_cache` | url_hash, status_code, title, publisher, checked_at (TTL 24 h) |
| `corpus_docs` | doc_id, source, url, lang, title, text, published_at, label (if fact-check) |
| FAISS index files | `retrieval/index/*.faiss` + id map (artifact, not in git) |
| Model weights | HF Hub / Drive; local `models/` gitignored |
| Datasets | `data/` gitignored; dataset cards + ≤1 MB samples committed |
| Heatmaps | Generated on demand, kept in memory/temp, not persisted |

## 6. External services

| Service | Purpose | Fallback |
|---|---|---|
| Google Fact Check Tools API | Existing fact-checks for a claim | Local FAISS corpus only |
| News search (NewsAPI / GNews / RSS of allowlisted outlets) | Credible, current reporting | RSS only |
| Reverse image (Google Vision Web Detection, TinEye or Bing Visual Search — pick one in Phase 5) | First-seen date, earlier appearances | pHash vs local fact-check image index |
| Wayback Machine availability API | Archive date evidence | Skip |
| Gemini (multimodal LLM) | Optional verifier/claim extractor | Disabled |
| HuggingFace Hub | Model/dataset hosting | Google Drive |
| Weights & Biases | Experiment tracking | TensorBoard |
| Public social sources for scraping (Reddit API, YouTube Data API, public Telegram channels, Mastodon/Bluesky APIs, fact-check sites) | Dataset building | Existing datasets |

All keys server-side via env. Every call has a timeout, retry with backoff, and circuit breaker; failures degrade gracefully (partial result).

## 7. Deployment

- **Dev:** `docker compose -f docker/docker-compose.yml up` (api + postgres, without models); extension loaded unpacked.
- **Demo/prod:** API container on Render / Railway / Cloud Run (CPU) or HF Spaces with GPU for demo day; Postgres managed (Neon/Supabase free tier) or SQLite volume for demo.
- **Extension:** zipped build uploaded as release artifact; Chrome Web Store submission optional.
- **Config:** env vars via platform secrets; `config/*.yaml` baked into the image.
- **CI/CD:** GitHub Actions — lint → test → build images → (on tag) publish extension zip + deploy API.
- **Model serving size:** use `xlm-roberta-base`, ONNX/int8 quantisation if CPU latency exceeds P1/P2.

## 8. Scalability notes

- **Latency:** parallel branches (`asyncio.gather` + threadpool); lazy explanations; early return of fast branches via SSE if needed.
- **Caching:** hash(text+image pHash) → result for 24 h; embedding cache; link-check cache.
- **Queues (future):** Celery/RQ + Redis for heavy explanations and re-indexing.
- **Batch inference:** micro-batching for text branch under load.
- **Index growth:** HNSW/IVF-PQ when corpus > ~1 M docs; nightly corpus refresh job.
- **Monitoring:** structured JSON logs, `/metrics` (Prometheus), Sentry optional, per-branch latency and failure rate, drift monitor (language mix, score distribution).
- **Rate limiting:** per-IP (slowapi) to protect API and external quotas.
- **Model lifecycle:** versioned models in `config/models.yaml`; shadow-evaluate new versions on the gold set before switching.
- **Future:** Telugu/Kannada/Malayalam, video keyframe analysis, WhatsApp/Telegram bot.
