---
title: Storage, privacy and API security
type: subsystem
created: 2026-12-16
updated: 2026-12-20
sources:
  - code: apps/api/db/models.py
  - code: apps/api/db/session.py
  - code: apps/api/core/security.py
  - code: apps/api/core/logging.py
  - code: apps/api/core/rate_limit.py
  - code: apps/api/core/cache.py
  - code: apps/api/core/config.py
  - code: apps/api/routers/admin.py
  - code: apps/api/routers/feedback.py
  - code: apps/api/main.py
  - code: apps/api/evidence/link_check.py
verified_at: 2bb8008
---

# Storage, privacy and API security

## What is stored

SQLite by default (`DATABASE_URL`), PostgreSQL 16 in `docker/docker-compose.yml`. Tables
(`apps/api/db/models.py`): verifications (salted post hash and verdict summary, **no post text**),
feedback (user corrections waiting for review) and an evidence link-check table that nothing writes
or reads. Logs carry hashes
and timings only (`apps/api/core/logging.py`).

## What leaves the server

- **Google Fact Check**: the post's main claim. **NewsAPI**: keywords from it, only with `NEWS_API_KEY`.
- **Gemini, with Groq as backup**: the post's text and image, only with `USE_MM_LLM` on.
- A reverse-image service gets the image and its hash, only if one is configured; none is by default, and the
  notice does not name it.

The popup says this under the Verify button (`input.privacyNotice`, `apps/extension/src/popup/Popup.tsx:648`).

> ⚠️ Opening the popup on a page starts a check by itself, so a post is sent before the user can read the
> notice. Anyone adding a new outside service must update the notice in all five languages.

## Guards

- **SSRF**: every fetched URL (image URLs, evidence links, redirects) must be HTTP(S) on a public
  address (`is_safe_public_url`, `apps/api/core/security.py:17`); evidence links must also be on
  the allowlist in `config/sources.yaml` (`apps/api/evidence/link_check.py`).
- **Uploads**: JPEG, PNG or WebP up to 5 MB; text up to 5000 characters (`apps/api/core/config.py`).
- **Rate limit**: 60 requests a minute per client IP, in memory (`apps/api/core/rate_limit.py`), on
  `/v1/verify` only. The IP comes from `X-Forwarded-For`, which a client can fake ([[known-defects]], D9).
- **CORS**: the configured origins plus any `chrome-extension://` origin and localhost
  (`apps/api/main.py:114`), no credentials.
- **Admin**: `/v1/admin/feedback` needs `Authorization: Bearer <ADMIN_BEARER_TOKEN>`, compared in
  constant time (`apps/api/routers/admin.py:35`).

> ⚠️ `ADMIN_BEARER_TOKEN` and `HASH_SALT` have development defaults in
> `apps/api/core/config.py` and nothing refuses them outside development, and
> `docker/docker-compose.yml` loads `.env.example`. Set both in `.env` before running anywhere but
> your own machine; with the default salt the stored hashes can be recomputed from guessed posts.

> ⚠️ The rate limiter and both caches live in one process. Behind several workers each has its
> own, so the real limit multiplies.

> ⚠️ Never log or print post text, URLs or secrets; `log_verification_event` takes hashes and
> numbers only. Keep it that way when adding log lines.
