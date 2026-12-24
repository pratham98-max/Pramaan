---
title: "Known defects (audit of 2026-12-19)"
type: decision
created: 2026-12-19
updated: 2026-12-24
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
verified_at: 1dfaeb8
---

# Known defects (audit of 2026-12-19)

**Status:** open, unless listed under "Fixed". *Reproduced* was run against commit `2bb8008`; *read* means
found in the code only. Remove an entry in the commit that fixes it.

## Wrong or misleading results

> ⚠️ **D1 (reproduced, live).** A rating about another story can still call true news false when
> `USE_MM_LLM` is off or Gemini does not answer: "NASA Perseverance rover landed on Mars" then scores 24. With
> Gemini it scores 52 ([[adr-0012-same-claim-check]], [[adr-0014-what-a-fact-check-proves]]).

> ⚠️ **D19 (reproduced with a made-up Google reply, 2026-12-24).** The Google search stops at the first of its
> six searches that finds any allowlisted fact-check, even when that fact-check is about another claim and
> loses its rating (`apps/api/evidence/live_lookup.py:172`). The keyword searches that could find the
> matching fact-check are then never sent. A post about free electricity for Punjab farmers stopped after
> one search on a fact-check of an old protest video.

### Fixed on 2026-12-19

The AI overruling a fact-checker, crashes cached for 24 hours, results lost to a database error, a missing
Google key shown as "no evidence", confirmed news made false by an old photo, long AI answers thrown away,
and the popup mixing two posts. D2 to D8 were these.

## Security

> ⚠️ **D11 (part left).** CI still runs `pip-audit` with `|| true` (`.github/workflows/ci.yml:26`) and never runs
> `npm audit`, so a new problem would not stop a merge. Changing the workflow needs approval. In the extension
> only i18next (moderate) ships to users; its flaw needs hostile translation files, and ours are bundled.

### Fixed on 2026-12-20

- **D9**: the rate limit (20 checks a minute) uses the connection's address, not a header, and also covers
  `/v1/feedback`, which now refuses an unknown verification id.
- **D10**: the example admin token opens nothing, and any wrong token gives 403.
- **D11**: Pillow, FastAPI, Starlette and python-multipart upgraded; `pip-audit` finds nothing. The file's real
  type is checked, not the browser's label.
- **D13**: a reviewed feedback item answers 409.
- **D14**: link checks look up host names off the main thread.
- **D15**: photos over 20 megapixels are refused, large ones are shrunk for Gemini, the heatmap is at most
  1024 px, and a request over the image limit is stopped while it arrives.
- **D17**: "Too many checks" has its own message in the popup, and an overlong page link or author no longer
  blocks a check.
- An image link is fetched from the address that was checked, so it cannot switch to a private one in between.

## Operation and speed

> ⚠️ **D12 (read).** Docker cannot give a real verdict: the image has no torch or models, so
> the evidence index cannot be searched either, and
> `docker/docker-compose.yml` loads `.env.example`, whose `your_..._here` values are used as real keys, so
> every fact-check search fails. `/health` still reports `models_loaded: true`.

> ⚠️ **D16 (reproduced).** Five identical posts sent together make five Gemini calls; the free plan allows
> 15 a minute and 500 a day for our model.

> ⚠️ **D18 (read).** A failed `image_url` is reported as "No image attached".

> ⚠️ **D20 (read, 2026-12-24).** When the database save fails, the result is still shown with its id, but
> `/v1/feedback` refuses that id with 404 (`apps/api/routers/feedback.py:30`), so feedback on it always fails.

## Smaller points

- NewsAPI gets at most 20 allowlisted domains (`apps/api/evidence/live_lookup.py:371`). There are 16 today,
  so nothing is lost yet; a 21st would be dropped without a warning.
- A `null` publisher in a Google reply raises an error and loses every fact-check in that reply
  (`apps/api/evidence/live_lookup.py:212`). *Reproduced* with a made-up reply.
- News, RSS and Google failures are not logged, and log lines have no request id. *Read.*
- `test_a_rate_limit_is_waited_out_or_given_up` allows only 10 ms of timer error and failed once on
  Windows (0.188 s against 0.19 s). *Reproduced.*
- Two reviewers acting on one feedback item at the same moment both pass the "still pending" check, and
  the last one wins (`apps/api/routers/admin.py:101`). **D21**, *read*; only admins can do it.
- Unused: the `EvidenceCacheRecord` table, `LOG_LEVEL`, `languages_config`, the
  `evidence_gate.min_evidence_count` and `limits` keys, the `storage` permission, and in the extension
  `checkHealth` and `getBandFromScore`.

Related: [[state-machines]], [[request-flow]], [[storage-and-security]].
