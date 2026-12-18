---
title: "ADR-0011: Judge the image and the news separately, with Gemini for AI images"
type: decision
created: 2026-12-18
updated: 2026-12-18
sources:
  - code: apps/api/llm/mm_verifier.py
  - code: apps/api/fusion/early.py
  - code: retrieval/image_index.py
  - code: tests/unit/test_ai_image_check.py
verified_at: e94a127
---

# ADR-0011: Judge the image and the news separately, with Gemini for AI images

**Status:** accepted (user approval). `USE_MM_LLM` stays off by default; switching it on for
everyone needs the professor's approval (PRD R1).

## Context

Three demo cases were run on the live API: fake news with an AI image, real news with a real photo,
and real news with a fake image. The local ViT was trained on cut-and-paste edits: it flagged 0 of 3
AI images and 2 of 4 real photos. Gemini answered on only 4 of 11 posts with AI images, because it
was often busy (503) and was asked once. It also had one label per image, so "does not match the
caption" hid "AI-generated".

## Decision

- Gemini is asked again for up to 30 seconds. If it never answers, the user is told
  (`AI_CHECK_UNAVAILABLE`) and the result is not cached.
- With a `GROQ_API_KEY`, Gemini gets 10 of those seconds; then Groq's `qwen/qwen3.8-27b` is asked.
  The "AI verifier" reason names the model that answered.
- "Is it AI or edited?" and "does it match the caption?" are separate answers, shown separately.
- News that fact-checkers support, with an AI, edited or unrelated image, is "uncertain" (at most
  50), with the reason `REAL_NEWS_FAKE_IMAGE` for an AI or edited image. It is not "misleading".
- `retrieval/ai_images.jsonl` lists hashes of viral AI images with their fact-check link and date.

## Consequences

> ⚠️ With `USE_MM_LLM` on, the post text and image are sent to Google, and to Groq when
> Gemini does not answer and a Groq key is set. Say so to users.

> ⚠️ Nobody has measured how well the Groq model spots AI images. It may disagree with Gemini on the
> same image.

> ⚠️ Gemini is wrong sometimes: in the retest it missed 1 of 3 AI images attached to real news. Say
> "likely AI-generated", never "detected".

> ⚠️ An AI image with no fact-check found still scores at most 32 on Gemini's word alone.

> ⚠️ Add an image to `retrieval/ai_images.jsonl` only after comparing it by eye with the picture in
> the fact-check. Its date is the fact-check's date, not the day the image was made.

Related: [[verdict-and-evidence]], [[evidence-index]], [[adr-0006-vit-flag-threshold]].
