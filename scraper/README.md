# Pramaan Offline Scraper

> Offline dataset-building tools only. Never imported by `apps/api/`.

## Legal & Ethics Rules
- Scrape public content only; obey `robots.txt` and platform ToS.
- Rate-limit requests (`>= 1.5s` delay) and identify via `PramaanResearchBot/0.1`.
- Hash author IDs (`pii_hash.py`); never store phone numbers, emails, or private/login-walled content.
- Implemented in **Phase 1** per `docs/IMPLEMENTATION_PLAN.md`.
