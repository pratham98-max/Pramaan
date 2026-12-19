---
title: "Known defects (audit of 2026-12-19)"
type: decision
created: 2026-12-19
updated: 2026-12-19
sources:
  - code: apps/api/routers/verify.py
  - code: apps/api/routers/admin.py
  - code: apps/api/routers/feedback.py
  - code: apps/api/routers/health.py
  - code: apps/api/fusion/early.py
  - code: apps/api/llm/mm_verifier.py
  - code: apps/api/evidence/live_lookup.py
  - code: apps/api/evidence/link_check.py
  - code: apps/api/evidence/reverse_image.py
  - code: apps/api/branches/image.py
  - code: apps/api/core/config.py
  - code: apps/api/core/rate_limit.py
  - code: apps/extension/src/popup/Popup.tsx
  - code: apps/extension/src/lib/api.ts
  - code: requirements.txt
  - code: docker/docker-compose.yml
  - code: docker/api.Dockerfile
  - code: .github/workflows/ci.yml
verified_at: f7f5822
---

# Known defects (audit of 2026-12-19)

**Status:** open, unless listed under "Fixed". *Reproduced* was run against commit `2bb8008`; *read* means
found in the code only. Remove an entry in the commit that fixes it.

## Wrong or misleading results

> ⚠️ **D1 (reproduced, live).** A rating about another story can still call true news false. "NASA
> Perseverance rover landed on Mars" scores 24 from fact-checks of fake rover videos. The AI sets such
> ratings aside only when it says "insufficient" at 0.8 or more, and its confidence on these varies: it
> gave 0.5 here, and 1.0 then 0.0 for one claim on two runs. Asking it directly "is this fact-check about
> the same claim?" would be more reliable than reading meaning into that number.

### Fixed on 2026-12-19

The AI overruling a fact-checker, crashes cached for 24 hours, results lost to a database error, a missing
Google key shown as "no evidence", confirmed news made false by an old photo, long AI answers thrown away,
and the popup mixing two posts. D2 to D8 were these.

> ⚠️ Do not remove `mm_cleared` in `apps/api/fusion/early.py:46`. The audit first called it a bug, then
> measured it: for both claims where it fired, the rating was about another story (one: "Queen Elizabeth did not die on
> Feb. 22, 2022" against her real death in September). Without it, that true news scores 28.

## Security

> ⚠️ **D9 (reproduced).** The rate limit is skipped by sending a different `X-Forwarded-For` each time
> (`apps/api/core/rate_limit.py:45`), and `/v1/feedback` has no limit and accepts made-up ids
> (`apps/api/routers/feedback.py:15`). Either one can use up the Gemini and Groq quota or fill the database.

> ⚠️ **D10 (reproduced).** The default admin token works, and a token with a non-English letter gives 500
> instead of 403 (`apps/api/routers/admin.py:43`). See [[storage-and-security]].

> ⚠️ **D11 (reproduced).** `pip-audit` reports 69 known problems in three direct packages that handle
> uploads: pillow 11.1.0 (56), starlette 0.41.3 (7, through fastapi) and python-multipart 0.0.20 (6). CI
> hides them with `|| true` (`.github/workflows/ci.yml:26`) and never runs `npm audit`. The type check on
> uploads trusts the browser's label, so a GIF or BMP sent as PNG is accepted
> (`apps/api/routers/verify.py:270`). In the extension, only i18next (moderate) ships to users; the other
> npm findings are build and test tools.

## Operation and speed

> ⚠️ **D12 (read).** Docker cannot give a real verdict: the image has no torch or models, so
> the evidence index cannot be searched either, and
> `docker/docker-compose.yml` loads `.env.example`, whose `your_..._here` values are used as real keys, so
> every fact-check search fails. `/health` still reports `models_loaded: true`.

> ⚠️ **D13 (reproduced).** A reviewed feedback item can be reviewed again, and the earlier decision is
> overwritten without a trace (`apps/api/routers/admin.py:100`).

> ⚠️ **D14 (reproduced).** Link checks look up host names on the server's main thread
> (`apps/api/evidence/link_check.py:116`). Six links with slow DNS (0.5 s each) froze every request for 3 s.
> `_fetch_image_from_url` already does it correctly with `asyncio.to_thread`.

> ⚠️ **D15 (reproduced).** Large photos are expensive. A 1.2 MB, 12-megapixel photo became 12.5 MB for Gemini and
> a 17.8 MB response, because the heatmap is returned at full size and kept in the caches (256 entries, so
> about 4.5 GB at worst). A 0.13 MB, 36-megapixel file used 2.1 GB of memory. `_small_jpeg` is used
> for Groq only (`apps/api/llm/mm_verifier.py:214`).

> ⚠️ **D16 (reproduced).** Five identical posts sent together make five Gemini calls; the free plan allows
> 15 a minute.

> ⚠️ **D17 (reproduced).** Errors 429 and 422 both show "Something went wrong" in the popup
> (`apps/extension/src/lib/api.ts:76`). A page link over 2048 or author over 200 characters gives 422, so
> such a page can never be checked. A failed `image_url` is reported as "No image attached".

## Smaller points

- NewsAPI gets at most 20 allowlisted domains (`apps/api/evidence/live_lookup.py:371`). There are 16 today,
  so nothing is lost yet; a 21st would be dropped without a warning.
- A `null` publisher in a Google reply raises an error and loses every fact-check in that reply
  (`apps/api/evidence/live_lookup.py:212`). *Reproduced* with a made-up reply.
- The ViT model failing to load is not logged (`apps/api/branches/image.py:33`). *Read.*
- News, RSS and Google failures are not logged, and log lines have no request id. *Read.*
- `test_a_rate_limit_is_waited_out_or_given_up` allows only 10 ms of timer error and failed once on
  Windows (0.188 s against 0.19 s). *Reproduced.*
- Unused: the `EvidenceCacheRecord` table, `LOG_LEVEL`, `APP_ENV`, `languages_config`, the
  `evidence_gate.min_evidence_count` and `limits` keys, the `storage` permission, and in the extension
  `checkHealth` and `getBandFromScore`.

Related: [[state-machines]], [[request-flow]], [[storage-and-security]].
