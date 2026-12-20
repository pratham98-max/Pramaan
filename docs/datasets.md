# Pramaan Datasets & Schemas

> Phase 1 specification per `PRD.md`, `ARCHITECTURE.md`, and `docs/IMPLEMENTATION_PLAN.md`.
> **Policy (`PRD PS3` & `AGENTS.md §8`):** Every dataset licence must be verified at download time before training or redistribution. Unknown or unverified fields are marked `TBD (verify before download)`.

---

## 1. Unified Schemas

### 1.1 Raw Scraper JSONL (`data/raw/*.jsonl`)
| Field | Type | Description |
|---|---|---|
| `url` | `str` | Public source or fact-check URL |
| `platform` | `str` | Source identifier (e.g. `boom_live`, `alt_news`, `reddit`, `youtube`, `telegram`, `mastodon`, `bluesky`) |
| `fetched_at` | `str` | UTC ISO-8601 timestamp when collected |
| `lang` | `str` | ISO 639-1 code (`mr`, `hi`, `ta`, `bn`, `en`, or `unk`) |
| `text` | `str` | Claim/caption excerpt with emails & phone numbers scrubbed |
| `image_urls` | `list[str]` | Public media URLs referenced by the item (optional) |
| `timestamp` | `str \| null` | Published/claimed ISO-8601 timestamp if available |
| `author_hash` | `str` | Salted SHA-256 hex digest of original author/handle (never raw PII) |
| `verdict_hint` | `str \| null` | Original fact-check rating slug if scraped from a fact-check article |

### 1.2 Gold & Training Text Schema (`data/gold/*.jsonl`, `ml/text/`)
| Field | Type | Description |
|---|---|---|
| `id` | `str` | Deterministic item ID |
| `text` | `str` | Normalized claim/post text ($\le 5,000$ chars) |
| `lang` | `mr \| hi \| ta \| bn \| en` | Verified language code |
| `label` | `credible \| misleading \| unverifiable` | Unified 3-class label (mapped to binary `0/1` for text classifiers; `unverifiable` excluded from binary loss or kept for 3-class/gate eval) |
| `source` | `str` | Origin dataset or scraper source name |
| `image_reused` | `bool \| null` | Whether attached image is stale/out-of-context |
| `url` | `str \| null` | Source reference URL (dehydrated release) |

---

## 2. Benchmark Dataset Inventory & Licence Gate

| Dataset | Branch | Languages | Approx. Size | Original Labels | Licence & Status | Known Risks / Limitations |
|---|---|---|---|---|---|---|
| **HinFakeNews** | Text | `hi` | `TBD (verify)` | Fake / Real | `TBD (verify repo licence)` | Domain bias toward political news |
| **FactDrill** | Text, Retrieval, Fusion | 13 Indian langs (`hi, mr, ta, bn, en…`) | `TBD (verify)` | Fact-check verdicts | `TBD (verify academic licence)` | Fact-check article framing vs. raw social post style |
| **Combined Indic Set (IEEE DataPort)** | Text | `mr, hi, ta, bn` + code-mixed | `TBD (verify)` | Fake / Real | `TBD — IEEE DataPort terms; check redistribution before use` | Requires explicit licence check (`PRD PS3`) |
| **X-Fact** | Text | Multilingual (incl. `hi, bn, ta`) | `TBD (verify)` | Multi-way veracity | MIT (dataset card) | Sparse Marathi coverage |
| **BanFakeNews** | Text | `bn` | `TBD (verify)` | Authentic / Fake | Apache-2.0 (BanFakeNews-2.0 dataset card) | Class imbalance (authentic majority) |
| **IFND (translated)** | Text, Fusion | `en` $\rightarrow$ `mr/hi/ta/bn` | `TBD (verify)` | True / Fake | `TBD (verify)` | Translation artefacts |
| **CASIA v2.0** | Image forensics (train) | N/A | `TBD (verify)` | Authentic / Tampered | Research-only (verify mirror) | High risk of JPEG compression shortcut overfitting |
| **CASIA v1.0 / Columbia / COVER** | Image forensics (test) | N/A | `TBD (verify)` | Authentic / Tampered | Research-only | Cross-dataset drop expected; report honestly |
| **COSMOS** | Image–text consistency (test) | `en` (translated pairs for Indic) | `TBD (verify)` | Out-of-context / In-context | `TBD (verify academic licence)` | English-centric; Indic requires translation |
| **NewsCLIPpings** | Image–text consistency | `en` | `TBD (verify)` | Pristine / Falsified | `TBD (verify)` | Synthetic mismatch distribution |
| **Google fact-check file (Data Commons)** | Evidence | Many (incl. `hi, mr, ta, bn, en`) | 99,699 claims; 28,369 used | Publishers' own ratings | Licence not found on the pages checked (2026-12-20); local use only, confirm before release | Well-known rumours; updated by Google at any time |
| **MuMiN (Indic subset)** | Fusion, Retrieval | 41 langs | `TBD (verify)` | Factuality / Veracity | `TBD (verify academic/Twitter dehydrated IDs)` | Many tweet IDs may be stale/deleted |
| **Pramaan Gold v1 (custom)** | Text, Image, Fusion | `mr` ($\ge 500$ target), `hi` ($\ge 500$ target) | `0` (Phase 1 pipeline ready) | `credible`, `misleading`, `unverifiable` | Internal research (dehydrated IDs/URLs + labels only) | Annotator calibration ($\kappa$) required before training |

---

## 3. Dataset Justification (Summary for Report)

1. **Multilingual & regional breadth**: Existing English benchmarks fail on regional scripts and code-mixed social text. Combining `HinFakeNews`, `BanFakeNews`, `FactDrill`, `X-Fact`, and the Indic set covers Hindi, Bengali, Tamil, Marathi, and English.
2. **Professional fact-checker ground truth**: `FactDrill`, `X-Fact`, `MuMiN`, and scraped fact-check articles rely on editorial fact-checks rather than noisy keyword heuristics.
3. **Cross-modal alignment & forgery generalization**: `COSMOS` / `NewsCLIPpings` and synthetic out-of-context pairs directly train/test caption–image contradictions (`PRD R3`), while evaluating CASIA v2 models across `CASIA v1 / Columbia / COVER` prevents overclaiming from single-dataset accuracy.
4. **Addressing Marathi scarcity**: Public Marathi fact-check datasets are small, motivating the offline `scraper/` pipeline targeting regional fact-checkers and public APIs with two-annotator review ($\kappa$).

---

## 4. Ethics & Dehydration Rules (`PRD PS2`, `AGENTS.md §6`)

- Scrape **public content only**; never scrape private groups, login-walled feeds, or user profiles.
- Respect `robots.txt` and enforce $\ge 1.5\text{ s}$ delay per domain with `User-Agent: PramaanResearchBot/0.1`.
- Scrub emails and phone numbers; hash author handles with a secret salt before persisting to disk.
- Do not publish raw copyrighted article bodies or third-party social posts; release dehydrated manifests (IDs, URLs, labels, hashes) only.

---

## 5. Cross-Dataset Binary Label Mapping (`ml/text/dataset.py`)

For binary text classification (`0 = credible`, `1 = misleading`), source labels are normalized consistently:

| Dataset | Mapped to `0` (`credible`) | Mapped to `1` (`misleading`) | Excluded (`None`) |
|---|---|---|---|
| **HinFakeNews** | `real`, `true`, `credible`, `0` | `fake`, `false`, `misleading`, `1` | — |
| **IEEE Indic Set** | `real`, `credible`, `0` | `fake`, `misleading`, `1` | — |
| **X-Fact** | `true`, `mostly-true` | `false`, `mostly-false`, `pants-on-fire`, `half-true`, `partly-false` | `unverifiable`, `other`, `complicated/hard to categorize` |
| **Pramaan Gold v1** | `credible`, `0` | `misleading`, `1` | `unverifiable` |

---

## 6. Zenodo/BanFakeNews Splits (`python -m ml.text.prepare`, seed 42; no longer used by the style model)

Written to `data/interim/text/` (git-ignored). Counts are `credible / misleading` rows.

| Source | Lang | Licence | train | val | test | `test_xfact` |
|---|---|---|---|---|---|---|
| Zenodo 11408513 | `hi` | CC-BY-4.0 | 5864 / 5864 | 733 / 733 | 733 / 733 | - |
| Zenodo 11408513 | `mr` | CC-BY-4.0 | 556 / 556 | 70 / 70 | 70 / 70 | - |
| BanFakeNews-2.0 | `bn` | Apache-2.0 | 6000 / 6000 | 750 / 750 | 750 / 750 | - |
| X-Fact Tamil | `ta` | MIT | 308 / 308 | 38 / 38 | 39 / 39 | - |
| X-Fact | `hi` | MIT | - | - | - | 0 / 1507 |
| X-Fact | `mr` | MIT | - | - | - | 0 / 87 |
| X-Fact | `bn` | MIT | - | - | - | 1 / 567 |

- Hindi and Marathi are headline-only with fact-check words removed. Word-choice differences remain
  (`गलत`, `साझा`, `नहीं`, `सामायिक`), so in-domain scores on them are optimistic.
- A few `फ़ैक्ट` tokens glued to the previous word survive the cleaning (51 fake vs 0 real Hindi
  headlines before balancing), which also inflates the Hindi score.
- Bangla was checked too: site and fact-check signatures that appeared on fake rows are removed, but
  style and word differences remain (for example `ভুয়া`, `ব্রেকিং:`).
- `test_xfact` has one credible row, so report misleading recall only.
- X-Fact `partly true/misleading` counts as misleading here.

---

## 7. Style-Model Data (`python -m ml.text.prepare --xfact`, seed 42)

**Decision (2026-12-14):** the writing-style model trains on X-Fact (MIT) claims, not on
Zenodo/BanFakeNews. In those sets "real" and "fake" are different genres (news headlines against
fact-check descriptions), so a high score measured genre, not credibility.

- X-Fact's own `all_languages` train/dev/test splits; `ood` and `zeroshot` are not used.
- Only (language, site) groups with both binary labels, balanced 1:1 inside each split, so neither
  language nor site predicts the label. Duplicates and texts with both labels are dropped.
- Written to `data/interim/text_xfact/`: train 10124, val 1352, test 2088 rows, in
  ar, de, es, id, it, ka, pl, pt, ro, sr, ta, tr.
- Hindi has no group with both labels (aajtak.in is all false), and Marathi and Bangla are not in
  these splits. Tamil is the only Indic training language.
- `test_xfact` holds all hi, mr and bn claims (2162 rows, one credible): misleading recall only.
  Read it next to the false-alarm rate on the balanced test split, because a model that calls
  everything misleading would score 100%.


**Result:** XLM-RoBERTa won on val but its mean per-language test macro-F1 is 0.584, below the 0.60
bar. It is wired into the app only as an experimental signal with zero weight in the score. See `docs/results/text_style_comparison.md`.

---

## 8. Status of each dataset in this repository (2026-12-15)

| Dataset | Status |
|---|---|
| X-Fact | Downloaded. Trains and tests the style model (section 7) |
| FactDrill | Downloaded. Evidence corpus (22,371 documents); no licence stated |
| Zenodo 11408513 (hi, mr) | Downloaded, then rejected: "fake" items are fact-check articles (section 6) |
| BanFakeNews-2.0 | Downloaded, then rejected from the shipped model (section 6) |
| CASIA v2 (copy: huggingface.co/datasets/KhangTruong/Casia-v2.0) | Downloaded. Trains and tests the image tampering model; no licence stated, research use only |
| HinFakeNews | Not obtained: the Hugging Face copy needs a login |
| IEEE Indic set, IFND, MuMiN, COSMOS, NewsCLIPpings, CASIA v1, Columbia, COVER | Not obtained |
| MMIFND (multimodal, 7 Indian languages) | Its published repository link returned "not found" |
| Pramaan Gold v1 | Not created: the scraper was never run on live sites |

The "TBD" cells in section 2 were not filled in for datasets that were never obtained.
