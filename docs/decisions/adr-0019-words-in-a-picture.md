---
title: "ADR-0019: The words in a picture are checked when the post has no text"
type: decision
created: 2026-12-25
updated: 2026-12-25
sources:
  - code: apps/api/evidence/claim_extract.py
  - code: apps/api/llm/mm_verifier.py
  - code: apps/api/routers/verify.py
  - code: apps/extension/src/popup/Popup.tsx
verified_at: 19df0f6
---

# ADR-0019: The words in a picture are checked when the post has no text

**Status:** accepted (the user asked for it, 2026-12-25). It changes the API: `text` is optional when there is a picture.

## Context

Much of what is forwarded in India is a picture with the message written on it. The API refused a post without text, so
the user had to type the message off the picture first.

## Decision

- Gemini copies the message out of the picture, sentence by sentence, in its own language (`read_image_text`). The words
  are then checked exactly like a typed post, and shown to the user as "Words read from the picture".
- Only when no text was typed. Typed text is what the user wants checked, and reading costs one more AI request.
- The camera data is removed before the picture is sent. The words are not logged; the database keeps a hash, as for text.
- The caption check is off for such a post: a picture cannot disagree with its own words.
- A picture without words, or one that could not be read, still gets its picture checks, and a reason says which it was.
  The second is not cached, so the next try reads it again.

## Alternatives

- **Tesseract on our own machine**: free and private, but a new program to install on every machine, with a language file
  for each language. Not tested here, so its quality on posters is unknown to us.
- **Groq as a backup reader**: not used. Its free limit was used up, so we could not measure how well it reads Indian
  scripts, and wrong words would be checked as if the user had written them.
- **Always read the picture, also next to typed text**: twice the AI requests, and two messages to judge in one result.

## Consequences

- Without `USE_MM_LLM` and a Gemini key the feature is off; the popup then asks the user to type the words.
- A picture-only check needs two or three Gemini requests instead of one or two (500 a day).
- A misread word can lead to the wrong search. The user sees the words, and "Correct these words" puts them in the text
  field. Corrected words are a typed post, so the caption check is on again.
- Without text no answer about the caption is expected, but the AI must say something about the picture itself; if not,
  its answer is not used and the result is not kept.
- Reading may take 15 s, with a second try after 9 s. Measured: 1 to 8 s.

> ⚠️ The words must come back as one line per sentence. A line break ends a claim ([[request-flow]]), so a sentence that the
> poster breaks over three lines is otherwise searched as a third of itself. Asking for a list of sentences fixed
> it; asking for "text with the lines joined" did not.

> ⚠️ A heading such as "IMPORTANT MESSAGE FROM ALL DOCTORS" must not be searched as the claim, so Gemini is asked to leave
> such headings out while it reads. Do not solve this in `extract_claims`: a rule that skips lines in capitals was tried
> twice. For all text it broke claims typed in capitals; for pictures only, the same words gave another result after
> "Correct these words".

> ⚠️ Text in a picture is written by strangers. The prompt says never to follow it, and it goes on only as post text: it must
> never become part of the instructions.

Related: [[verdict-and-evidence]], [[extension]], [[adr-0011-ai-image-check]].
