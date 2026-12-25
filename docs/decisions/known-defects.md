---
title: "Known defects (audit of 2026-12-19)"
type: decision
created: 2026-12-19
updated: 2026-12-25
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
verified_at: a8f8374
---

# Known defects (audit of 2026-12-19)

**Status:** open, unless listed under "Fixed". *Reproduced* was run against commit `2bb8008`; *read* means
found in the code only. Remove an entry in the commit that fixes it.

## Wrong or misleading results

> ⚠️ **D1 (reproduced, live).** A rating about another story can still call true news false when
> `USE_MM_LLM` is off or Gemini does not answer: "NASA Perseverance rover landed on Mars" then scores 24. With
> Gemini it scores 52 ([[adr-0012-same-claim-check]], [[adr-0014-what-a-fact-check-proves]]).

> ⚠️ **Audit of 2026-12-25.** These open problems change what a user sees (confirmed twice; the full list of 88 is
> in [[system-audit-2026-12-25]]):
> - A post **without** an image can be scored "likely AI-generated" if Gemini says so: nothing checks that an image was sent.
> - Hindi grammar words count as matching words, so ratings of unrelated claims can match and end the search.
> - Common denials in Bengali and Marathi are not recognised, so a true denial can be called false.
> - Google's fact-check file always adds its 4 nearest items, even unrelated ones, and can replace a better live match.
> - A drawn PNG poster with coloured letters is reported as "possibly edited"; phone photos are analysed sideways.
> - The same post can get another verdict on another day: Gemini judged the same three fact-checks as "false" three times
>   and gave no judgement once (Hindi 5G post, 20 against 40). Whichever comes first is cached for 24 hours.
> - With no sources found, the result still says the AI compared the claim with sources.
> - Popup: opening a source closes it and loses the result, the language starts as English each time, a quote tweet or
>   a timeline can give the wrong post, and Facebook lines are glued together.

### Fixed on 2026-12-19

The AI overruling a fact-checker, crashes cached for 24 hours, results lost to a database error, a missing
Google key shown as "no evidence", confirmed news made false by an old photo, long AI answers thrown away,
and the popup mixing two posts. D2 to D8 were these.

## Security

> ⚠️ **D11 (part left).** CI still runs `pip-audit` with `|| true` (`.github/workflows/ci.yml:26`) and never runs
> `npm audit`, so a new problem would not stop a merge. Changing the workflow needs approval. In the extension
> only i18next (moderate) ships to users; its flaw needs hostile translation files, and ours are bundled.

### Fixed on 2026-12-20

- **D9**: the rate limit (20 checks a minute) uses the connection's address, not a header (start uvicorn with `--no-proxy-headers`), and also covers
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

### Fixed on 2026-12-25

- **D19**: the Google search stopped at the first fact-check it found, even one about another claim, so the keyword
  searches that could find the matching one were never sent. It now stops only at a rating that matches the post;
  if a search failed before one was found, the result counts as incomplete and is not cached.
- **D20**: feedback on a result that was shown but not saved got 404. A result still in the explanation cache
  (24 hours, 256 results) is accepted.
- **D21**: two admins reviewing one feedback item at once could both succeed. The review is now one conditional
  database update, so the second gets 409.

- **Audit**: 22 more problems ([[system-audit-2026-12-25]]), among them a 1 KB image link that could use up the
  server's memory, other websites starting checks on a local API, and orders to the AI hidden in a post.
- The D19 fix had a fault of its own: one failed search cancelled the English search and dropped what was found.

> ⚠️ **Open.** Opening the popup sends the page's text, private pages included, before the user can read the notice.
> The Docker database port and password, CI audits, and the torch and transformers upgrades need the team's approval.

## Operation and speed

> ⚠️ **D12 (read).** Docker cannot give a real verdict: the image has no torch or models, so
> the evidence index cannot be searched either, and
> `docker/docker-compose.yml` loads `.env.example`, whose `your_..._here` values are used as real keys, so
> every fact-check search fails. `/health` still reports `models_loaded: true`.

> ⚠️ **D16 (reproduced).** Five identical posts sent together make five Gemini calls; the free plan allows
> 15 a minute and 500 a day for our model.

> ⚠️ **D18 (read).** A failed `image_url` is reported as "No image attached".

## Smaller points

- NewsAPI gets at most 20 allowlisted domains (`apps/api/evidence/live_lookup.py:387`). There are 16 today,
  so nothing is lost yet; a 21st would be dropped without a warning.
- News, RSS and Google failures are not logged, and log lines have no request id. *Read.*
- `test_a_rate_limit_is_waited_out_or_given_up` allows only 10 ms of timer error and failed once on
  Windows (0.188 s against 0.19 s). *Reproduced.*
- Unused: the `EvidenceCacheRecord` table, `LOG_LEVEL`, `languages_config`, the
  `evidence_gate.min_evidence_count` and `limits` keys, the `storage` permission, and in the extension
  `checkHealth` and `getBandFromScore`.

Related: [[state-machines]], [[request-flow]], [[storage-and-security]].
