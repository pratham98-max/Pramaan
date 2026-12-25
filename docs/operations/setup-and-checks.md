---
title: Setup, checks and CI
type: operation
created: 2026-12-16
updated: 2026-12-25
sources:
  - code: Makefile
  - code: .github/workflows/ci.yml
  - code: requirements.txt
  - code: requirements-dev.txt
  - code: docker/docker-compose.yml
  - code: docker/api.Dockerfile
  - code: scripts/export_openapi.py
  - code: scripts/package_extension.py
  - code: pyproject.toml
verified_at: 1dfaeb8
---

# Setup, checks and CI

Running the demo: [[demo]]. Rebuilding models and indexes: `docs/artifacts.md`.

## Install

Python 3.11 and Node 20. `make setup` creates `.venv`, installs `requirements-dev.txt` and runs
`npm ci` in `apps/extension`. On Windows use `.venv\Scripts\` where the Makefile says
`.venv/bin/`. A GPU is optional at run time and needed for training in reasonable time.

## Checks (what CI runs, `.github/workflows/ci.yml`)

| Step | Command |
|---|---|
| Lint, format, types | `ruff check .`, `black --check .`, `mypy apps/api` (`make lint`) |
| Python tests | `pytest -q -m "not slow"` (`make test`) |
| Extension | `npm ci`, `npm run lint`, `npm run typecheck`, `npm test`, `npm run build` |
| Audit | `pip-audit -r requirements.txt` (never fails the build) |

> ⚠️ CI installs only `requirements-dev.txt`: no pandas, pyarrow, torch weights or data. A test
> that imports a script with one of those at module level fails collection there although it
> passes locally; import such libraries inside the function that needs them.

> ⚠️ `npm test` can pass here and fail in CI. Node 25 and later have their own empty `localStorage`, which hides the one of
> the tests, so a language saved by one test does not reach the next; in CI (Node 20) it does. With a newer Node run
> `NODE_OPTIONS=--no-experimental-webstorage npm test` too. On 2026-12-25 this failed 29 tests in CI only.

> ⚠️ The full Python suite takes about 3 minutes locally; run it in the background or with a
> longer timeout rather than assuming a hang.

> ⚠️ mypy covers `apps/api` only. Running it over `retrieval/` or `ml/` reports missing
> `openpyxl` stubs, which CI never sees.

## Other targets

`make api` (uvicorn with reload), `make format`, `make types` (OpenAPI export to
`apps/extension/openapi.json`, then TypeScript types), `make package-extension` (zip of
`apps/extension/dist`), `make eval` (smoke runs only, [[evaluation]]).

Docker: `docker compose -f docker/docker-compose.yml up` starts the API and PostgreSQL 16.

> ⚠️ The compose file loads `.env.example`, so it runs with the development admin token and salt
> and no API keys ([[storage-and-security]]). The image also has no torch or models,
> so it cannot give a real verdict ([[known-defects]], D12). Point `env_file` at a real `.env` before using it for
> anything but a smoke test.
