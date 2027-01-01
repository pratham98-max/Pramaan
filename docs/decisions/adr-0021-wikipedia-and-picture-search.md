---
title: "ADR-0021: Wikipedia's sentence beside an unrated post, and a search by picture"
type: decision
created: 2027-01-01
updated: 2027-01-01
sources:
  - code: apps/api/evidence/wikipedia.py
  - code: apps/api/evidence/live_lookup.py
  - code: apps/api/llm/mm_verifier.py
  - code: apps/api/routers/verify.py
  - ext: https://en.wikipedia.org/w/api.php
  - ext: https://developers.google.com/fact-check/tools/api/reference/rest/v1alpha1/claims/imageSearch
verified_at: 9a162ba
---

# ADR-0021: Wikipedia's sentence beside an unrated post, and a search by picture

**Status:** accepted (user approval, 2027-01-01). Two new requests to outside services, and a new field `wikipedia` in
the answer of `/v1/verify`.

## Context

Most posts were never fact-checked, true ones above all, so most answers are "uncertain" with nothing to read. And a
picture that fact-checkers know was only found through the words of the post.

## Decision: Wikipedia

- Only when no rating decided the result. The first sections of up to five English articles are read, and only articles
  whose title words all occur in the claim.
- Gemini gets the claim and numbered sentences and answers with a **number**, or 0. What is shown is copied from the
  article, so the AI cannot make up a sentence. The link opens the version that was read.
- For a reader of another language Gemini translates that sentence, marked "Translated by AI", under it the original.
- **It never changes the score or the band** ([[adr-0001-rating-only-verdict]]). The popup says so, and that anyone can
  edit Wikipedia.
- At most 10 seconds, and never later than 50 seconds after the check began, because the popup gives up after 60. A slow
  translation is given up first, so the English sentence is still shown. Not asked when Gemini just failed to check the
  post. If Wikipedia or Gemini does not answer, the result is shown without it and is not cached.

## Decision: search by picture

- When the post has a picture address, Google's fact-check service is asked which fact-checks show that picture. Google
  loads it from the address itself; we send no file. An address inside this network, or with a password in it, is never
  sent.
- The same picture can carry another claim, so such a rating counts only if the AI confirms that it is about this post
  (`by_meaning`, [[adr-0014-what-a-fact-check-proves]]). Otherwise it is shown as "related".
- At most three are taken, because a much used picture has many fact-checks and only five sources go to the AI.
- A picture from the user's own computer has no address, so it cannot be searched this way.

## Measured (2026-12-31 and 2027-01-01)

Judged by eye; the lists of posts are not in the repository.

| | Result |
|---|---|
| Wikipedia, 60 posts used while building it | a fitting sentence for 18 of 24 true posts; none of 36 false posts backed, 8 corrected |
| Wikipedia, 50 other posts | a fitting sentence for 10 of 27 true posts; none of 23 false posts backed |
| Google, 20 pictures from fact-check pages | 14 found; 12 when shrunk to 400 px, 13 when cropped |
| Google, 24 ordinary photos | none wrongly matched |

## Alternatives

- **Government press releases (PIB)**: planned, but pib.gov.in and pmindia.gov.in answer 403 to a program that says who
  it is. Pretending to be a browser to get in would be wrong for a government site. The "Ask PIB Fact Check" button stays.
- **Whole articles instead of first sections**: 2 of 16 false posts were backed, by a film's plot and a wrong year in a
  relative's article.
- **Letting the AI answer from its own knowledge**: no source to check, and wrong with full confidence.

> ⚠️ Do not let the Wikipedia sentence move the score, however well it fits. It is one volunteer's text, and the choice of
> sentence is an AI's.

> ⚠️ Ask Gemini for Hindi, Tamil or Bengali text as plain text, not inside JSON. Inside JSON it wrote about one reply in
> eight as `\u` codes, and then misspelled the words. The explanation in `verify_with_mm_llm` still comes in JSON, but with
> a fixed shape ([[verdict-and-evidence]]), where this was not seen in 14 answers.

> ⚠️ Google answers 404 when it cannot load the picture (blocked, missing, not a picture, too slow; 7 cases tried). That is
> "nothing found". Any other error is an outage: the user is told that the check is incomplete, and it is not cached.

> ⚠️ Keep the fixed similarity of a picture hit (0.95, `lookup_factchecks_by_picture`) above that of Google's file (0.85 and
> more). Only five sources go to the AI, and four similar claims once pushed the check of the very picture out.

Related: [[verdict-and-evidence]], [[storage-and-security]], [[extension]].
