---
title: Live demo guide
type: operation
created: 2026-12-15
updated: 2026-12-25
sources:
  - code: config/sources.yaml
  - code: apps/extension/src/popup/Popup.tsx
  - code: retrieval/image_index.py
verified_at: 10e719b
---

# Live demo guide

How each step works is on [[verdict-and-evidence]]. Everything below was run end to end on 2026-12-15 with the real models, the FactDrill index and a
Google Fact Check API key. Scores can change a little when Google's index or the news feeds change.

## Before the demo

1. In `Pramaan/`, put `GOOGLE_FACTCHECK_API_KEY=...` in `.env` (copy `.env.example` first). Without
   it nearly every post reads "Uncertain".
2. Start the API (first start takes about a minute while the models load):

   ```powershell
   .venv\Scripts\Activate.ps1
   uvicorn apps.api.main:app --port 8000 --no-proxy-headers
   ```

   Open <http://localhost:8000/health>: `models_loaded` must be `true`. That does not cover the
   demo files: check that `retrieval/index/image_hashes.jsonl` exists (about 160 lines) and that
   the two CASIA images named below exist. To rebuild the index, follow `docs/artifacts.md`; the
   CASIA images come from `python -m ml.image.prepare_casia` (needs the CASIA v2 download, see
   the README).
3. Build and load the extension:

   ```powershell
   cd apps\extension
   npm ci
   npm run build
   ```

   In Chrome open `chrome://extensions`, turn on Developer mode, choose "Load unpacked" and pick
   `apps/extension/dist`. Pin the Pramaan icon.
4. Rehearse each post once: the first request after starting is the slowest.

> ⚠️ Restart the API after rebuilding `retrieval/index/image_hashes.jsonl`: it reads the file only
> at startup (`apps/api/main.py:111`), so a running API keeps matching against the old index.

## Posts that work (paste into the popup, press "Verify post")

Scores below are from live runs of these posts through the API on 2026-12-15 with a Google Fact
Check key (not saved in `docs/results/`, so unverified). Google's
results change over time, so a score can move by a few points.

| Post | Expected | Why |
|---|---|---|
| Drinking hot water kills the coronavirus | about 20-28, Likely misleading | AFP Fact Check rates it False |
| 5G कोरोना वायरस | about 28, Likely misleading | Alt News (Hindi) |
| Garlic cures coronavirus | about 24, Likely misleading | AFP Fact Check |
| UNESCO declared Jana Gana Mana the best national anthem in the world | about 18, Misleading | Factly, Snopes, Fact Crescendo |
| Bill Gates wants to implant microchips through the COVID vaccine | about 28, Likely misleading | Snopes |
| PM Modi inaugurated the new Pune metro line today | about 52, Uncertain | No fact-check: shows the system saying it does not know |

Open the **Sources** tab to show the fact-check links, and **Why** for the branch scores and the
highlighted words (the word model is marked experimental and does not change the score).

## The headline example: an old photo shared as today's news (Marathi)

1. In the popup, switch the language to मराठी.
2. Text: `पुणे येथे आज मोठा पूर आला आहे, हा फोटो आजचा आहे`
3. Post date: today.
4. Drop the image `data/raw/clip_eval/images/324f3df85aec.png` (a photo BOOM fact-checked in 2019).
5. Expected: about 28, Likely misleading, with the reason "the attached photo appeared online before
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
> fact-check rating the score stays in the Uncertain range (40-59); the editing warning is a reason.

## Say this if asked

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
