---
title: Configuration (YAML files and environment variables)
type: reference
created: 2026-12-16
updated: 2026-12-25
sources:
  - code: apps/api/core/config.py
  - code: config/thresholds.yaml
  - code: config/models.yaml
  - code: config/sources.yaml
  - code: config/languages.yaml
  - code: .env.example
verified_at: 10e719b
---

# Configuration (YAML files and environment variables)

Settings load once from `.env` and the four YAML files in `config/` (`apps/api/core/config.py`).
Restart the API after changing any of them.

## `config/thresholds.yaml`

| Key | Value | Used for |
|---|---|---|
| `bands.<band>.min/max` | 0-19 false, 20-39 likely_false, 40-59 uncertain, 60-79 likely_credible, 80-100 credible | score to band |
| `evidence_gate.min_evidence_count` | 1 | nothing: the code never reads it; one rating is always enough |
| `evidence_gate.uncertain_score_cap` | 59 | [[adr-0002-unrated-score-clamp]] |
| `stale_image.stale_days` | 30 | earlier match this much older than the claimed date is stale |
| `consistency.min_similarity` | 0.2127 | [[adr-0007-clip-languages]] |
| `consistency.languages` | en, hi, mr | matched as written; other languages in English ([[adr-0015-captions-in-english]]) |
| `limits.max_text_chars` | 5000 | nothing: the real limit is `max_text_chars` in `apps/api/core/config.py:49` |
| `retrieval.min_similarity` | 0.8467 | e5 cut-off ([[evidence-index]]) |

Code constants that are not in YAML: `EDIT_FLAG_THRESHOLD` 0.90 in `apps/api/branches/image.py`
and `RATING_MIN_OVERLAP` 0.5 / `RATING_MIN_SHARED_WORDS` 2 in `apps/api/evidence/live_lookup.py`.

## Other YAML files

- `config/models.yaml`: model folders (`text.model_dir`, `consistency.text_model` and
  `image_model`, the retrieval embedder, the optional LLM) and the `version` shown by `/health`.
- `config/sources.yaml`: the evidence **allowlist**. Ask before changing it (`AGENTS.md`).
- `config/languages.yaml`: the five supported languages. Loaded, but nothing reads it.

## Environment variables (names only; values live in `.env`, never in git)

| Name | Needed for |
|---|---|
| `GOOGLE_FACTCHECK_API_KEY` | fact-checker ratings; without it nearly every post is "uncertain" |
| `NEWS_API_KEY` | news results shown as related |
| `ADMIN_BEARER_TOKEN`, `HASH_SALT` | admin API and post hashing ([[storage-and-security]]) |
| `DATABASE_URL` | SQLite by default |
| `USE_MM_LLM`, `GEMINI_API_KEY` | optional MM-LLM verifier, off by default; sends the post and image to Google ([[adr-0011-ai-image-check]]) |
| `GROQ_API_KEY` | optional backup, asked only when Gemini gives no usable answer; sends the post and image to Groq |
| `REVERSE_IMAGE_API_KEY`, `REVERSE_IMAGE_ENDPOINT` | optional external reverse-image search |
| `CORS_ORIGINS` | allowed web origins |
| `APP_ENV` | any value but `development` or blank refuses to start with the example admin token or salt, or a token under 24 characters ([[storage-and-security]]) |
| `LOG_LEVEL` | nothing yet: read into settings but never used |
| `HF_TOKEN`, `WANDB_API_KEY`, `YOUTUBE_API_KEY` | offline training and scraping only |

> ⚠️ Never print, log or commit a key, and never paste one into a doc page; copy
> `.env.example` to `.env` and fill it locally.

> ⚠️ Delete the `your_..._here` values you do not fill in. They count as real keys, so every search with
> them fails ([[known-defects]], D12).
