---
title: "ADR-0004: Accept HTTP 403 only for Google ratings that decide the stance"
type: decision
created: 2026-12-16
updated: 2026-12-19
sources:
  - code: apps/api/routers/verify.py
  - code: apps/api/evidence/link_check.py
  - code: tests/integration/test_rating_only_verdict.py
verified_at: a5f3a3d
---

# ADR-0004: Accept HTTP 403 only for Google ratings that decide the stance

**Status:** accepted (user approval, then narrowed in two CodeRabbit rounds).

## Context

Every evidence link is checked before it is shown: allowlisted host, SSRF guard, HTTP 200
(`apps/api/evidence/link_check.py`). BOOM and some other fact-checkers answer 403 to every
automated request, so their reviews never appeared even when Google listed them (EA-19).

## Decision

`validate_evidence_url` may treat 403 as live (`accept_forbidden`,
`apps/api/evidence/link_check.py:157`). The router asks for this only for a Google Fact Check hit
that has a rating (`apps/api/routers/verify.py:154`), and after the stance is decided drops any such
link whose final stance is not `supports` or `contradicts` (`apps/api/routers/verify.py:178`): a
"Partly true" rating or one blocked by the denial check ends up `related`.

## Alternatives rejected

- **Accept 403 everywhere.** News sites and stored documents would show dead links.
- **Accept 403 for every Google hit.** Unrated hits would show links that never passed a check.
- **A headless browser to pass bot checks.** Slow, fragile, and against the sites' wishes.

## Consequences

- A rating shown with a 403 link is trusted because Google lists the publisher's own review, not
  because Pramaan reached the page.
- The integration test covers an empty rating, "Partly true" and a denial-blocked rating.
