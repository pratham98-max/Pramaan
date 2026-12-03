# PRD — Pramaan

> Product Requirements Document · v1.0 · CDAAC Industry Project (Sr. No. 24)

## 1. Product overview

| | |
|---|---|
| **Name** | Pramaan (Hindi/Marathi: "proof, evidence") |
| **One-liner** | A Chrome extension that checks a social-media post's text, image and metadata together, then shows a 0–100 veracity score, plain-language reasons, and links to credible sources, in Marathi, Hindi, Tamil, Bengali and English. |
| **Vision** | Anyone reading a regional-language post should be able to see, in under 10 seconds, whether it holds up, and *why*, without having to trust a black-box "fake" label. |

## 2. Problem

1. Most misinformation detectors are built and evaluated on English. Marathi, Hindi, Tamil and Bengali have few labelled datasets and tools, so false negatives are high.
2. Misinformation is multimodal. A post is a caption + image + timestamp + source. Each can look fine alone; the **contradiction between them** is the signal (e.g. caption "happened today in Pune", image is an older Chennai flood photo).
3. Existing tools output a bare verdict. Users cannot see the evidence, so they do not trust or learn from it.

## 3. Goal

Reduce undetected regional-language misinformation by delivering **verdict + evidence + explanation**, not a prediction alone.

Objectives (from the project review):

- **O1** Fine-tune multilingual NLP (XLM-RoBERTa, mBERT) for regional-language misinformation.
- **O2** Detect manipulated or out-of-context images with computer vision.
- **O3** Fuse text, image and metadata to find cross-modal inconsistencies.
- **O4** Reduce false negatives in regional languages.
- **O5** Return a veracity score with cross-referenced sources.

Additional requirements from the project guide:

- **R1** Use a multimodal LLM if the college/professor allows it (feature-flagged, see §6).
- **R2** Attach correct, working news-source links to every claim verified.
- **R3** Detect **image–text mismatch / stale-image reuse** (current news paired with an old image).
- **R4** Evidence retrieval so the model prediction is never the only evidence.
- **R5** Multilingual dataset covering several regional languages, with a written justification.
- **R6** Prefer a self-scraped social-media dataset if time allows; otherwise use existing datasets.
- **R7** Explainability: SHAP/LIME for text, Grad-CAM for images.

## 4. Target users

| Persona | Need | Success looks like |
|---|---|---|
| **Everyday reader** (primary) — Marathi/Hindi speaker on Facebook/X/WhatsApp Web | Quick "can I trust this?" with reasons in own language | Checks a post in ≤2 clicks, understands the reason |
| **Journalist / fact-checker** | Triage many posts, get sources to start from | Uses retrieved fact-checks as leads; reports wrong results |
| **Student / evaluator** (project reviewers) | See methodology, ablations, dataset justification | Can reproduce numbers from the repo |

## 5. Core features (v1)

1. **Post capture** — extension extracts caption, image URL(s), timestamp, author/source from the current page, or accepts pasted text + uploaded image.
2. **Language detection + text classifier** — XLM-R/mBERT fine-tuned; outputs P(misinformation) per language.
3. **Image forensics branch** — ViT manipulation detector + ELA + EXIF extraction.
4. **Image–text consistency** — multilingual CLIP cosine similarity between caption and image.
5. **Stale-image / out-of-context check** — reverse-image lookup + perceptual-hash match against fact-check images + EXIF/first-seen date versus claimed date.
6. **Evidence retrieval** — claim extraction → multilingual embedding (LaBSE / multilingual-e5) → FAISS over fact-checks and credible news, plus live fact-check/news API lookup. Returns top-k links with stance (supports / contradicts / unrelated).
7. **Fusion + veracity score** — early-fusion baseline and cross-attention model; calibrated 0–100 score with 5 bands.
8. **Explanations** — highlighted words (SHAP/LIME), Grad-CAM heatmap, and 3–5 plain-language reasons.
9. **Optional multimodal LLM verifier (flag `USE_MM_LLM`)** — grounded on retrieved evidence only; writes rationale and cross-checks the classifier. Off by default if not permitted.
10. **User feedback** — "Report wrong result" with corrected label; stored for human review and retraining.
11. **Social-media scraper (offline tooling, not shipped to users)** — builds the custom Marathi/Hindi gold set from fact-check sites and public social sources.

## 6. User flows

**Flow A — Check a post (main)**
1. User opens a post → clicks the Pramaan icon (or right-click → "Verify with Pramaan").
2. Extension shows "Reading post…" and extracts text/image/metadata.
3. Backend runs branches in parallel; extension shows progress per branch.
4. Result card: score gauge, verdict band, top 3 reasons, "Sources" list, "Why?" expander (highlights + heatmap).
5. User opens a source (new tab) or taps "Report wrong result".

**Flow B — Manual check**
Popup → paste text / drop image / paste URL → same pipeline → same card.

**Flow C — Feedback**
Result card → "Report wrong result" → pick correct label + optional note → confirmation. Reviewer queue (admin page) approves → added to `feedback` table → exported for retraining.

**Flow D — Researcher/dev**
`make setup && make eval` reproduces tables and ablations; dataset cards and licence notes are in `docs/datasets.md`.

**Flow E — Dataset building (offline)**
Run scraper → raw JSONL → dedupe/PII-hash → annotation sheet → verified gold set → versioned in `data/`.

## 7. Requirements

### Functional
- FR1 Accept text (any of mr, hi, ta, bn, en; code-mixed/romanised tolerated), optional image, optional metadata.
- FR2 Return JSON: `score`, `band`, `branches{text,image,consistency,metadata,retrieval}`, `reasons[]`, `evidence[]`, `explanations{}`, `model_versions`, `latency_ms`.
- FR3 Every `evidence[]` item has `title`, `url`, `publisher`, `date`, `stance`, `similarity`. URLs are fetched/validated (HTTP 200) before being shown; dead links are dropped.
- FR4 Evidence only from the allowlisted credible-source list (`config/sources.yaml`).
- FR5 If evidence is insufficient, the result must say "Not enough evidence" instead of guessing; score band = *Uncertain*.
- FR6 Stale-image flag when reverse-search first-seen date or EXIF date is older than the claimed date by > N days (default 30).
- FR7 Feedback endpoint persists label, post hash, timestamp, optional note.

### UX
- UX1 Result readable in ≤10 s; verdict never shown without at least one reason.
- UX2 UI strings localised in en, mr, hi, ta, bn; language auto-follows detected post language, overridable.
- UX3 Colour is never the only signal (icon + text label for each band).
- UX4 Explanation is progressive: reasons first, technical detail on expand.

### Performance
- P1 Text-only check p50 ≤ 3 s, p95 ≤ 6 s (CPU demo server).
- P2 Text + image check p50 ≤ 8 s, p95 ≤ 15 s (with GPU or a small distilled model).
- P3 Extension idle memory < 50 MB; no network call until the user clicks.

### Platform
- PL1 Chrome (Manifest V3); Edge works as a bonus.
- PL2 Backend: Python 3.11, FastAPI, Docker; runs on CPU, faster on GPU.
- PL3 Training on Colab/Kaggle GPU; tracked in Weights & Biases.

### Privacy, safety, legal
- PS1 Post content is processed transiently; only a salted hash is stored unless the user submits feedback.
- PS2 Scraped data: public content only, respect robots.txt/ToS, store author IDs hashed, no private groups/profiles.
- PS3 Check every dataset licence (esp. the IEEE DataPort Indic set and DFND) before use; record in `docs/datasets.md`.
- PS4 UI wording: "likely misleading / not supported by sources", never "this person lied".

## 8. Success metrics

| Area | Metric | v1 target |
|---|---|---|
| Text | Macro-F1 on held-out per-language splits | ≥ 0.85 (hi), ≥ 0.80 (others) |
| Marathi | Macro-F1 + **recall on fake class** on custom gold set | recall ≥ 0.75 (O4) |
| Image | Cross-dataset accuracy (train CASIA v2 → test CASIA v1/Columbia/COVER) | report honestly; ≥ 0.70 on CASIA v1 |
| Consistency | AUC on COSMOS test | ≥ 0.75 |
| Fusion | Gain over best single branch (ablation) | ≥ +3 F1 points |
| Retrieval | Recall@5 on held-out fact-checked claims | ≥ 0.70 |
| Evidence | % of results with ≥1 valid, working source link | ≥ 90 % |
| Explanations | Human rating "reasons helped me understand" (n ≥ 15 users) | ≥ 4/5 |
| Calibration | Expected calibration error | ≤ 0.08 |
| Latency | See P1/P2 | met |

Targets are starting hypotheses; the report must state actual numbers and failure cases.

## 9. Out of scope (v1)

- Video/audio deepfake detection.
- Mobile app, WhatsApp bot, Firefox/Safari extensions.
- Real-time bulk monitoring or trending-misinformation dashboards.
- Automatic content takedown or reporting to platforms.
- Fine-tuning a large LLM; (the MM-LLM is used zero-shot/few-shot only).
- Languages beyond mr, hi, ta, bn, en (Telugu/Kannada/Malayalam only if data allows, as stretch).
- User accounts / login.
- Scraping private or login-walled content.

## 10. Risks

| Risk | Mitigation |
|---|---|
| Few Marathi/Tamil labels | Custom gold set, translated data, cross-lingual transfer, report per-language numbers |
| Scraping blocked / ToS | Prefer fact-check sites, official APIs, public Telegram/Reddit/YouTube; fall back to existing datasets |
| Image forgery models overfit CASIA | Cross-dataset testing, ELA/EXIF as extra features, say so in the report |
| LLM hallucinated sources | LLM only sees retrieved evidence; every link validated server-side |
| Compute limits | Distil/quantise; cache embeddings; Colab/Kaggle for training |
| Dataset licences | Licence table + only use permitted data |
