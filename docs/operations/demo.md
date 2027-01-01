---
title: Live demo guide
type: operation
created: 2026-12-15
updated: 2027-01-01
sources:
  - code: config/sources.yaml
  - code: apps/extension/src/popup/Popup.tsx
  - code: apps/extension/src/lib/examples.ts
  - code: apps/extension/src/lib/verdict.ts
  - code: retrieval/image_index.py
  - code: scripts/start_demo.py
verified_at: 9a162ba
---

# Live demo guide

How each step works is on [[verdict-and-evidence]]. The posts below were checked on 2026-12-25 with the real models,
internet, Google's fact-checks and Gemini. Scores can move by a few points when Google's index or the news changes.

## Once, on the demo laptop

1. `.env` needs `GOOGLE_FACTCHECK_API_KEY` and `GEMINI_API_KEY` (copy `.env.example`), and `USE_MM_LLM=true`. Without the
   first, nearly every post reads "Uncertain".
2. The models, the indexes and the CASIA pictures must be there (`docs/artifacts.md`, README).
3. Build the extension and load it:

   ```powershell
   cd apps\extension
   npm ci
   npm run build
   ```

   In Chrome open `chrome://extensions`, turn on Developer mode, choose "Load unpacked" and pick
   `apps/extension/dist`. Pin the Pramaan icon. After a new build, press the reload arrow on that page.

## On the day

1. Plug in the charger and connect to your own hotspot. A college network may block Google or Gemini.
2. In the project folder:

   ```powershell
   .venv\Scripts\python scripts\start_demo.py
   ```

   It starts the server, sends every post of this page as the popup would, and says for each whether the answer is as
   expected and what is wrong if not. Go on when it says "12 of 12". It takes about two minutes and 20 of the 500
   Gemini requests you have for the day. A post that fails is tried once more, so a "PROBLEM" followed by "ok" for the same
   post is fine. Leave the window open.
3. Open the popup and check one post by hand.

> ⚠️ The popup only talks to port 8000. If another program uses it, the popup reaches the wrong server. The start command
> refuses. It names a Docker container: run `docker stop <name>`. Otherwise close the window of an earlier server;
> `Get-Process -Id (Get-NetTCPConnection -LocalPort 8000 -State Listen).OwningProcess` shows which program it is.

> ⚠️ The answers of the start check stay in the server's memory for 24 hours, so those posts are instant in the popup.
> If asked, say so: they were checked for real a few minutes before. A new post takes 4 to 10 seconds.

> ⚠️ A kept answer belongs to one popup language. Use हिन्दी for the Hindi poster, मराठी for the flood photo and English for
> the rest, and switch back after each: the popup remembers its language, and in another one the post is checked anew.

> ⚠️ The API reads `retrieval/index/image_hashes.jsonl` only at startup: restart it after a rebuild.

**If something fails.** No internet: the photo checks still work, and the popup says the fact-check search did not finish.
Gemini does not answer (500 requests a day, 15 a minute): most false posts then read "Uncertain", also in English, because only
a fact-check found by the post's own words still counts, and the words in a picture are not read; type them instead. The server
stops: run the start command again. Keep a screen recording of a good run as a last resort.

> ⚠️ Run no measurements on the day before or the day of a demonstration. They use up the 500 requests, which come back at
> about 13:30 Indian time. When that happened in a test on 2027-01-01, 5 of 23 false posts were caught instead of 21 (no true
> post was called misleading).

## Posts that work (paste into the popup, press "Verify post")

The links "Example: Health", "Example: 5G (HI)" and "Example: Metro" fill in three of these posts, so nothing has to be typed.
They only fill in the form: press "Verify post" for the check, which is a real one.

| Post | Result on 2026-12-25 | Why |
|---|---|---|
| Lemon and hot water cure cancer | 20 to 24, Likely misleading | several fact-checkers |
| Garam nimbu paani peene se cancer theek ho jata hai | 24, Likely misleading | the same, in Hindi typed in English letters |
| 5G कोरोना वायरस | 18, Misleading | Hindi fact-check |
| Garlic cures coronavirus | 18, Misleading | a fact-checker rates it False |
| UNESCO declared Jana Gana Mana the best national anthem in the world | 18, Misleading | several fact-checkers |
| Bill Gates wants to implant microchips through the COVID vaccine | 18, Misleading | a fact-checker rates it False |
| PM Modi inaugurated the new Pune metro line today | Uncertain (52) | No fact-check: shows the system saying it does not know |

The popup shows a number only when a fact-check or an earlier copy of the picture decided the result; the start command
prints the number of an uncertain one too.

Under a decided result stand the names of the fact-checkers, as links, and **Copy a reply**: it copies an answer for a
family group, with the claim and the links. Paste it into Notepad to show it.

Open the **Sources** tab to show the fact-check links, and **Why** for the branch scores and the
highlighted words (the word model is marked experimental and does not change the score). Opening a source closes the
popup; open it again on the same page and the result is still there.

## A picture with the message in it (no typing)

Most forwards look like this. The two pictures are our own samples; each says so at the bottom.

1. Clear the text field if the popup filled it, and leave it empty.
2. Switch the popup to हिन्दी and drop `data/samples/demo_poster_hi.png` (Hindi, "hot lemon water cures cancer"), or stay
   in English and drop `data/samples/demo_poster_laptop.png` ("the Central Government is giving free laptops").
3. Press Verify. Expected: about 30, Likely misleading. "Words read from the picture" shows what was read.

> ⚠️ The words are read by Gemini, not by a model of ours. Say so if asked ([[adr-0019-words-in-a-picture]]).

## A true post that nobody fact-checked

Type "Droupadi Murmu is the President of India". It reads "Uncertain", because no fact-checker rated it, and under it
stands one sentence from Wikipedia with a link (checked on 2027-01-01). In another popup language the sentence is also
translated. Only 10 of 27 true posts in our last test had such a sentence ([[adr-0021-wikipedia-and-picture-search]]),
so try any other post before the demonstration.

> ⚠️ Say that the Wikipedia sentence does not count for the verdict, and that it was chosen and translated by an AI.

## Ask PIB Fact Check

Check "PM Modi inaugurated the new Pune metro line today". It reads "Uncertain", and the button "Ask PIB Fact Check" opens
the Government's WhatsApp hotline with the text filled in. It appears only on uncertain results.

> ⚠️ Show the button, but do not press Send in WhatsApp: that is a real message to a Government office.

## The headline example: an old photo shared as today's news (Marathi)

1. In the popup, switch the language to मराठी.
2. Text: `पुणे येथे आज मोठा पूर आला आहे, हा फोटो आजचा आहे`
3. Post date: today. Without a date the popup only tells that the photo was already online on 2019-08-22 and counts
   nothing (it then reads "Uncertain"). Showing both, one after the other, explains the difference well.
4. Drop the image `data/raw/clip_eval/images/324f3df85aec.png` (a photo BOOM fact-checked in 2019).
5. Expected: 28, Likely misleading, with the reason "the attached photo appeared online before
   the claimed date" and the 2019 BOOM link under **Why**.

Only images in the local index (158 FactDrill fact-check images and 4 viral AI images: the line count of
`retrieval/index/image_hashes.jsonl`, as printed by `python -m retrieval.image_index`) are
recognised this way. This demo
uses the indexed file itself; resized or recompressed copies still match, cropped ones (5%) do not.

## An edited image

Drop `data/interim/casia/test/tampered/Tp_S_NRD_S_B_ani00065_ani00065_00185.jpg` (one squirrel copied next to the
other, TruFor score 1.00) with any caption. The image check reports possible editing and the heatmap under **Why**
marks the edited part. Compare with `data/interim/casia/test/authentic/Au_ani_30168.jpg` (0.10), where nothing is
marked. TruFor was not trained on the first photo.

> ⚠️ This needs TruFor (`python -m ml.image.trufor`, see `docs/artifacts.md`). TruFor misses many careful edits, so
> never say that an unflagged photo is unedited. Say that TruFor is not ours, and credit GRIP-UNINA. With no
> fact-check rating the result stays "Uncertain"; the editing warning is a reason.

## Say this if asked

> ⚠️ Do not demo "Drinking hot water kills the coronavirus": it reads 20 or 40 depending on what Google answers at that
> moment. "Uncertain" is then correct: there is no fact-check of exactly this claim.

> ⚠️ Do not demo "Chandrayaan-3 landed on the Moon's south pole": it scores 28 from a rating of a
> different claim that shares its words. "RBI has announced new 500 rupee notes" now scores 52
> (uncertain): its only rating is for plastic notes that "do not feature Mahatma Gandhi", and a
> denial in the checked claim alone now blocks the rating. Rehearse any other post before using it.

- **Only a fact-checker's rating moves the verdict.** Word matching made a death hoax look credible in
  testing, and a ready-made language model failed our agreement test, so news and stored fact-checks
  are shown as "related" links instead.
- **Known false alarm:** a rating only counts when the checked claim shares at least half the
  words of the post's first claim sentence, but a different claim can still pass: "Chandrayaan-3 landed on the Moon's south pole"
  scores 28 from a rating of "China was first to land on the south pole". Say so if an examiner tries
  a true claim; it is in the error log (EA-21).
- **New or local claims** with no fact-check read "Uncertain": the system says when it does not know.
- **Measured results** are in the README section "What is measured, and what is not".
