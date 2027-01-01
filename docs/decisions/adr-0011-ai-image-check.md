---
title: "ADR-0011: Judge the image and the news separately, with Gemini for AI images"
type: decision
created: 2026-12-18
updated: 2027-01-01
sources:
  - code: apps/api/llm/mm_verifier.py
  - code: apps/api/fusion/early.py
  - code: retrieval/image_index.py
  - code: tests/unit/test_ai_image_check.py
verified_at: 10e719b
---

# ADR-0011: Judge the image and the news separately, with Gemini for AI images

**Status:** accepted (user approval). `USE_MM_LLM` stays off by default; switching it on for
everyone needs the professor's approval (PRD R1).

## Context

Three demo cases were run on the live API: fake news with an AI image, real news with a real photo,
and real news with a fake image. The local ViT was trained on cut-and-paste edits: it flagged 0 of 3
AI images and 2 of 4 real photos. Gemini answered on only 4 of 11 posts with AI images, because it
was often busy (503) and was asked once. It also had one label per image, so "does not match the
caption" hid "AI-generated". (These counts are unverified: no saved record.)

## Decision

- Gemini is asked again for up to 30 seconds (`apps/api/llm/mm_verifier.py:429`). If neither it nor Groq gives a usable answer, the
  user is told (`AI_CHECK_UNAVAILABLE`) and the result is not cached. An answer without the caption check
  is not usable (`apps/api/llm/mm_verifier.py:611`).
- When Gemini says its limit is reached (15 requests a minute on the free plan), we wait as long as it
  asks, or stop at once if that is longer than the time left.
- An image with no AI signs gets the reason `NO_AI_SIGNS`: this does not prove the photo is real.
  When the AI is unsure, or Groq says "edited", the reason is `AI_CHECK_UNCLEAR` instead
  (`apps/api/fusion/early.py:187-189`). Neither is shown for a stale image, or when our own image model
  flags editing: that has its own reason.
- With a `GROQ_API_KEY`, Gemini gets 20 of those seconds; then Groq's `qwen/qwen3.8-27b` is asked.
  It was 10 until 2026-12-22. Gemini's failures were Google's 503 "high demand", not our limit, and
  usually clear on a later try: in 59 timed trials Gemini missed 10 at 10 s and none at 20 s. Asking
  `gemini-3.1-flash-lite` after 10 s instead rescued 9 of 10, about 2 s faster (scratch run, not saved).
  The "AI verifier" reason names the model that answered.
- "Is it AI or edited?" and "does it match the caption?" are separate answers, shown separately.
- News that fact-checkers support, with an AI, edited or unrelated image, is "uncertain" (at most
  50), with the reason `REAL_NEWS_FAKE_IMAGE` for an AI or edited image. It is not "misleading".
- `retrieval/ai_images.jsonl` lists hashes of viral AI images with their fact-check link and date.
- The same holds for an old photo: confirmed news with a stale image is "uncertain", because a wrong camera
  clock alone made it "likely false" (28) before 2026-12-19. Since [[adr-0020-what-a-picture-can-prove]] this needs an
  earlier copy online; a camera's date no longer lowers it.
- The AI's opinion of the news never overrules a fact-checker's rating ([[adr-0001-rating-only-verdict]]). It
  is still shown as a reason.

## A sharper question, tested on 2026-12-20 and rejected

`gemini-3.1-flash-lite` was asked about the image alone, told to check hands, text, shadows and edges, and
compared with the question the app uses (scratch run; unverified: no saved record).

| Images | App's question | Sharper question |
|---|---|---|
| 20 AI images from generators, called AI or edited | 10 | 17 |
| 20 real photos, called AI or edited | 0 | 7 |
| 29 AI pictures from fact-check sites, called AI | 24 | 28 |
| 30 pictures from 2013-2021 fact-checks (too old to be AI), called AI | 0 | 0 |
| CASIA: 20 edited and 20 real photos, called edited | not run | 4 and 2 |

It invents faults in real photos, and it does not find edits. Calling a real photo fake is the worse mistake, so
the app's question stays. What was added is the file's own "made with AI" label ([[image-branch]]).

> ⚠️ Do not use fact-check pictures as "unedited" photos: most carry a "FACT CHECKED" stamp, added text or a
> collage. How often they were called edited is therefore left out.

> ⚠️ The pictures from fact-check sites are famous, and some carry a stamp, so 24 of 29 is optimistic.

## Consequences

> ⚠️ With `USE_MM_LLM` on, the post text and image are sent to Google, and to Groq when
> Gemini does not answer and a Groq key is set. Say so to users.

> ⚠️ Groq's `qwen/qwen3.8-27b` sees one picture as several: it counted three circles in a drawing of
> one, and called 4 of 20 real photos collages. Size, format and text order made no difference. Its
> "edited" answers, and the explanation that comes with them, are therefore ignored; its "AI-generated" ones are kept (8 of 20 AI images, 0 of 20
> real photos) (unverified: no saved record). It is not consistent: with other captions it judged two of those photos correctly.
> Repeat the one-circle test before changing this. The free plan's 200,000 tokens a day allow about
> 75 image checks.

> ⚠️ Gemini misses most realistic AI images: it flagged 8 of 20 AI images (none of the 8 from SD3 and
> Midjourney 6) and 1 of 20 real photos, which had been edited (unverified: no saved record). Never treat "authentic" as proof, and
> say "likely AI-generated", never "detected".

> ⚠️ Google reroutes retired models: `gemini-2.5-flash` is answered by `gemini-3.5-flash-lite`, as its
> replies say (`modelVersion`). That this began on 2026-12-01 is unverified. `answered_by` comes from the reply, not from our config.

> ⚠️ Since 2027-01-01 the AI's word about a picture no longer makes an unrated post misleading: it is "uncertain", with
> the warning as a reason ([[adr-0020-what-a-picture-can-prove]]). Before, such a post scored at most 32.

> ⚠️ Add an image to `retrieval/ai_images.jsonl` only after comparing it by eye with the picture in
> the fact-check. Its date is the fact-check's date, not the day the image was made.

Related: [[verdict-and-evidence]], [[evidence-index]], [[adr-0006-vit-flag-threshold]].
