# Pramaan — Final Project Report

> CDAAC Industry Project (Sr. No. 24) · Multimodal Regional-Language Misinformation Verification
>
> **Status 2026-12-15:** the text model, evidence search, image tampering model, image-caption match, API
> and extension are built, measured and tested end to end with live fact-check lookups. Learned fusion is
> **not** trained, and several PRD targets were missed or could not be measured. This report states what was measured and where. Plain-language summary: README,
> section "What is measured, and what is not".

---

## 1. Problem

Social-media misinformation across Indian regional languages (**Marathi, Hindi, Tamil, Bengali**) and Indian English frequently combines a caption with an out-of-context or manipulated image and misleading date/source metadata. Existing detectors exhibit three key gaps:

1. **English bias**: Models evaluated primarily on English benchmarks suffer high false-negative rates on Devanagari, Tamil, Bengali, and code-mixed posts.
2. **Unimodal blind spots**: A caption and an old photo may each look plausible alone, while the contradiction between claimed date/location and earliest visual appearance (`STALE_IMAGE`) is the strongest signal.
3. **Opaque verdicts**: Returning a bare `"Fake"` label without corroborating evidence or token/region attributions erodes user trust.

---

## 2. Related Work

- **Multilingual fact verification**: `XLM-RoBERTa`, `mBERT`, and `MuRIL` trained on `HinFakeNews`, `FactDrill`, `X-Fact`, `BanFakeNews`, and `MuMiN`.
- **Image manipulation & out-of-context detection**: `CASIA v1/v2`, `Columbia`, and `COVER` for splicing/copy-move forensics; Error Level Analysis (`ELA`) + EXIF provenance; `COSMOS` / `NewsCLIPpings` with multilingual CLIP alignment.
- **Explainable verification**: Post-hoc token attributions (`SHAP`, `LIME`), image heatmaps, and evidence-grounded retrieval-augmented verification.

---

## 3. Datasets & Justification

Full dataset cards, unified schemas (`RawPost`, `GoldItem`), binary label mappings, and licence-verification gates are documented in [docs/datasets.md](../datasets.md).

- **Multilingual coverage**: Combining `HinFakeNews` (`hi`), `BanFakeNews` (`bn`), `FactDrill` (13 Indian languages), `X-Fact`, and the Combined Indic Set covers all 5 target languages (`mr, hi, ta, bn, en`).
- **Custom Marathi/Hindi pipeline (`scraper/`)**: Offline crawler targeting regional fact-checkers (`BOOM Marathi`, `Alt News`) and public APIs (`Reddit`, `YouTube`, public `Telegram`, `Mastodon`), enforcing `robots.txt`, $\ge 1.5\text{ s}$ delay, PII scrubbing, salted author hashing, MinHash deduplication, and two-annotator review ($\kappa$).
- **Cross-dataset discipline (planned)**: train image forensics on `CASIA v2.0` and test on `CASIA v1.0 / Columbia / COVER` to expose dataset overfitting. Only CASIA v2 was available, so only the within-dataset test was run.
- **What was actually used**: `X-Fact` (style model), `FactDrill` (evidence search, image-caption test and reused-image index) and `CASIA v2` (image model, training and testing). `HinFakeNews`, the IEEE Indic set, `MuMiN`, `COSMOS`, `CASIA v1`, Columbia and COVER were not obtained (login or access needed, or not found). No Pramaan gold set exists: the scraper was never run on live sites. Status per dataset: [docs/datasets.md](../datasets.md) section 8.
- **Finding: two datasets that look ideal leak the label.** Zenodo 11408513 (Hindi, Marathi, real and fake) and BanFakeNews-2.0 were downloaded and tested. In the Zenodo sets the "fake" items are fact-check articles about rumours and the "real" items ordinary news, so a character TF-IDF baseline reaches **0.99 (Hindi) and 0.98 (Marathi)** macro-F1 on full text. Marathi "real" has only 707 distinct articles out of 10,000. After cleaning, MuRIL still scored 0.97 on Marathi, because the classes differ in genre (clickbait headlines against descriptions of videos and photos). These scores measure genre, not misinformation, and were not used. Details: [text_style_comparison.md](../results/text_style_comparison.md).
- **Most fact-check data holds only false claims.** X-Fact Hindi, Marathi and Bangla have almost no true claims, so a real-versus-fake model cannot be trained or fully scored for them.

---

## 4. Method (as built)

1. **Text branch (`ml/text/`, `apps/api/branches/text.py`)**: `xlm-roberta-base` fine-tuned on 10,124 X-Fact claims in 12 languages, balanced per (language, site), with temperature scaling fitted on validation data. Compared with a TF-IDF baseline and MuRIL. It is shown in the app as an *experimental writing-style signal* with highlighted words and **has no effect on the verdict**.
2. **Image branch (`ml/image/`, `apps/api/branches/image.py`)**: ELA statistics, EXIF extraction (before stripping), 64-bit dHash, and `google/vit-base-patch16-224` fine-tuned on CASIA v2 (`ml/image/prepare_casia.py`, `ml/image/train_casia.py`); in the app, TruFor has replaced this ViT. For training, every image is re-saved as JPEG first, because all authentic CASIA images are JPEG and most tampered ones TIFF, and the split is by source photo so no scene is in two splits. The `STALE_IMAGE` check compares the claimed date with EXIF and with an index of 158 fact-checked FactDrill images (`retrieval/image_index.py`); it needs a claimed date. Image-caption match uses multilingual CLIP (`clip-ViT-B-32-multilingual-v1` with `clip-ViT-B-32`), only for English, Hindi and Marathi, where it was measured to work.
3. **Verdict (`apps/api/fusion/early.py`)**: hand-set rules, not a trained or calibrated model. Only a fact-checker's rating (Google Fact Check, or a labelled stored document) can mark a post supported or contradicted; news and unrated fact-checks are "related". Without a confirming rating, or a reused image, or the optional AI model flagging the image, the result is "uncertain" (score at most 59). The learned fusion code in `ml/fusion/` was tested on synthetic data only and is not used at run time.
4. **Evidence engine (`retrieval/`, `apps/api/evidence/`)**: `multilingual-e5-base` embeddings of 22,371 FactDrill fact-checks, searched with FAISS (NumPy fallback); live Google Fact Check and allowlisted news and RSS lookups; SSRF-safe link validation against [config/sources.yaml](../../config/sources.yaml); optional Gemini verifier (`USE_MM_LLM=false` by default). Stored matches are displayed but not judged.

---

## 5. Experiments and results

| Area | Result | Reading |
|---|---|---|
| Evidence search | 22,371 documents. Whole claim text: Recall@1 0.607, Recall@5 0.837. First sentence only (what the live lookups send): Recall@1 0.343, Recall@5 0.525 | PRD target 0.70 met only for whole text. 2,000 sampled claims in the fact-checker's wording, so optimistic for real posts ([retrieval_factdrill.json](../results/retrieval_factdrill.json)) |
| Similarity cut-off | 0.8467. 95% of claims' own articles clear it for whole text, 48% for one sentence; the best *other* article clears it 97% / 63% of the time | The cut-off does not reject near misses: matches are often about other stories |
| Agreement model (mDeBERTa NLI) | **Gate failed.** On the fact-check of the claim itself it said "contradicts" 12.7% of the time (needed 70%); 4 of 6 similar-event pairs wrongly "contradicts"; 26 of 30 hand-written pairs right | Not used; stored matches shown as "related" ([stance_eval.json](../results/stance_eval.json)) |
| Writing-style model | XLM-R mean per-language macro-F1 0.584, TF-IDF 0.563, MuRIL 0.334 (chance 0.50). 33% of real test claims flagged misleading | Weak; overall macro-F1 0.594 is no better than TF-IDF's 0.595. One untuned 3-epoch run each ([text_style_comparison.md](../results/text_style_comparison.md)) |
| Hindi / Marathi / Bangla misleading recall (X-Fact, never trained on) | XLM-R 0.631 / 0.575 / 0.711 | Marathi target of 0.75 was on the PRD gold set, which does not exist: **not measured there**, and below 0.75 on X-Fact. False alarms are not measurable (one true claim in these sets) |
| Link validation | Before the fix, a 40-claim sample lost 28 of 141 links: 16 `hindi.boomlive.in` 403s, 11 off the allowlist, 1 failure | Now: an identifying User-Agent (AP News answered 403 without one), 403 accepted for Google Fact Check ratings, six fact-checkers added. 1.6% of FactDrill documents remain off the allowlist (was 21%) |
| Image tampering (our ViT, replaced in the app by TruFor, see section 9) | Held-out CASIA v2 (1,108 images): accuracy 0.781, macro-F1 0.753, tampered recall 0.677, real images flagged 0.168. ELA baseline: 0.781 / 0.753 / 0.679 / 0.170 | **The ViT is no better than six ELA/EXIF features.** The app flagged at 0.60: tampered recall 0.499, real images flagged 0.110. Recall for tampered images first saved as TIFF (0.70) and JPEG (0.63) cannot rule out a compression cue (few JPEG originals). Grad-CAM's peak is in the edited area for 8.0% of 365 masked images, chance 8.0% ([gradcam_casia.md](../results/gradcam_casia.md)). Other datasets untested ([image_casia.md](../results/image_casia.md)) |
| Image-caption match (CLIP) | 162 pairs (81 images, own or another same-language headline), threshold from the other half: ROC-AUC 0.765 overall; en 0.963, hi 0.826, mr 0.758, ta 0.386 | For en+hi+mr, the languages the app checks: AUC 0.852 (95% CI 0.79-0.91), 63.5% of mismatches caught, 9.5% of matched pairs flagged. Those languages were chosen from these results, and the threshold was set with Tamil included (0.2255 without), so this is optimistic. Tamil no better than chance (CI 0.23-0.58); Bengali untested ([clip_factdrill.md](../results/clip_factdrill.md)) |
| Tamil and Bengali captions in English | 80 pairs each, app's threshold: Tamil ROC-AUC 0.527 as written, 0.791 in English (95% CI 0.69-0.88); Bengali 0.547 and 0.893 (0.82-0.95). About half of the mismatches caught; 5 of 40 and 0 of 40 matched pairs flagged | Now used by the app when Gemini is on. The Bengali captions are translated English headlines, so optimistic ([clip_via_english.md](../results/clip_via_english.md)) |
| AI-image check (Gemini) | 40 images drawn at random (fixed seed) from the Defactify test split: 8 of 20 AI images flagged (40%, 95% CI 22-61%), 1 of 20 real photos (5%, CI 1-24%), and that photo had been edited. By generator: DALL-E 3 4/4, SD 2.1 2/4, SDXL 2/4, SD3 0/4, Midjourney 6 0/4. The local ViT flagged 7/20 AI and 7/20 real | **Misses most realistic AI images**; "no signs found" is not proof, and the popup says so. Small test, one run, 2026-12-18 (unverified: no saved record). Google answers `gemini-2.5-flash` requests with `gemini-3.5-flash-lite` (its replies name the model; the start date, 2026-12-01, is unverified), so that is the model measured. `gemini-3.8-flash` could not be tested: 20 free requests a day |
| AI-image check (Groq backup, `qwen/qwen3.8-27b`) | Same 40 images: 13 of 20 AI images and 5 of 20 real photos flagged. Counting only "AI-generated" answers: 8 of 20 and 0 of 20 (unverified: no saved record) | It calls single photos "collages" (4 of the 5 real photos; the fifth had been edited) and counts three circles in a drawing of one, so the app ignores its "edited" answers. That rule was chosen on these images, so 8/20 and 0/20 are optimistic |
| Explanations | 60 X-Fact claims: deletion drop / insertion gain, word removal 0.101 / 0.084 (112 ms), LIME 0.109 / 0.117 (438 ms), SHAP library 0.099 / 0.110 (2,917 ms) | Similar deletion drop; word removal's insertion gain is 25-30% lower (no intervals; deletion by single words favours word removal). The app keeps it for speed ([explain_xlmr.md](../results/explain_xlmr.md)) |
| Live end-to-end check | With a Google Fact Check key: "Drinking hot water kills the coronavirus" 20 (28 earlier; live Google results vary), "5G कोरोना वायरस" 28, "Garlic cures coronavirus" 24, "UNESCO declared Jana Gana Mana the best national anthem" 18; an indexed 2019 image posted as "today in Pune" (Marathi) 28 with the reused-image reason; a real photo captioned "A photo of an animal" 59 | **False alarm:** "Chandrayaan-3 landed on the Moon's south pole" (true) 28, from a rating of "China landed first" (EA-21); "RBI has announced new 500 rupee notes" was 28 from a rating about plastic notes; after the two-way denial check it is 52 (uncertain). 50 true Tamil X-Fact claims: 0 misleading, but 0 got a rating, so wrong matches are untested there ([true_claims_live.md](../results/true_claims_live.md)). Timings not recorded |
| English search for regional posts | 35 hand-written Hindi, Marathi, Tamil and Bengali posts, live with Gemini on: false posts called misleading 5 of 21 without it, 13 of 21 with it; true posts 0 of 14 both times (`docs/results/regional_search.md`) | Small set of well-known rumours, not an accuracy figure. Needs `USE_MM_LLM` |
| API speed | Median 0.83 s, p95 3.3 s per request on a laptop with the real model, mostly link checks (implementer measurement before the Google fallback searches were added; not in `docs/results/`) | The Google lookup can now make up to six searches, capped at 8 s in total, so posts with no fact-check are slower; not re-measured. 40 claims only; text-only and text-plus-image requests were not timed separately, so the PRD P1/P2 targets are not formally checked |
| Tests | 234 Python tests and 15 extension tests pass; ruff, black, mypy clean | Also pass without the models and index |
| **Not done** | ViT on CASIA v1 / Columbia / COVER, CLIP on COSMOS, learned fusion on real data, MM-LLM ablation, user study (n >= 15) | `make eval` and the `*_sample*` files in `docs/results/` are smoke tests on tiny or synthetic data: do not quote them as results |

Known measurement flaws are listed in [ERROR_ANALYSIS.md](ERROR_ANALYSIS.md).

---

## 6. Explainability (as built)

- **Text attributions**: word-removal attribution (`text_shap.py`) shown as highlighted words with the experimental model. Compared with LIME and the SHAP library (partition explainer, sub-word scores summed per word) on the trained XLM-R: similar deletion drop, lower insertion gain for word removal, which is the fastest ([explain_xlmr.md](../results/explain_xlmr.md)).
- **Image saliency**: TruFor's map of the edited area, drawn only on a flagged photo (`apps/api/explain/gradcam.py`); its peak was inside the box around the pasted piece in 100 of 120 photos. Without TruFor an ELA map is shown, and labelled as such. Our earlier map, Grad-CAM from the ViT, **did not locate edits**: on 365 CASIA test images with tamper masks the map's peak falls inside the edit 8.0% of the time, the same as chance (ELA map 11.0%).
- **Localized reasons**: up to 5 plain-language bullets in `en, mr, hi, ta, bn`. The Hindi, Marathi, Tamil and Bengali wording has not been checked by a native speaker.
- **User study (n >= 15)**: not done.

---

## 7. System Architecture & UI

- **Backend**: FastAPI (`apps/api/main.py`) loading branches and indexes once at lifespan startup, executing CPU inference in threadpools and external lookups asynchronously in parallel, with 24 h TTL LRU caching, per-IP rate limiting (`429`), SQLAlchemy persistence (salted post hashes only), and bearer-protected `/v1/admin/feedback`.
- **Extension**: Chrome MV3 extension (`apps/extension/`) built with React 18, TypeScript (`strict: true`), Vite, locally bundled `@fontsource` Latin/Devanagari/Tamil/Bengali fonts, CSS design tokens ([DESIGN_SYSTEM.md](../../DESIGN_SYSTEM.md)), 5-language `i18next`, content-script DOM extractors (`X`, `Facebook`, `OpenGraph`), `Dropzone`, `HeatmapOverlay`, `ImageCompare`, `FeedbackSheet`, and links that fill in real example posts.

---

## 8. Ethics, Privacy & Limitations

- **Privacy**: Raw post text is never stored in `verifications` or logs; only salted SHA-256 hashes are persisted unless a user explicitly submits feedback. To check a post, its claim and the address of its picture go to Google Fact Check, the claim to NewsAPI and Wikipedia, and with the AI check on its text and image go to Google Gemini or Groq; the popup says so. Nothing is sent before the user presses Verify.
- **Security**: SSRF IP blocking with the checked address used for the download, 5 s external timeout, 5 MB upload and 20-megapixel limits, 20 requests a minute per address, EXIF stripping after extraction, no example secrets in production, and server-side-only API keys. The Docker setup still cannot give a real verdict.
- **Limitations**:
  - Social platforms (X, Facebook) restrict automated scraping; dataset collection prioritizes fact-checkers and public APIs.
  - `COSMOS` / `NewsCLIPpings` are English-centric and require caption translation for Indic evaluation.
  - `STALE_IMAGE` depends on EXIF availability or prior indexing of archival visuals in local pHash / external reverse search, and on the post having a claimed date.
  - Without a Google Fact Check API key nearly every post reads "uncertain"; the verdict rests on fact-checker ratings, which is a deliberate choice after word-matching produced confidently wrong verdicts (see ERROR_ANALYSIS EA-13).
  - A rating for a similar but different claim can still set the verdict, above all when Gemini is off or does not answer, and negation handling is one-way and English-centred.
  - Evidence from FactDrill covers 2013-2020 only, and 1.6% of its documents are on sites outside the allowlist.
  - The AI-image check misses most realistic AI images (8 of 20 caught in a small test), so a post with a convincing AI photo can still score high.
  - The image model is tested only on CASIA v2; the image-caption check only on fact-checked images (easier than real out-of-context posts), and Tamil and Bengali only through an English translation, with Bengali tested on translated headlines.

---

## 9. Future Work

### Tested on 2026-12-20

Small sets of well-known claims, so not accuracy figures.

**Google's downloadable fact-check collection: added** (28,369 rated claims on our allowlist, searched by meaning). A first test found more false posts (regional 17 of 21 instead of 13, English 20 of 28 instead of 14) but called 3 of 38 true posts misleading instead of 1. The cause was the question to Gemini, which now asks what each fact-check proves about the post. On 50 new posts with the same evidence, the old question counted a rating against 6 of 27 true posts and the new one against 1 of 27; both caught 20 of 23 false ones. Through the whole live app, with Gemini on, the new version called 1 of the 27 true posts and 21 of the 23 false ones misleading; the other 26 true posts read "uncertain", not credible; repeated on 2027-01-01 with one more publisher (35,462 claims), it called none of the 27 and again 21 of the 23 misleading ([held_out_posts.md](../results/held_out_posts.md), [ADR-0014](../decisions/adr-0014-what-a-fact-check-proves.md)). The collection's licence still has to be confirmed.

**Community Forensics**, an open AI-image detector (CVPR 2025): it caught 2 of 20 AI images, where Gemini flagged 8 of the same 20 (7 as AI-generated, 1 as edited), and flagged none of 180 real photos. Our copy gave the same scores as its authors on their five example images. Not added.

**TruFor**, an open detector of edited photos (GRIP-UNINA, CVPR 2023): much better than our ViT, so **the app now uses it** ([ADR-0016](../decisions/adr-0016-trufor-finds-edits.md)). The test used 38 ordinary photos that neither model was trained on (18 news, 20 everyday), with a piece of another photo pasted in, or a piece of the same photo copied, by a script (2026-12-20, scratch run; unverified: no saved record):

| 38 photos each | Our ViT (at 0.60) | TruFor (at 0.90) |
|---|---|---|
| Pasted piece, caught | 15 | 27 |
| Copied piece, caught | 14 | 24 |
| Pasted piece, after shrinking and re-saving like a messaging app, caught | 17 | 25 |
| Copied piece, after the same, caught | 16 | 13 |
| Unedited photos, wrongly flagged | 13 | 1 |

**Our ViT is close to guessing outside CASIA** (AUC 0.52 to 0.53 on 120 photos, 70 of them from its own training data; TruFor 0.69 to 0.91). TruFor's map also points at the edit: its peak was inside the box around the pasted piece in 100 of 120 photos, chance about 5%. Limits: the edits are crude and made by us, 0.90 was chosen after seeing these results, TruFor was trained on most of CASIA v2 so it cannot be scored on our CASIA test set, and it does not look for fully AI-made images (it flagged 0 of 47). It also misses careful edits: 65 of 150 caught on CASIA photos it never saw, with 0 of 150 real ones flagged. Its licence allows non-profit use only and asks for credit to the authors.

**A sharper AI-image question: not added.** On the same Gemini model it flagged 17 instead of 10 of 20 AI images, but also 7 of 20 real photos instead of none, and it found only 4 of 20 edited CASIA photos. On 29 AI pictures from fact-check sites, the kind that really circulates, the app's question already flagged 24, and called none of 30 older pictures AI ([ADR-0011](../decisions/adr-0011-ai-image-check.md)). The app now also reads the "made with AI" label some tools write into a file; social networks usually remove it. **Detection of realistic AI images is therefore still weak**; for edited photos see TruFor above.

### Planned

- Test TruFor on real edited social-media photos and choose its threshold on them, and CLIP on COSMOS and Indic out-of-context pairs.
- Build a hand-labelled Marathi set with true and false claims in the same style (the only proper fix for the writing-style model), with inter-annotator kappa.
- Replace word matching in the stance step with a model that passes the test in `ml/text/eval_evidence.py --stance`; the first candidate failed.
- Tune the XLM-R run (learning rate, epochs, more Indic data); the reported numbers are one untuned run.
- Add Telugu, Kannada, Malayalam; quantized ONNX exports; keyframes for short video.
