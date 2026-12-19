---
title: Request flow (one verification)
type: architecture
created: 2026-12-16
updated: 2026-12-19
sources:
  - code: apps/api/main.py
  - code: apps/api/routers/verify.py
  - code: apps/api/branches/base.py
  - code: apps/api/branches/metadata.py
  - code: apps/api/evidence/claim_extract.py
  - code: apps/api/explain/reasons.py
  - code: apps/api/llm/mm_verifier.py
verified_at: 3ecda39
---

# Request flow (one verification)

The design diagram is in `ARCHITECTURE.md`; its status table says where the running system
differs. This page follows one `POST /v1/verify` through the code. Fields: [[api]]. States:
[[state-machines]].

## Startup

`lifespan` (`apps/api/main.py:64`) loads everything once: the database, the text, image,
consistency and metadata branches, the lexical stance classifier, the FactDrill retriever, the
local image-hash index, two 24-hour LRU caches (256 entries each) and a per-IP rate limiter
(60 requests a minute).

> ⚠️ `/health` reports `models_loaded: true` as soon as startup finishes
> (`apps/api/main.py:95`), whether or not a model folder was found: every branch falls back
> silently (TF-IDF for text, ELA for images, "unavailable" for CLIP). Check the startup log and
> the `model_versions` field of a response, not `/health`, to know what is loaded.

## One request (`apps/api/routers/verify.py:337`)

1. **Validate.** Text normalised to NFC; empty or over `max_text_chars` (5000) is rejected. An
   image must be JPEG, PNG or WebP and at most 5 MB; an `image_url` is fetched with the SSRF guard
   (`_fetch_image_from_url`, `apps/api/routers/verify.py:289`).
2. **Language and cache.** `detect_language` picks the script with the most letters
   ([[verdict-and-evidence]]). The cache key is the salted post hash, SHA-256 of the image, reason language,
   claimed date and `source_url`.
3. **Claims.** `extract_claims` ranks sentences without an LLM and keeps up to three
   (`apps/api/evidence/claim_extract.py:47`). `claims[0]` is the Google search query.
4. **In parallel** (`asyncio.gather`): text branch ([[text-branch]]), image branch
   ([[image-branch]]), caption check ([[consistency-branch]]), metadata branch, evidence
   ([[evidence-index]] plus Google and news), and the reverse-image lookup. A branch that raises
   becomes "unavailable" instead of failing the request (logged by type only, and the result is
   not cached).
5. **Stale image.** Earlier matches of the image are compared with the claimed date.
6. **Optional MM-LLM** when `USE_MM_LLM` is on: Gemini sees only the retrieved evidence, its URLs
   are stripped and only retrieved doc ids are allowed (`apps/api/llm/mm_verifier.py`). It also
   judges the image; it is asked again for up to 30 seconds ([[adr-0011-ai-image-check]]).
7. **Fusion and band.** Rule-based, [[verdict-and-evidence]] and
   [[adr-0001-rating-only-verdict]].
8. **Explain.** Word-removal attribution on the text model, the heatmap, and up to five reasons
   rendered in the user's language from templates (`apps/api/explain/reasons.py:218`).
9. **Persist.** Only the salted hash and the verdict summary are stored ([[storage-and-security]]),
   then the response is cached.

The **metadata branch** scores a given `source_url`: 0.85 on an allowlisted domain, 0.35 for a
link shortener, 0.55 otherwise (`apps/api/branches/metadata.py:25`).

> ⚠️ A repeated post returns the cached response for 24 hours (`apps/api/routers/verify.py:596`),
> including its old Google results. To re-test a post after a code or index change, restart the
> API or change the post.

> ⚠️ Do not key the cache on the image's dHash: an edited copy, or the same picture with another
> camera date, has the same dHash and would get the first picture's result.

> ⚠️ `extract_claims` must split the post before collapsing its spaces, because a line break ends a
> sentence. Otherwise a "Breaking news" line joins the claim and the fact-check is not matched.

> ⚠️ A result is **not** cached when the Google search failed or has no key, when our own index search or a
> model crashed, when saving it failed, when a rating counts but Gemini did not say it fits the post
> ([[adr-0012-same-claim-check]]), or when a rated fact-check's page
> could not be checked. Unless another rating decided the verdict, the retrieval branch is then
> `unavailable`. `lookup_google_factcheck` raises `FactCheckUnavailableError` for this: never turn
> it back into an empty list, or one outage hides a fact-check for 24 hours.
