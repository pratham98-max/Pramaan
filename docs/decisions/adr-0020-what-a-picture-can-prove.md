---
title: "ADR-0020: Only an earlier copy online makes a picture misleading"
type: decision
created: 2027-01-01
updated: 2027-01-01
sources:
  - code: apps/api/fusion/early.py
  - code: apps/api/evidence/reverse_image.py
verified_at: 9a162ba
---

# ADR-0020: Only an earlier copy online makes a picture misleading

**Status:** accepted (user approval, 2027-01-01). Changes parts of [[adr-0001-rating-only-verdict]] and
[[adr-0011-ai-image-check]].

## Context

An ordinary phone photo, taken two months earlier and posted today with a harmless caption, came out as "Likely
misleading" (28), because its camera date was older than the post. The AI's opinion alone could do the same: a picture
it called AI-made or edited, with no fact-check found, got at most 32. The AI calls some real photos edited
([[adr-0011-ai-image-check]]).

## Decision

| What we know about the picture | Effect on an unrated post |
|---|---|
| An earlier copy online, older than the post by more than `stale_image.stale_days` | "Likely misleading", at most 28, as before |
| Only an older camera date | none; the reason `OLD_CAMERA_DATE` is shown |
| The AI or the file's own label says AI-made or edited, or it does not match the text | none; the reason is shown |

News that a fact-checker confirmed is still held at 50 ("uncertain") when its picture was online earlier, is AI-made or
edited, or does not match. So a real story with a false picture is not called credible.

## Alternatives

- **Keep the camera date, with a longer limit**: people post old photos of their own at any age.
- **Keep the AI's word for AI-made pictures only**: an AI-made picture is not a false claim. Greeting cards and posters
  are often AI-made.

## Consequences

- A false post with an AI-made picture that nobody has fact-checked is now "uncertain" with a warning, not
  "misleading". That is the price of not calling honest posts misleading.
- When both a camera date and an earlier copy online are known, the copy decides, also if the camera date is older.

> ⚠️ `stale_image_flag` is also true for a camera date alone. In `apps/api/fusion/early.py` use `seen_earlier`, which needs a
> match online, for anything that changes the score or the band.

Related: [[verdict-and-evidence]], [[image-branch]].
