---
title: Implicit state machines
type: architecture
created: 2026-12-19
updated: 2026-12-19
sources:
  - code: apps/api/routers/verify.py
  - code: apps/api/routers/admin.py
  - code: apps/api/routers/feedback.py
  - code: apps/api/fusion/early.py
  - code: apps/api/llm/mm_verifier.py
  - code: apps/api/evidence/live_lookup.py
  - code: apps/api/evidence/link_check.py
  - code: apps/api/evidence/reverse_image.py
  - code: apps/api/core/cache.py
  - code: apps/api/core/rate_limit.py
  - code: apps/api/branches/base.py
  - code: apps/api/main.py
  - code: apps/extension/src/popup/Popup.tsx
  - code: apps/extension/src/components/FeedbackSheet.tsx
verified_at: 3ecda39
---

# Implicit state machines

None of these is written as a state machine in the code: the state is spread over flags, optional
values and status strings. "Gap" marks a transition that is missing or wrong; each gap is described in
[[known-defects]].

## Backend

| # | Machine | States and transitions | Where | Gap |
|---|---|---|---|---|
| 1 | Request | validated -> cached (return) or running -> scored -> saved -> cached -> logged. A failed save is logged and the result still returned | `apps/api/routers/verify.py:360` | - |
| 2 | Branch status | `ok`, `skipped` (nothing to check), `unavailable` (no model, or it crashed) | `apps/api/routers/verify.py:72` | - |
| 3 | Fact-check search | no key -> failed; searching -> found (stop), empty, or failed (raises) | `apps/api/evidence/live_lookup.py:116` | - |
| 4 | Evidence item | found -> allowlisted -> rated or unrated -> link ok, 403 accepted, or dropped -> supports, contradicts or related | `apps/api/routers/verify.py:104`, `apps/api/evidence/link_check.py:88` | - |
| 5 | Verdict | ratings of another claim become related; then unjudged, supported, refuted or disputed; then caps for AI image, caption mismatch and stale image | `apps/api/fusion/early.py:45` | D1 |
| 6 | AI check | off; Gemini -> (busy: ask again; limit: wait or give up) -> usable answer, else Groq -> usable answer, else failed | `apps/api/llm/mm_verifier.py:304` | - |
| 7 | Stale image | no claimed date (never flagged); dated -> fresh or stale, from EXIF or an earlier match | `apps/api/evidence/reverse_image.py:209` | - |
| 8 | Result cache | absent -> stored (24 h, 256 entries) -> expired or pushed out. Not stored when a search for ratings, the AI check, a model or the save failed, or when a rating counts without Gemini's answer that it fits the post | `apps/api/routers/verify.py:623` | - |
| 9 | Explanation cache | always stored -> expired or pushed out -> 404 | `apps/api/routers/verify.py:643` | - |
| 10 | Feedback review | pending -> approved or rejected (final: 409) | `apps/api/routers/admin.py:100` | - |
| 11 | Rate limit, per client | under the limit -> full (429) -> under, as hits leave the 60 s window | `apps/api/core/rate_limit.py:21` | - |
| 12 | RSS feed cache | absent -> fresh -> expired. A failed fetch is not stored | `apps/api/evidence/live_lookup.py:252` | - |
| 13 | Model loading, once at startup | trained model, fallback (TF-IDF, ELA, empty index) or unavailable (CLIP) | `apps/api/main.py:64` | D12 |

### Verdict (machine 5) in detail

Order matters. Caps add up: each can only lower the score, so the lowest one applies:

1. Gemini says a rated fact-check does not show the post itself to be true or false -> it becomes "related"
   ([[adr-0014-what-a-fact-check-proves]]).
2. `contradicts > 0` and `supports == 0` -> **refuted** (at most 30).
3. Both -> **disputed**. Only `supports` -> **supported**. Neither -> **unjudged**. In a refuted
   result the AI's own opinion is shown as a reason but changes nothing. In a supported one it cannot
   lower the score, but "supported" at 0.7 or more can raise it (71 to 83 in one case), unless the image
   is AI, edited or does not match.
4. AI or edited image: at most 50 when supported, otherwise 32. Caption mismatch: 50 or 38.
5. Stale image: at most 50 when supported, otherwise 28.
6. Unjudged and disputed results become "uncertain" (40 to 59), unless the image is stale, AI
   or edited. An AI or edited image also ends at 40 or more when the AI calls the news "supported",
   because it then disagrees with our own score.

## Extension popup (`apps/extension/src/popup/Popup.tsx`)

| # | Machine | States and transitions | Where | Gap |
|---|---|---|---|---|
| 14 | View | `empty`, `loading`, `result`, `error`. Cancel returns to `result` if there is an old one, else `empty`. Any change to the text, date or image goes to `empty` | `apps/extension/src/popup/Popup.tsx:101` | - |
| 15 | Newest request wins | `abortRef` holds the current request; anything older stops | `apps/extension/src/popup/Popup.tsx:139` | - |
| 16 | Page read | idle -> asking the tab -> script injected -> read or not available; on open it verifies by itself at 20 characters or more | `apps/extension/src/popup/Popup.tsx:219` | - |
| 17 | Image | none, file chosen, link only, or link downloaded to a file | `apps/extension/src/popup/Popup.tsx:98` | - |
| 18 | Post details | manual -> page details (link, date, author) -> manual, when the text is no longer part of the page's text or a demo is loaded | `apps/extension/src/popup/Popup.tsx:97` | - |
| 19 | Feedback | closed -> open -> sending -> closed, or still open after an error | `apps/extension/src/popup/Popup.tsx:105` | - |
| 20 | Small view states | result tab, reason open or closed, heatmap shown or hidden, drop zone dragging or error, toast shown for 4 s | `apps/extension/src/components/` | - |

> ⚠️ The popup keeps the view, the result, the text, the image and the page details in separate
> `useState` values, so impossible combinations are easy to create, such as an old verdict under new text.
> Every new way to change the post must call `discardResult`, and `leavePage` if it replaces the text.

Related: [[request-flow]], [[verdict-and-evidence]], [[extension]].
