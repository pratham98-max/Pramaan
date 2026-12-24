---
title: "ADR-0002: A score with no rating stays in the uncertain band (40-59)"
type: decision
created: 2026-12-16
updated: 2026-12-16
sources:
  - code: apps/api/fusion/calibrate.py
  - code: config/thresholds.yaml
  - code: tests/unit/test_fusion.py
verified_at: 1dfaeb8
---

# ADR-0002: A score with no rating stays in the uncertain band (40-59)

**Status:** accepted (PR #9 review).

## Context

When no fact-checker rating is found the evidence gate holds the band at "uncertain", but the
number was only capped from above. The image and caption checks could pull it below 40, so the
popup showed "Uncertain" next to a score in the misleading range, with no fact-check behind it.

## Decision

With insufficient evidence the score is clamped to `[bands.uncertain.min, uncertain_score_cap]`,
40 to 59 by default (`apps/api/fusion/calibrate.py:25` and `:30`, values in
`config/thresholds.yaml`). A test pins it (`score_to_band(0.29, insufficient_evidence=True) ==
(40, "uncertain")`).

## Alternatives rejected

- **Let unrated scores fall below 40.** The number and the band disagree, and it reads as an
  accusation without a source.
- **Drop the score and show only the band.** Changes the API schema and the extension; not worth
  it two days before the deadline.

## Consequences

- An edited or mismatched image without a rating shows as low-uncertain (e.g. 46), not misleading.
  Its reasons still name the image signal.
- A stale image lifts the gate, so a reused old photo can still reach "likely misleading"
  (see [[verdict-and-evidence]]).
