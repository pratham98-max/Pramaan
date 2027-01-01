---
title: Request flow (one verification)
type: architecture
created: 2026-12-16
updated: 2027-01-01
sources:
  - code: apps/api/main.py
  - code: apps/api/routers/verify.py
  - code: apps/api/branches/base.py
  - code: apps/api/branches/metadata.py
  - code: apps/api/evidence/claim_extract.py
  - code: apps/api/explain/reasons.py
  - code: apps/api/llm/mm_verifier.py
  - code: apps/api/core/body_limit.py
verified_at: 9a162ba
---

# Request flow (one verification)

The design diagram is in `ARCHITECTURE.md`; its status table says where the running system
differs. This page follows one `POST /v1/verify` through the code. Fields: [[api]]. States:
[[state-machines]].

## Startup

`lifespan` (`apps/api/main.py:85`) loads everything once: the database, the text, image,
consistency and metadata branches (TruFor in the image branch if it was downloaded), the lexical
stance classifier, the FactDrill retriever, Google's fact-check file if it was built with the same
embedder, the local image-hash index, two 24-hour LRU caches (256 entries each) and a per-client rate
limiter (20 requests a minute, for checks and feedback). Unless `APP_ENV` is `development` or blank, it refuses
to start with the example admin token or hash salt, or a token under 24 characters.

> ⚠️ `/health` reports `models_loaded: true` as soon as startup finishes
> (`apps/api/main.py:121`), whether or not a model folder was found: every branch falls back
> silently (TF-IDF for text, ELA for images, "unavailable" for CLIP). Check the startup log and
> the `model_versions` field of a response, not `/health`, to know what is loaded.

## One request (`apps/api/routers/verify.py:617`)

1. **Validate.** Before the body is read, a POST from an unknown website gets 403, a POST without `Content-Length` gets 411 and one over the
   image limit plus 1 MB gets 413 (`apps/api/core/body_limit.py:21`); then the rate limit (429).
   Text normalised to NFC; over `max_text_chars` (5000), or neither text nor image, is rejected. An image must be
   JPEG, PNG or WebP, at most 5 MB and at most 20 megapixels (more limits: [[storage-and-security]]); an `image_url` is fetched from the
   public address that was checked, for each of up to three redirects
   (`_fetch_image_from_url`, `apps/api/routers/verify.py:569`).
2. **Language and cache.** `detect_language` picks the script with the most letters
   ([[verdict-and-evidence]]). The cache key is the salted post hash, SHA-256 of the image, reason language,
   claimed date, `source_url` and `image_url`. A post without text has the hash of its picture as post hash. Only when the cache has no
   answer does Gemini read the words in that picture, for at most 15 s; from there on they are the post's text
   ([[adr-0019-words-in-a-picture]]).
3. **Claims.** `extract_claims` ranks sentences without an LLM and keeps up to three
   (`apps/api/evidence/claim_extract.py:67`). `claims[0]` is the Google search query
   (`apps/api/routers/verify.py:196`). A post not in English also gets this claim translated by
   Gemini, at most once per post ([[adr-0017-english-search-for-every-regional-post]]).
4. **In parallel** (`asyncio.gather`): text branch ([[text-branch]]), image branch
   ([[image-branch]]), caption check ([[consistency-branch]], in English for a language CLIP was not
   measured on, [[adr-0015-captions-in-english]]), metadata branch, evidence ([[evidence-index]],
   Google's search in the post's language and in English, Google's fact-check file, news and RSS, and Google's search
   by picture when the post has a picture address, [[adr-0021-wikipedia-and-picture-search]]),
   and the reverse-image lookup. A branch that raises
   becomes "unavailable" instead of failing the request (logged by type only, and the result is
   not cached).
5. **Stale image.** Earlier matches of the image are compared with the claimed date.
6. **Optional MM-LLM** when `USE_MM_LLM` is on: Gemini sees only the retrieved evidence, its URLs
   are stripped and only retrieved doc ids are allowed (`apps/api/llm/mm_verifier.py`). It also
   judges the image and says what each rated fact-check proves about the post. It is asked again
   for 20 seconds, then Groq for the last 10 ([[adr-0011-ai-image-check]]). A rating counts only if
   it proves the post true or false; without Gemini's answer, only if the post's own words found it
   ([[adr-0014-what-a-fact-check-proves]]).
7. **Fusion and band.** Rule-based, [[verdict-and-evidence]] and
   [[adr-0001-rating-only-verdict]].
   When no rating decided it, Wikipedia is asked for a sentence about the claim (at most 10 s,
   [[adr-0021-wikipedia-and-picture-search]]).
8. **Explain.** Word-removal attribution on the text model, the heatmap (TruFor's edit map, or ELA
   without it), and up to five reasons
   rendered in the user's language from templates (`apps/api/explain/reasons.py:374`).
9. **Persist.** Only the salted hash and the verdict summary are stored ([[storage-and-security]]),
   then the response is cached.

The **metadata branch** scores a given `source_url`: 0.85 on an allowlisted domain, 0.35 for a
link shortener, 0.55 otherwise (`apps/api/branches/metadata.py:25`).

> ⚠️ A repeated post returns the cached response for 24 hours (`apps/api/routers/verify.py:975`),
> including its old Google results. To re-test a post after a code or index change, restart the
> API or change the post.

> ⚠️ Do not key the cache on the image's dHash: an edited copy, or the same picture with another
> camera date, has the same dHash and would get the first picture's result.

> ⚠️ `extract_claims` must split the post before collapsing its spaces, because a line break ends a
> sentence. Otherwise a "Breaking news" line joins the claim and the fact-check is not matched.

> ⚠️ A result is **not** cached when the Google search failed or has no key, when our own index search or a
> model crashed, when Wikipedia or the choice of its sentence failed, when saving it failed, when a rating counts but Gemini did not say it fits the post
> ([[adr-0012-same-claim-check]]), or when a rated fact-check's page
> could not be checked. Unless another rating decided the verdict, the retrieval branch is then
> `unavailable`. `lookup_google_factcheck` raises `FactCheckUnavailableError` for this: never turn
> it back into an empty list, or one outage hides a fact-check for 24 hours.
