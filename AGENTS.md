# AGENTS.md — Instructions for AI coding agents

## 1. Project context

**Pramaan** is a Chrome extension + FastAPI backend that verifies social-media posts (text + image + metadata) in Marathi, Hindi, Tamil, Bengali and English. It returns a 0–100 veracity score, reasons, and credible source links.

Stack: Python 3.11, PyTorch, HuggingFace Transformers, FAISS, FastAPI, SQLite (dev) / PostgreSQL (prod), Docker; Chrome Extension MV3 with TypeScript + Vite + React; W&B for experiment tracking; GitHub Actions for CI.

Monorepo layout (details in `ARCHITECTURE.md`):

```
apps/api/        FastAPI backend
apps/extension/  Chrome extension (MV3)
ml/              training, evaluation, models, explainability
retrieval/       corpus builder, FAISS index, live lookup
scraper/         dataset scraping tools (offline, never imported by api)
data/            datasets (gitignored except cards + small samples)
config/          sources.yaml, thresholds, language config
docs/            reports, dataset cards, decisions
tests/
```

## 2. Before you start

Read, in order, and do not skip:

1. `PRD.md` — what and why. Do not build anything listed under "Out of scope".
2. `ARCHITECTURE.md` — where code goes and how data flows.
3. `DESIGN_SYSTEM.md` — before touching any UI.
4. `docs/IMPLEMENTATION_PLAN.md` — find the current phase; work only on that phase's tasks.
5. `docs/datasets.md` — before using or adding any dataset.
6. `docs/index.md` — the project wiki (how the running system works, its traps) and `docs/decisions/` (why it differs from the design). Its rules: `docs/CLAUDE.md`.

If these conflict with the user's latest instruction, ask or follow the user and note the conflict in the PR.

## 3. General rules

- One task = one branch = one PR. Branch names: `feat/<phase>-<slug>`, `fix/<slug>`, `docs/<slug>`, `exp/<slug>` (experiments).
- Never commit to `main`. Open a PR; CI must pass.
- Make small, reviewable changes (< ~400 changed lines where possible).
- Write or update tests with every behaviour change.
- Plan first for anything touching > 3 files: write the plan as a short Markdown artifact/checklist, then implement.
- Prefer existing utilities in `apps/api/core/` and `ml/common/` over new ones. Search before adding.
- Do not add a dependency without stating why in the PR; pin versions in `requirements*.txt` / `package.json`.
- Never fabricate data, metrics, citations or URLs. If a number is unknown, run the evaluation or write `TBD`.
- Be honest in reports: include failure cases and cross-dataset drops.
- Commit messages: Conventional Commits (`feat:`, `fix:`, `docs:`, `test:`, `chore:`, `refactor:`, `exp:`).
- Keep notebooks out of `main` logic; notebooks go in `ml/notebooks/` and any reusable code is moved into `ml/` modules.

## 4. Code guidelines

**Python**
- Type hints everywhere; `ruff` + `black` + `mypy` (strict on `apps/api`).
- Pydantic v2 models for all API request/response schemas, in `apps/api/schemas/`.
- Each model branch implements the `Branch` protocol (`predict(inputs) -> BranchResult`) in `apps/api/branches/`; no branch imports another.
- Load models once at startup (lifespan), never per request. Models are configured by name/version in `config/models.yaml`.
- Use `async` only for I/O (HTTP lookups); run model inference in a threadpool.
- Seed everything (`ml/common/seed.py`) in training; log config + git SHA + dataset version to W&B.
- Functions < 50 lines, single responsibility; docstring with args/returns for public functions.

**TypeScript / extension**
- `strict: true`. No `any` unless commented why.
- React function components, hooks, no class components.
- Components live in `apps/extension/src/components/`; one component per file, `PascalCase.tsx`.
- API calls only through `src/lib/api.ts`. Types shared from `src/types/api.ts` (generated from OpenAPI via `make types`).
- Extract page content only in the content script; the popup/side panel never touches the page DOM.

**Naming**: Python `snake_case`, classes `PascalCase`, constants `UPPER_SNAKE`; TS `camelCase`, types `PascalCase`; files `kebab-case` for scripts, `PascalCase.tsx` for components.

**Reuse**: before creating a component/util, search `src/components`, `src/lib`, `apps/api/core`, `ml/common`.

## 5. Design rules

- Follow `DESIGN_SYSTEM.md` exactly. Use design tokens (CSS variables / Tailwind theme); **no hard-coded hex, px spacing outside the scale, or ad-hoc fonts**.
- Reuse `Button`, `Card`, `ScoreGauge`, `ReasonList`, `EvidenceItem`, `Badge`, `Skeleton`, `ErrorState`, `EmptyState`.
- Every screen needs loading, empty, error and "not enough evidence" states.
- Verdict colour is never the only signal; always pair with icon + text.
- Test the popup at 360 px and 400 × 600; check keyboard-only use and focus rings.
- All user-visible strings come from `src/i18n/{en,mr,hi,ta,bn}.json`. No inline strings.

## 6. Security rules

- Never commit secrets. `.env` is gitignored; add new variables to `.env.example` with dummy values.
- Never log post content, full URLs of user pages, or API keys. Log hashes and ids.
- API keys (Fact Check Tools, news APIs, Gemini, reverse-image) live **only** on the backend; never ship them in the extension bundle.
- Validate and size-limit uploads (images ≤ 5 MB, jpeg/png/webp only; text ≤ 5,000 chars). Strip EXIF only after extracting it.
- Fetching URLs (evidence validation, image download): block private/loopback IPs (SSRF), 5 s timeout, max 5 MB, domain allowlist for evidence.
- CORS: allow only the extension origin and `localhost` in dev.
- Extension permissions: minimum required (`activeTab`, `scripting`, `storage`); no `<all_urls>` host permission without approval.
- Scraper: public content only; obey robots.txt; rate limit; hash author IDs; never scrape private groups or logged-in-only content; do not store phone numbers/emails.
- Don't bypass authentication, CAPTCHAs, or rate limits.
- Use `pip-audit` / `npm audit` results in CI; don't ignore criticals.

## 7. Commands

```bash
# Setup
make setup                 # venv + pip install -r requirements-dev.txt + npm ci (extension)
cp .env.example .env

# Backend
make api                   # uvicorn apps.api.main:app --reload --port 8000 --no-proxy-headers
make test                  # pytest -q
make lint                  # ruff check . && black --check . && mypy apps/api
make format

# Extension
cd apps/extension
npm run dev                # vite dev build with HMR
npm run build              # outputs dist/ — load unpacked in chrome://extensions
npm run lint && npm run typecheck && npm test
cd ../..                   # the commands below run from the repository root

# ML
make data-sample           # download/prepare tiny sample sets for smoke tests
make train-text LANG=hi    # SMOKE ONLY: trains on the 10-row sample, not a real model
python -m ml.text.prepare --xfact                                   # build style-model data
python -m ml.text.train --config ml/text/configs/style_xlmr.yaml    # train; see README for all steps
python -m retrieval.factdrill                                       # build the FactDrill evidence index
make eval                  # runs all evaluations → docs/results/*.json + tables
make index                 # rebuilds from retrieval/index/corpus.jsonl; refuses to overwrite a model index

# Whole stack
docker compose -f docker/docker-compose.yml up --build   # smoke test only: no models or keys
```

## 8. Boundaries

**Ask for approval before:**
- Changing the API response schema (`apps/api/schemas/`) — extension and docs depend on it.
- Changing `config/sources.yaml` (credible-source allowlist), label definitions, or score band thresholds.
- Adding or removing a dataset, or any data with an unclear licence.
- Adding a new third-party API or cloud service, or anything with cost.
- Modifying `.github/workflows/`, `Dockerfile`, `docker-compose.yml`, branch rules.
- Changing extension permissions in `manifest.json`.
- Deleting or rewriting history, large file moves, force pushes.
- Enabling `USE_MM_LLM` by default (needs professor approval; see PRD R1).

**Never:**
- Commit datasets, model weights (`*.pt`, `*.bin`, `*.safetensors`), FAISS indexes, or `.env` (use Git LFS/HF Hub/Drive; paths documented in `docs/artifacts.md`).
- Edit generated files (`apps/extension/src/types/api.generated.ts`, `docs/results/*`) by hand. (`src/types/api.ts` is hand-written and must be kept in step with the API schema.)
- Report metrics you did not compute.
- Touch `main` directly or merge your own PR without CI green.

## 9. Definition of done (every PR)

- [ ] Code + tests pass locally (`make lint test`)
- [ ] UI follows `DESIGN_SYSTEM.md`, all states handled, strings localised
- [ ] Docs updated (README / ARCHITECTURE / dataset card if relevant)
- [ ] No secrets, no large files, no new unexplained dependencies
- [ ] PR description: what changed, why, how tested, screenshots for UI, metrics for ML
