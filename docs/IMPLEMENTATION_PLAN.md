# IMPLEMENTATION_PLAN.md — Building Pramaan with Google Antigravity + GitHub

Time-boxed to ~10 weeks. Each phase = a GitHub milestone, each task = an issue → branch → PR. Adjust the weeks to your submission date.

## 0. How the pieces fit

| Tool | Job |
|---|---|
| **GitHub** | Source of truth: issues, milestones, PRs, CI, releases |
| **Antigravity** | Agent-first IDE: you give it a task, it plans, edits, runs terminal and browser, and returns artifacts (plan, diff, screenshots) for you to review |
| **Colab / Kaggle** | GPU training; notebooks pull code from the repo and push weights to HF Hub/Drive |
| **W&B** | Experiment logs for the report |

Rule of thumb: **GitHub issue → Antigravity agent → PR → CI → you review → merge.** You are the reviewer, not the typist.

---

## 1. One-time setup

### 1.1 Accounts and tools
1. Install **Antigravity** (antigravity.google/download), sign in with your Google account.
2. Install: Git, Python 3.11, Node 20+, Docker Desktop, `gh` CLI, VS Code-style extensions Antigravity suggests (Python, ESLint).
3. `gh auth login` (HTTPS, browser).
4. Create accounts/keys: Hugging Face (write token), Weights & Biases, Google AI Studio (Gemini key, only if the professor allows MM-LLM), Google Fact Check Tools API key, NewsAPI/GNews key, Reddit/YouTube API keys (for scraping).

### 1.2 Create the repo (copy-paste)
```bash
mkdir pramaan && cd pramaan
# copy the 4 docs + this file in:
#   PRD.md AGENTS.md DESIGN_SYSTEM.md ARCHITECTURE.md docs/IMPLEMENTATION_PLAN.md
git init -b main
cat > .gitignore <<'EOF'
.env
.venv/
__pycache__/
node_modules/
dist/
data/raw/
data/interim/
data/gold/
models/
retrieval/index/
*.pt
*.bin
*.safetensors
*.faiss
.ipynb_checkpoints/
wandb/
.DS_Store
EOF
cp /dev/null .env.example
git add . && git commit -m "chore: initial project docs"
gh repo create pramaan --private --source=. --remote=origin --push
```
(Keep it private until the professor review; switch to public later if you want it on your portfolio.)

### 1.3 Labels, milestones, project board
```bash
# labels
for l in "phase:0-setup" "phase:1-data" "phase:2-text" "phase:3-image" "phase:4-fusion" \
         "phase:5-evidence" "phase:6-explain" "phase:7-api" "phase:8-extension" "phase:9-eval" \
         "type:feat" "type:bug" "type:exp" "type:docs" "needs-approval"; do
  gh label create "$l" --force
done
# milestones
for m in "P0 Setup" "P1 Data" "P2 Text" "P3 Image" "P4 Fusion" "P5 Evidence" "P6 Explain" "P7 API" "P8 Extension" "P9 Eval+Report"; do
  gh api repos/:owner/:repo/milestones -f title="$m" >/dev/null
done
gh project create --title "Pramaan board" --owner "@me"
```

### 1.4 Protect `main`
GitHub → Settings → Branches → rule for `main`: require PR, require status check `ci`, require conversation resolution, block force pushes. (Solo project: you can leave "required approvals" at 0 but keep CI required.)

### 1.5 Files to add in Phase 0 (agent can create these; templates below)

**`.github/PULL_REQUEST_TEMPLATE.md`**
```md
## What & why
## How tested
- [ ] make lint test
- [ ] UI: screenshots (360px, dark mode) attached
- [ ] ML: metrics + W&B run link attached
## Checklist (see AGENTS.md §9)
- [ ] No secrets / large files / unexplained deps
- [ ] Docs & dataset card updated
Closes #
```

**`.github/workflows/ci.yml`**
```yaml
name: ci
on: [pull_request, push]
jobs:
  ci:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with: { python-version: "3.11", cache: pip }
      - run: pip install -r requirements-dev.txt
      - run: ruff check . && black --check . && mypy apps/api
      - run: pytest -q -m "not slow"
      - uses: actions/setup-node@v4
        with: { node-version: 20, cache: npm, cache-dependency-path: apps/extension/package-lock.json }
      - run: cd apps/extension && npm ci && npm run lint && npm run typecheck && npm test && npm run build
      - run: pip-audit -r requirements.txt || true   # tighten later
```

**`.github/CODEOWNERS`**: `* @your-github-username`
**Issue templates**: `feature.md`, `bug.md`, `experiment.md` (hypothesis, dataset, metric, result).
**Secrets**: GitHub → Settings → Secrets and variables → Actions: `HF_TOKEN`, `WANDB_API_KEY` (only if CI needs them; default no).

### 1.6 Antigravity project configuration

Antigravity reads project guidance from `AGENTS.md` at the repo root (plus `.agent/rules/` and `.agent/workflows/` for rules and reusable workflows). Names and locations can change between versions, so after opening the repo check Antigravity's **Settings → Rules/Workflows** to confirm they were picked up; if `AGENTS.md` is not detected, copy its content into a rule file.

**`.agent/rules/00-project.md`** (always on)
```md
Read AGENTS.md, PRD.md, ARCHITECTURE.md before any change. Follow DESIGN_SYSTEM.md for all UI.
Work only inside the current phase in docs/IMPLEMENTATION_PLAN.md. Never commit to main.
Never invent metrics, datasets, or URLs. Ask before changing API schemas, sources.yaml, CI, or permissions.
```

**`.agent/rules/10-security.md`**: copy AGENTS.md §6 bullets.

**`.agent/workflows/new-task.md`** (invoked with `/new-task`)
```md
1. Read the GitHub issue I name (use `gh issue view <n>`).
2. `git switch main && git pull && git switch -c feat/<phase>-<slug>`.
3. Produce an implementation plan artifact; wait for my approval if > 3 files change.
4. Implement with tests. Run `make lint test`.
5. For UI: run the extension build / dev server in the browser and attach screenshots.
6. Commit with Conventional Commits, push, `gh pr create` using the PR template, `Closes #<n>`.
```

**`.agent/workflows/train-and-report.md`**: run a training config, log to W&B, write metrics JSON to `docs/results/`, open PR with table.

**Antigravity usage notes**
- Use **Agent Manager** to run separate agents in parallel on *independent* tasks (e.g. scraper agent + extension-shell agent), each on its own branch/worktree. Don't let two agents edit the same files.
- Review the **plan** and **walkthrough/diff artifacts** before accepting; for UI tasks ask for **browser screenshots/recording** as proof.
- Use planning mode for anything multi-file; fast mode for small fixes.
- Set terminal policy to "request review" for commands touching git push, `rm`, pip/npm installs and network; auto-allow for tests and lint.
- Model choice: use the strongest available model for architecture/ML code; a lighter one for boilerplate/tests.
- Heavy GPU training is not run inside Antigravity; the agent writes the code/config and a Colab notebook, you run it on Colab/Kaggle.

---

## 2. Phases

Each phase lists: **goal · tasks (→ issues) · Antigravity prompt · done when**.

### Phase 0 — Scaffold (week 1)
**Tasks**
- Monorepo skeleton per ARCHITECTURE §3, Makefile, requirements, `.env.example`, Docker compose, CI, templates.
- FastAPI app with `/health` and a **stub `/v1/verify`** returning schema-valid fake data.
- Extension shell (MV3 + Vite + React + Tailwind tokens from DESIGN_SYSTEM) that calls the stub and renders `ScoreGauge`, `ReasonList`, `EvidenceItem` with mock data.

**Prompt**
> Read AGENTS.md, PRD.md, ARCHITECTURE.md, DESIGN_SYSTEM.md. Scaffold the monorepo exactly as in ARCHITECTURE §3 (only empty modules with docstrings where logic is not yet needed). Create FastAPI `/health` and a stub `/v1/verify` returning a schema-valid mock `VerifyResponse` (Pydantic v2 in `apps/api/schemas`). Create the MV3 extension shell with React+TS+Vite and `tokens.css` from DESIGN_SYSTEM §2–5, and components `ScoreGauge`, `VerdictBadge`, `ReasonList`, `EvidenceItem`, `Skeleton`, `ErrorState` rendering mock data in all states. Add Makefile targets from AGENTS §7, CI workflow, PR template. Plan first. Open a PR. Show a screenshot of the popup at 400×600, light and dark.

**Done when:** CI green; extension loads unpacked and shows the mock result from the local API.

### Phase 1 — Data (weeks 1–3, parallel with Phase 0)
**Goal:** datasets with justification, plus the custom scraped Marathi/Hindi gold set.

**1a. Existing datasets (from your review deck)** — write `docs/datasets.md` (dataset card per source: language, size, labels, licence, use, risks).

| Branch | Train | Test |
|---|---|---|
| Text | HinFakeNews, FactDrill, Combined Indic set (IEEE DataPort), X-Fact, BanFakeNews, translated IFND | Per-language held-out + custom Marathi gold |
| Image forensics | CASIA v2.0 | CASIA v1.0, Columbia, COVER |
| Image–text | (optional) NewsCLIPpings/COSMOS + translated captions | COSMOS test, own mr/hi pairs |
| Fusion | MuMiN (Indic subset), FactDrill, IFND, synthetic out-of-context pairs | Held-out multimodal + ablations |

**Dataset justification (use in report §Datasets):**
- *Multilingual & regional:* HinFakeNews (hi), BanFakeNews (bn), the IEEE Indic set (mr, ta, bn, hi + code-mixed), FactDrill (13 Indian languages), X-Fact, MuMiN (41 languages) together give breadth that no single English dataset gives.
- *Real-world labels:* FactDrill/X-Fact/MuMiN are labelled by professional fact-checkers, which is stronger than keyword-based weak labels.
- *Multimodal:* FactDrill (media), MuMiN (images + tweets), COSMOS (out-of-context captions) directly match our text+image+metadata fusion.
- *Forgery:* CASIA v2 is the standard large training set; testing on v1/Columbia/COVER exposes overfitting (cross-dataset generalisation).
- *Known gaps:* Marathi is thin, so we scrape and verify our own gold set; English-only COSMOS/NewsCLIPpings require translated captions, which we state as a limitation.

**1b. Custom scraped dataset (requirement: "scrape social media posts")**

Priority order, because platform ToS and API limits decide feasibility:

1. **Fact-check sites (highest value, lowest risk)** — Marathi/Hindi/Tamil/Bengali pages of BOOM, Alt News, Factly, Newschecker, Vishvas News, Fact Crescendo, Boom Marathi, etc. Each article = claim + verdict + the original social post (image/screenshot, caption) + sources. Gives *verified* labels for free. Check robots.txt and terms; collect titles/claims/verdicts/links/short excerpts and link to originals rather than mirroring full articles.
2. **Official/open APIs** — Reddit API (Indian regional subs), YouTube Data API (comments/titles of flagged videos), Mastodon/Bluesky public timelines, **public** Telegram channels (Telethon, public only).
3. **X/Facebook/Instagram** — scraping is restricted by ToS and technically fragile. Only use official APIs/academic access if you have it; otherwise use the posts *embedded in fact-check articles* (they quote the original post) and existing datasets (MuMiN). State this limitation in the report. Do not scrape login-walled or private content.

Pipeline (`scraper/`): crawl → raw JSONL (`url, platform, fetched_at, lang, text, image_urls, timestamp, author_hash`) → dedupe (MinHash) → language filter (fastText) → PII removal/hash → download images (≤5 MB, store pHash) → export annotation CSV → two annotators label (`credible / misleading / unverifiable`, plus `image_reused: y/n`) → Cohen's κ → `data/gold/marathi_v1.jsonl`. Target: ≥ 500 verified Marathi items to start (stretch 2,000), plus Hindi ≥ 500.

Ethics: public content only, rate-limit (≥1–2 s/request), identify with a user-agent, keep author IDs hashed, don't publish raw posts; publish ids/URLs and labels (a "dehydrated" dataset). Get professor sign-off.

**Prompt (scraper)**
> Implement `scraper/` per ARCHITECTURE §3. Start with `sources/factcheck_sites.py` for two sites I name, honouring robots.txt, 1.5 s delay, user-agent `PramaanResearchBot/0.1`. Output raw JSONL with the schema in docs/datasets.md. Add dedupe, language filter, PII hashing, annotation CSV export. Unit-test parsers on saved HTML fixtures (no live calls in tests). Do not scrape any login-walled content. Do not write real URLs you haven't fetched.

**Done when:** dataset cards merged; scraper yields ≥ 200 raw items from 2 sites; sample (≤1 MB) committed; licence table complete.

### Phase 2 — Text branch (weeks 3–4)
- `ml/text/`: dataset loaders (unified schema: `text, lang, label, source`), label mapping across datasets (document it), class-weighting, XLM-R and mBERT fine-tune, per-language eval.
- Baselines: TF-IDF+LR (proves transformer benefit), mBERT, XLM-R. Optional MuRIL.
- Calibration (temperature scaling).
- Output: `docs/results/text_*.json`, W&B runs.

**Prompt**
> In `ml/text/`, implement a unified dataset loader for HinFakeNews, IEEE Indic set, X-Fact (schema in docs/datasets.md), and a Trainer-based fine-tuning script with YAML config. Add TF-IDF+LR baseline, per-language macro-F1/precision/recall (fake-class recall highlighted), confusion matrices, calibration (ECE). Write a Colab notebook that clones the repo, runs `make train-text LANG=hi`, logs to W&B, pushes weights to HF Hub. Tests use a 50-row sample fixture. Don't download full datasets in tests.

**Done when:** table of baselines vs XLM-R vs mBERT per language; Marathi gold evaluated (zero-shot + few-shot).

### Phase 3 — Image + consistency (weeks 4–6)
- ViT fine-tune on CASIA v2; evaluate cross-dataset on CASIA v1/Columbia/COVER; add ELA and EXIF as features.
- mCLIP image–text similarity; evaluate on COSMOS test and own mr/hi pairs.
- **Synthetic out-of-context pairs** (`synth_ooc.py`): pair captions with images from other events/dates to create positives for the fusion layer.
- **Stale-image module (R3):** pHash index over fact-check images, reverse-image API wrapper, earliest-seen date vs claimed date → `STALE_IMAGE` flag.

**Prompt**
> Implement `ml/image/` (ViT training with Hugging Face, ELA, cross-dataset eval) and `ml/consistency/` (mCLIP scoring, COSMOS eval, synthetic out-of-context pair generator). Then implement `apps/api/evidence/reverse_image.py` behind an interface with a local pHash backend and a pluggable external backend (no key hard-coded). Add `STALE_IMAGE` logic: flag when earliest-seen date or EXIF date is more than `config/thresholds.yaml:stale_days` older than the claimed post date. Unit tests with fixture images.

### Phase 4 — Fusion (weeks 6–7)
- Feature builder → early-fusion MLP (baseline) → cross-attention fusion.
- Ablations: text-only, image-only, text+image, +metadata, +evidence features. Report gains and where fusion hurts.
- Calibrated 0–100 score; band thresholds in `config/thresholds.yaml`.

**Prompt**
> In `ml/fusion/`, implement feature extraction from frozen branch encoders (cache to disk), an early-fusion MLP and a cross-attention fusion model (PyTorch), ablation runner producing a markdown table in docs/results/fusion_ablation.md, and calibration. Keep it trainable on a free Colab T4. Provide seed control and W&B logging.

### Phase 5 — Evidence & verification (weeks 5–8, overlaps)
- `retrieval/`: build corpus (FactDrill, MuMiN claims, scraped fact-checks, allowlisted news RSS); embed (LaBSE/multilingual-e5); FAISS index; evaluate Recall@k.
- `apps/api/evidence/`: claim extraction, retrieve, live lookup (Fact Check Tools API + news), **stance** (NLI model, e.g. XLM-R-XNLI, supports/contradicts/unrelated), **link check** (HTTP 200, allowlist, SSRF-safe), dedupe.
- **Correct source links (R2):** link comes only from retrieved documents or validated live results; never generated text.
- **Optional MM-LLM verifier (R1):** `apps/api/llm/mm_verifier.py` with strict JSON schema, prompt contains only retrieved snippets, flag `USE_MM_LLM=false` default; run an ablation "with vs without MM-LLM" to justify it.

**Prompt**
> Implement `retrieval/` (corpus builder from JSONL, embedder, FAISS index, Recall@k eval) and `apps/api/evidence/` (retrieve, live_lookup via Google Fact Check Tools API with key from env, stance via NLI, link_check with SSRF guard and 5 s timeout, allowlist from config/sources.yaml). Every returned evidence item must come from retrieved docs. Add tests with mocked HTTP (respx). Then add `llm/mm_verifier.py` behind `USE_MM_LLM`, grounded only on evidence snippets, with JSON-schema output and a test proving it cannot add URLs.

### Phase 6 — Explainability (week 8)
- Text: SHAP (partition explainer on transformers) and LIME; choose one for the default (SHAP quality vs. latency), the other for comparison.
- Image: Grad-CAM on ViT (`pytorch-grad-cam`), overlay PNG.
- Reasons: template engine mapping flags → localised sentences (`en, mr, hi, ta, bn`), reviewed by a native speaker.
- Evaluate: deletion/insertion fidelity on text; small user study (≥15 people) for "helpful".

### Phase 7 — API integration (week 8–9)
- Replace stub with real pipeline; parallel branches; caching; rate limiting; graceful partial results; OpenAPI → TS types (`make types`); Dockerfile; deploy to Render/HF Spaces.
- Integration tests with fixtures: (1) Marathi caption + old Chennai flood image → `STALE_IMAGE`, (2) credible news with matching image → high score, (3) text only, (4) no evidence → Uncertain.

### Phase 8 — Extension (week 9)
- Content script extractors for the platforms you demo (start with X/Twitter, Facebook web post, generic article/meta tags); right-click context menu; side panel; Result/Why/Sources tabs; `TextHighlight`, `HeatmapOverlay`, `ImageCompare`; `FeedbackSheet`; i18n; a11y pass.
- Demo mode with cached example posts so the review demo works offline.

### Phase 9 — Evaluation, report, demo (week 10)
- `make eval` regenerates all tables. Include: per-language results, cross-dataset image results, ablations, retrieval Recall@k, calibration, latency, error analysis (≥10 failure cases), user study.
- Report sections: Problem → Related work → Datasets & justification → Method → Experiments → Explainability → System → Ethics/limitations → Future work.
- Tag `v1.0`, release extension zip, record a 3-min demo video.

---

## 3. Daily workflow in Antigravity

```
1. gh issue create / pick an issue from the board
2. In Antigravity Agent Manager:  /new-task #<issue>
3. Review plan artifact → approve (or edit)
4. Agent codes + runs tests (+ browser screenshots for UI)
5. Review diff; ask for changes in-line
6. Agent opens PR; CI runs
7. You skim the PR, merge (squash) → delete branch
8. git switch main && git pull
```

Parallelisation tips: scraper, extension UI and retrieval corpus are independent, so run three agents at once on separate branches. Text → fusion are sequential.

## 4. Good prompting habits for the agent
- Point at the files: "Follow `ARCHITECTURE.md §4` step 5."
- Give acceptance criteria and the exact command that must pass.
- Ask for the plan first; reject plans that add scope.
- Ask it to say what it did **not** verify.
- When it hits a licence/legal doubt, it must stop and ask (AGENTS §8).

## 5. Phase-to-requirement traceability

| Requirement | Phase | Where |
|---|---|---|
| Multimodal LLM (if allowed) | 5 | `llm/mm_verifier.py`, flag + ablation |
| Proper news-source links | 5 | `evidence/link_check.py`, allowlist |
| Image–text mismatch / old image | 3 | `reverse_image.py`, `STALE_IMAGE`, CLIP |
| Cross-referencing / evidence retrieval | 5 | FAISS + live lookup + stance |
| Multilingual dataset + justification | 1 | `docs/datasets.md` |
| Scrape own dataset / fall back to existing | 1 | `scraper/`, gold set |
| SHAP / Grad-CAM | 6 | `explain/` |
| Scrape social media posts | 1 | `scraper/sources/*` |

## 6. Risks & fallbacks
- **Scraping blocked →** fact-check sites + public APIs + MuMiN/FactDrill.
- **No GPU →** Colab/Kaggle; distil to `xlm-roberta-base`, 3 epochs, fp16.
- **Reverse-image API cost →** pHash index only + Wayback/EXIF; report as limitation.
- **Antigravity quota limits →** switch to lighter model/fast mode; keep tasks small.
- **Behind schedule →** cut order: Tamil/Bengali polish → cross-attention (keep early fusion) → LLM verifier → Telegram/YouTube scrapers. Never cut evidence retrieval or explainability.

## 7. Your first 60 minutes
1. Run §1.2 to create the repo with the docs.
2. Open the folder in Antigravity; confirm it detects `AGENTS.md`.
3. Create issues for every Phase 0 task, then run `/new-task` on the first.
4. Ask your professor in writing: (a) MM-LLM allowed? (b) scraping scope OK? (c) dataset licences for DFND/IEEE set.
