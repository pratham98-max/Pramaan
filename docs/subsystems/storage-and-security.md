---
title: Storage, privacy and API security
type: subsystem
created: 2026-12-16
updated: 2027-01-01
sources:
  - code: apps/api/db/models.py
  - code: apps/api/db/session.py
  - code: apps/api/core/security.py
  - code: apps/api/core/logging.py
  - code: apps/api/core/rate_limit.py
  - code: apps/api/core/body_limit.py
  - code: apps/api/core/cache.py
  - code: apps/api/core/config.py
  - code: apps/api/routers/admin.py
  - code: apps/api/routers/feedback.py
  - code: apps/api/main.py
  - code: apps/api/evidence/link_check.py
verified_at: 9a162ba
---

# Storage, privacy and API security

## What is stored

SQLite by default (`DATABASE_URL`), PostgreSQL 16 in `docker/docker-compose.yml`. Tables
(`apps/api/db/models.py`): verifications (salted post hash and verdict summary, **no post text**),
feedback (user corrections waiting for review) and an evidence link-check table that nothing writes
or reads. Logs carry hashes
and timings only (`apps/api/core/logging.py`).

## What leaves the server

- **Google Fact Check**: the post's main claim, and the public address of its picture; Google loads the picture from there.
  An address inside this network, or one with a password in it, is not sent ([[adr-0021-wikipedia-and-picture-search]]).
- **Wikipedia**: the main claim in English, only when no rating decided the result and `USE_MM_LLM` is on. **NewsAPI**: keywords from it, only with `NEWS_API_KEY`.
- **Gemini, with Groq as backup**: the post's text and image, only with `USE_MM_LLM` on. For a post that is only a
  picture, Gemini also copies out its words, which then go to the services above ([[adr-0019-words-in-a-picture]]).
- **WhatsApp**: only when the user clicks "Ask PIB Fact Check"; the browser opens a link that holds the post's text.
- A reverse-image service gets the image and its hash, only if one is configured; none is by default, and the
  notice does not name it.

The popup says this under the Verify button (`input.privacyNotice`, `apps/extension/src/popup/Popup.tsx:735`).

Nothing is sent before the user presses Verify ([[adr-0018-nothing-sent-until-verify]]).

> ⚠️ Anyone adding a new outside service must update the notice in all five languages.

## Guards

- **SSRF**: every fetched URL (image URLs, evidence links, redirects) must be HTTP(S) on a public
  address (`is_safe_public_url`, `apps/api/core/security.py:17`); evidence links must also be on
  the allowlist in `config/sources.yaml` (`apps/api/evidence/link_check.py`), written so that a browser reads the
  same site as we do. An image link is fetched from the very address that was checked, so a second look-up cannot
  point it inside. A compressed reply is refused (1 KB can unpack to gigabytes), and the whole download gets 15 s.
- **Uploads**: JPEG, PNG or WebP up to 5 MB; text up to 5000 characters (`apps/api/core/config.py`).
- **Rate limit**: 20 requests a minute per client address, in memory (`apps/api/core/rate_limit.py`), on
  `/v1/verify` and `/v1/feedback`. The address is the connection's; `X-Forwarded-For` is ignored if uvicorn
  runs with `--no-proxy-headers` (see below).
- **Request size**: anything over the image limit plus 1 MB is stopped while it arrives
  (`apps/api/core/body_limit.py`); photos over 20 megapixels, 50 times longer than wide, or JPEGs with more than
  200 scans (20 for a 20-megapixel one; a normal photo has at most about 10) are refused. Two photos are worked on
  at once, plus one being shrunk for the AI service; the others wait.
- **CORS**: the configured origins plus any `chrome-extension://` origin and localhost
  (`apps/api/main.py:154`), no credentials.
- **Other websites**: a POST whose `Origin` is not one of those gets 403 (`RefuseOtherSites`,
  `apps/api/core/body_limit.py`). Without it any open web page could start checks on a visitor's own API. The
  address of a deployed Swagger page must be added to `CORS_ORIGINS`.
- **AI prompt**: the post is passed as one JSON string, and both prompts say never to follow instructions in it.
- **Admin**: `/v1/admin/feedback` needs `Authorization: Bearer <ADMIN_BEARER_TOKEN>`, compared in
  constant time (`apps/api/routers/admin.py:45`). An item can be reviewed once: the second review gets 409,
  also when two admins act at the same moment.

> ⚠️ Going online: set `APP_ENV=production` and your own `ADMIN_BEARER_TOKEN` (24 characters or more, random) and
> `HASH_SALT` in `.env`. With any `APP_ENV` but `development` or blank, the API refuses to start with the example
> values or a shorter token; in development it starts, but the example token opens nothing. Wrong tokens are not
> counted, because a limit would let any web page lock the admin out: the length is the protection. `docker/docker-compose.yml` loads `.env.example`, so it needs a real `.env` first.

> ⚠️ Behind a proxy every visitor has the proxy's address and shares one limit. Start uvicorn with
> `--proxy-headers --forwarded-allow-ips <proxy address>`, never `*`, or the limit can be faked again. Without a
> proxy use `--no-proxy-headers`: by default uvicorn believes `X-Forwarded-For` from the same computer.

> ⚠️ The rate limiter and both caches live in one process. Behind several workers each has its
> own, so the real limit multiplies.

> ⚠️ Never log or print post text, URLs or secrets; `log_verification_event` takes hashes and
> numbers only. Keep it that way when adding log lines.
