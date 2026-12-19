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
verified_at: f7f5822
---

# Implicit state machines

None of these is written as a state machine in the code: the state is spread over flags, optional
values and status strings. "Gap" marks a transition that is missing or wrong; each gap is described in
[[known-defects]].

## Backend

| # | Machine | States and transitions | Where | Gap |
|---|---|---|---|---|
| 1 | Request | validated -> cached (return) or running -> scored -> saved -> cached -> logged. A failed save is logged and the result still returned | `apps/api/routers/verify.py:328` | - |
| 2 | Branch status | `ok`, `skipped` (nothing to check), `unavailable` (no model, or it crashed) | `apps/api/routers/verify.py:71` | - |
| 3 | Fact-check search | no key -> failed; searching -> found (stop), empty, or failed (raises) | `apps/api/evidence/live_lookup.py:116` | - |
| 4 | Evidence item | found -> allowlisted -> rated or unrated -> link ok, 403 accepted, or dropped -> supports, contradicts or related | `apps/api/routers/verify.py:81`, `apps/api/evidence/link_check.py:88` | - |
| 5 | Verdict | unjudged, supported, refuted, disputed, or off topic according to the AI; then caps for AI image, caption mismatch and stale image | `apps/api/fusion/early.py:46` | D1 |
| 6 | AI check | off; Gemini -> (busy: ask again; limit: wait or give up) -> usable answer, else Groq -> usable answer, else failed | `apps/api/llm/mm_verifier.py:250` | - |
| 7 | Stale image | no claimed date (never flagged); dated -> fresh or stale, from EXIF or an earlier match | `apps/api/evidence/reverse_image.py:209` | - |
| 8 | Result cache | absent -> stored (24 h, 256 entries) -> expired or pushed out. Not stored when the fact-check search or AI check failed, or a model crashed | `apps/api/routers/verify.py:577` | - |
| 9 | Explanation cache | always stored -> expired or pushed out -> 404 | `apps/api/routers/verify.py:596` | - |
| 10 | Feedback review | pending -> approved or rejected -> either again | `apps/api/routers/admin.py:100` | D13 |
| 11 | Rate limit, per client | under the limit -> full (429) -> under, as hits leave the 60 s window | `apps/api/core/rate_limit.py:21` | D9 |
| 12 | RSS feed cache | absent -> fresh -> expired. A failed fetch is not stored | `apps/api/evidence/live_lookup.py:252` | - |
| 13 | Model loading, once at startup | trained model, fallback (TF-IDF, ELA, empty index) or unavailable (CLIP) | `apps/api/main.py:64` | D12 |

### Verdict (machine 5) in detail

Order matters, and the last cap wins:

1. `contradicts > 0`, the AI says "insufficient" at 0.8 or more -> **off topic**: the ratings against the
   post are ignored and shown as "related".
2. Otherwise `contradicts > 0` and `supports == 0` -> **refuted** (at most 30).
3. Both -> **disputed**. Only `supports` -> **supported**. Neither -> **unjudged**. In a refuted or
   supported result the AI's own opinion is shown as a reason but changes nothing.
4. AI or edited image: at most 50 when supported, otherwise 32. Caption mismatch: 50 or 38.
5. Stale image: at most 50 when supported, otherwise 28.
6. Unjudged, disputed and off-topic results become "uncertain" (40 to 59), unless the image is stale, AI
   or edited.

## Extension popup (`apps/extension/src/popup/Popup.tsx`)

| # | Machine | States and transitions | Where | Gap |
|---|---|---|---|---|
| 14 | View | `empty`, `loading`, `result`, `error`. Cancel returns to `result` if there is an old one, else `empty`. Any change to the text, date or image goes to `empty` | `apps/extension/src/popup/Popup.tsx:101` | - |
| 15 | Newest request wins | `abortRef` holds the current request; anything older stops | `apps/extension/src/popup/Popup.tsx:138` | - |
| 16 | Page read | idle -> asking the tab -> script injected -> read or not available; on open it verifies by itself at 20 characters or more | `apps/extension/src/popup/Popup.tsx:218` | - |
| 17 | Image | none, file chosen, link only, or link downloaded to a file | `apps/extension/src/popup/Popup.tsx:98` | - |
| 18 | Post details | manual -> page details (link, date, author) -> manual, when the text is no longer part of the page's text or a demo is loaded | `apps/extension/src/popup/Popup.tsx:97` | - |
| 19 | Feedback | closed -> open -> sending -> closed, or still open after an error | `apps/extension/src/popup/Popup.tsx:105` | - |
| 20 | Small view states | result tab, reason open or closed, heatmap shown or hidden, drop zone dragging or error, toast shown for 4 s | `apps/extension/src/components/` | - |

> ⚠️ The popup keeps the view, the result, the text, the image and the page details in separate
> `useState` values, so impossible combinations are easy to create, such as an old verdict under new text.
> Every new way to change the post must call `discardResult`, and `leavePage` if it replaces the text.

Related: [[request-flow]], [[verdict-and-evidence]], [[extension]].
