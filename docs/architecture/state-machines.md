---
title: Implicit state machines
type: architecture
created: 2026-12-19
updated: 2027-01-01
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
  - code: apps/api/core/body_limit.py
  - code: apps/api/core/config.py
  - code: ml/image/trufor.py
  - code: apps/api/main.py
  - code: apps/extension/src/popup/Popup.tsx
  - code: apps/extension/src/components/FeedbackSheet.tsx
verified_at: 9a162ba
---

# Implicit state machines

None of these is written as a state machine in the code: the state is spread over flags, optional
values and status strings. "Gap" marks a transition that is missing or wrong; each gap is described in
[[known-defects]]. Machines 21 to 27 were added in the audit of 2026-12-24, 28 and 29 on 2026-12-25,
30 and 31 on 2027-01-01.

## Backend

| # | Machine | States and transitions | Where | Gap |
|---|---|---|---|---|
| 1 | Request | size checked -> rate checked -> validated -> cached (return) or running -> scored -> saved -> cached -> logged. A failed save is logged and the result still returned | `apps/api/routers/verify.py:617` | - |
| 2 | Branch status | `ok`, `skipped` (nothing to check), `unavailable` (no model, or it crashed) | `apps/api/routers/verify.py:91` | - |
| 3 | Fact-check search | no key -> failed; up to six searches in 8 s, stopping at the first with a rating that matches the post -> found; otherwise the first fact-checks of other claims (as related), empty, or incomplete (what was found is kept) if any search failed or the time ran out. A post not in English is then searched again in English (machine 21): complete if both searches completed, or if only the English one failed and its own language found a rating | `apps/api/evidence/live_lookup.py:125`, `apps/api/routers/verify.py:156` | - |
| 4 | Evidence item | found -> allowlisted -> rated or unrated -> link ok, 403 accepted, or dropped -> supports, contradicts or related | `apps/api/routers/verify.py:256`, `apps/api/evidence/link_check.py:96` | - |
| 5 | Verdict | ratings that do not prove the post true or false become related (machine 22); then unjudged, supported, refuted or disputed; then caps for a picture that is AI-made, edited, does not match or was online earlier | `apps/api/fusion/early.py:29` | D1 |
| 6 | AI check | off; Gemini for 20 s (busy or no answer: ask again; limit longer than the time left: give up) -> usable answer, else Groq for the last 10 s -> usable answer, else failed. Without a Groq key Gemini gets all 30 s. An answer without a caption call for a post with an image is not usable. A Groq answer loses its fact-check answers and an "edited" call | `apps/api/llm/mm_verifier.py:551` | - |
| 7 | Stale image | no claimed date (never flagged, but the first date online is told); dated -> fresh, older by the camera's date only (a reason, no effect), or online earlier. An earlier copy online wins over the camera's date | `apps/api/evidence/reverse_image.py:209` | - |
| 8 | Result cache | absent -> stored (24 h, 256 entries) -> expired or pushed out. Not stored when a search for ratings, the AI check, Wikipedia, a model or the save failed, or when a rating counts but Gemini gave no answer about it | `apps/api/routers/verify.py:975` | - |
| 9 | Explanation cache | always stored -> expired or pushed out -> 404 | `apps/api/routers/verify.py:978` | - |
| 10 | Feedback review | pending -> approved or rejected (final: 409), in one conditional update | `apps/api/routers/admin.py:86` | - |
| 11 | Rate limit, per client | under the limit -> full (429) -> under, as hits leave the 60 s window. 20 a minute, for checks and feedback; an IPv6 client counts as its /64 network; quiet clients are forgotten past 10,000 | `apps/api/core/rate_limit.py:22` | - |
| 12 | RSS feed cache | absent -> fresh (15 min) -> expired. A failed fetch is not stored | `apps/api/evidence/live_lookup.py:304` | - |
| 13 | Startup | not development, with the example admin token or salt or a short token -> refuses to start. Otherwise each model is loaded or replaced: trained model or fallback (TF-IDF, ELA, empty index), CLIP or unavailable, TruFor or file data only, Google's fact-check file or none (missing, or built with another embedder) | `apps/api/main.py:85` | D12 |
| 21 | English translation, once per post | not asked -> asking -> English, `""` (Gemini off) or failed. 15 s in all; a request still open after 5 s is dropped and sent again. Shared by machines 3 and 23, so a post costs at most one translation | `apps/api/routers/verify.py:105`, `apps/api/llm/mm_verifier.py:293` | - |
| 22 | Does a rating count | not a rating -> counts. Gemini answered about it -> counts only if it proves what the stance says ("refutes" for contradicts, "confirms" for supports). Its overall answer is "insufficient" -> no supporting rating counts. No answer (Gemini off or failed, or Groq answered) -> counts only if found by the post's own words, not by a translation or by meaning (Google's fact-check file). A rating that does not count becomes related, and if the AI check is on, nobody judged it and no other rating decided, the user is told that the check is incomplete (not for a picture without words); one whose page answered 403 is dropped | `apps/api/routers/verify.py:435` | D1 |
| 23 | Caption check language | no image, or a language CLIP was measured on -> checked as written. Other language -> checked in English if machine 21 gives English, else `unavailable` | `apps/api/routers/verify.py:131` | - |
| 24 | Image link fetch | empty -> none. Each of up to 3 hops: the host is looked up, refused if any address is private, and the request goes to that checked address; a redirect starts the next hop, anything but 200 gives none; a compressed reply gives none; the body is cut off past the size limit, and everything stops after 15 s | `apps/api/routers/verify.py:569` | D18 |
| 25 | Request size and origin | a POST from an unknown website -> 403; without `Content-Length` -> 411; over the image limit plus 1 MB -> 413; else passed on | `apps/api/core/body_limit.py:21` | - |
| 26 | Where TruFor runs | GPU -> out of memory -> this photo on the processor -> back to the GPU. One photo at a time (lock) | `ml/image/trufor.py:142` | - |
| 27 | Image AI call | the file's own "made with AI" label -> AI image, whatever Gemini says; else Gemini's call; else none | `apps/api/fusion/early.py:100` | - |
| 28 | Image work slots | waiting -> one of 2 slots -> free. Each hash, analysis, caption check and heatmap takes a slot of its own | `apps/api/routers/verify.py:540` | - |
| 29 | Words in a picture | text typed, or no picture -> not read. Picture alone -> reading (15 s) -> words, which are from then on the post's text; no words; or not read (AI off, busy or too slow), which is not cached | `apps/api/routers/verify.py`, `_words_in_picture` | - |
| 30 | Wikipedia's sentence | a rating or an earlier copy of the picture decided, no text, or no Gemini key -> not asked. Gemini just failed, or 50 s are over -> failed. Else asking (10 s) -> no fitting article or sentence; a sentence, with a translation unless the reader uses English; or failed (also only the translation), which is not cached | `apps/api/routers/verify.py`, `_ask_wikipedia` | - |
| 31 | Search by picture | no address, a private one, or one with a password -> not asked. Else fact-checks (each counts only if Gemini confirms it, machine 22), none (also when Google cannot load the picture), or failed, which makes the check incomplete like machine 3 | `apps/api/routers/verify.py`, `_search_by_picture` | - |

### Verdict (machine 5) in detail

Order matters. Caps add up: each can only lower the score, so the lowest one applies:

1. A rating that does not prove the post true or false becomes "related" (machine 22,
   [[adr-0014-what-a-fact-check-proves]]).
2. `contradicts > 0` and `supports == 0` -> **refuted** (at most 30).
3. Both -> **disputed**. Only `supports` -> **supported**. Neither -> **unjudged**. In a refuted
   result the AI's own opinion is shown as a reason but changes nothing. In a supported one it cannot
   lower the score, but "supported" at 0.7 or more can raise it (71 to 83 in one case), unless the image
   is AI, edited or does not match.
4. Supported, but the picture is AI-made or edited (machine 27), does not match, or was online earlier: at most 50.
5. Not supported, and the picture was online earlier (machine 7): at most 28.
6. Unjudged and disputed results become "uncertain" (40 to 59), unless the picture was online earlier
   ([[adr-0020-what-a-picture-can-prove]]).

> ⚠️ Machines 8 and 22 must agree. While the AI check is on, a rating that counts without Gemini's answer
> is a guess, so that result is not cached (`apps/api/routers/verify.py:818`). If you let more ratings count
> without an answer, keep them out of the cache too. With the AI check off, results are cached as usual.

## Extension popup (`apps/extension/src/popup/Popup.tsx`)

| # | Machine | States and transitions | Where | Gap |
|---|---|---|---|---|
| 14 | View | `empty`, `loading`, `result`, `error`. Cancel returns to `result` if there is an old one, else `empty`. Any change to the text, date or image goes to `empty` and forgets the kept check. After 60 s `loading` becomes `error` (timeout). A 429 has its own message | `apps/extension/src/popup/Popup.tsx:129` | - |
| 15 | Newest request wins | `abortRef` holds the current request; anything older stops | `apps/extension/src/popup/Popup.tsx:137` | - |
| 16 | Page read | idle -> asking the tab -> script injected -> read or not available. It never starts a check; on open a kept check of the same page is shown instead (`loadCheck`). `readRef` counts reads, so an older read that is still loading its image cannot overwrite a newer one | `apps/extension/src/popup/Popup.tsx:280` | - |
| 17 | Image | none, file chosen, link only, or link downloaded to a file | `apps/extension/src/popup/Popup.tsx:126` | - |
| 18 | Post details | manual -> page details (link, date, author) -> manual, when the text is no longer part of the page's text or an example is loaded. Clearing the text stays on the page only while the page's picture is there. After a check of that picture alone, typed words keep the picture and date and drop the hidden link and author | `apps/extension/src/popup/Popup.tsx:125` | - |
| 19 | Feedback | closed -> open -> sending -> closed, or still open after an error. The server accepts a saved result, or one still in the explanation cache | `apps/extension/src/popup/Popup.tsx:133` | - |
| 20 | Small view states | result tab, reason open or closed, heatmap shown or hidden, drop zone dragging or error, toast shown for 4 s (it no longer catches clicks) | `apps/extension/src/components/` | - |

> ⚠️ The popup keeps the view, the result, the text, the image and the page details in separate
> `useState` values, so impossible combinations are easy to create, such as an old verdict under new text.
> Every new way to change the post must call `discardResult`, and `leavePage` if it replaces the text.

Related: [[request-flow]], [[verdict-and-evidence]], [[extension]].
