---
title: HTTP API
type: reference
created: 2026-12-16
updated: 2027-01-01
sources:
  - code: apps/api/routers/verify.py
  - code: apps/api/routers/feedback.py
  - code: apps/api/routers/health.py
  - code: apps/api/routers/admin.py
  - code: apps/api/schemas/verify.py
verified_at: 9a162ba
---

# HTTP API

The Pydantic models in `apps/api/schemas/verify.py` are the source of truth; the extension's
types are a hand-written copy ([[extension]]). Interactive docs: `http://localhost:8000/docs`.

| Method and path | Body | Returns |
|---|---|---|
| `POST /v1/verify` | form: `text`, `image` (file), `image_url`, `meta` (JSON string). Text or a picture is required. With both, the file is checked and the address is used to search for fact-checks | `VerifyResponse` |
| `GET /v1/verify/{verification_id}/explain` | - | `ExplanationData` from the cache |
| `POST /v1/feedback` | `FeedbackRequest` JSON | `FeedbackResponse` |
| `GET /health` | - | `HealthResponse` (status, version, `models_loaded`, `use_mm_llm`) |
| `GET /v1/admin/feedback` | bearer token | feedback queue |
| `POST /v1/admin/feedback/{feedback_id}/review` | bearer token, approve or reject | updated item |

## `meta` (`VerifyMeta`)

Optional: `source_url`, `author`, `claimed_date`, `platform`, and `ui_lang` (language of the
reasons; defaults to the detected language).

## `VerifyResponse`

| Field | Meaning |
|---|---|
| `verification_id` | id for the explain and feedback calls |
| `detected_lang` | en, hi, mr, ta or bn |
| `image_text` | the words read from the picture when the post had no text, else null ([[adr-0019-words-in-a-picture]]) |
| `score`, `band` | 0-100 and one of false, likely_false, uncertain, likely_credible, credible |
| `insufficient_evidence` | true when no rating decided it ([[adr-0002-unrated-score-clamp]]) |
| `branches` | score, status and summary per branch |
| `reasons` | 1 to 5 reasons, each with an `id` and localised text |
| `evidence` | up to 5 link-checked sources with `stance` supports, contradicts or related |
| `wikipedia` | one sentence from Wikipedia with `title`, `url`, `date` of the version, `translation` (by AI, into `lang`; empty for English or when it failed), or null. Never part of the score ([[adr-0021-wikipedia-and-picture-search]]) |
| `explanations` | highlighted words, heatmap PNG and alt text, earlier-image comparison |
| `model_versions` | what was actually loaded; check this, not `/health` ([[request-flow]]) |
| `latency_ms`, `is_stub` | timing; `is_stub` is false for every real response |

Errors: 411 for a POST without `Content-Length`, 413 for a body, text or image over the limit, 422 for a post
with neither text nor picture or an invalid `meta`, 415 for an image labelled as another type than JPEG, PNG or WebP, or one that is damaged,
over 20 megapixels or not really one of those types, or for a post without text whose `image_url` cannot be loaded, 429 from the rate limiter (20 a minute per client, shared by
`/v1/verify` and `/v1/feedback`), 404 when an explanation is no longer cached.

`/v1/feedback` answers 404 for a `verification_id` that was neither saved nor shown in the last 24 hours (the
explanation cache). The admin calls answer 401 without a
bearer token, 403 for a wrong one (and for every token while `ADMIN_BEARER_TOKEN` is the example value), and
409 when the item was already reviewed. A POST that a browser sends from an unknown website gets 403, and 422 replies
do not repeat the input.

> ⚠️ An `image_url` that cannot be downloaded gives no error when the post has text: it is checked without the picture
> and the image branch says "No image attached".

> ⚠️ Changing a field here changes the extension: ask before changing the API schema
> (`AGENTS.md`), then run `make types` and update the
> hand-written types.
