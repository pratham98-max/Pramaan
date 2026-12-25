.PHONY: setup api test lint format types data-sample train-text prepare-text train-style evidence-index eval index

PYTHON ?= python3
LANG ?= hi

setup:
	$(PYTHON) -m venv .venv
	.venv/bin/pip install -r requirements-dev.txt
	cd apps/extension && npm ci

api:
	uvicorn apps.api.main:app --reload --port 8000 --no-proxy-headers

test:
	pytest -q -m "not slow"

lint:
	ruff check . && black --check . && mypy apps/api

format:
	ruff check --fix . && black .

types:
	$(PYTHON) scripts/export_openapi.py
	cd apps/extension && npm run generate:types

data-sample:
	$(PYTHON) -m ml.common.data_utils --prepare-samples

# SMOKE TEST ONLY: trains and validates on the same 10-row sample, so the scores mean nothing.
train-text:
	$(PYTHON) -m ml.text.train --config ml/text/configs/text_$(LANG).yaml

prepare-text:
	$(PYTHON) -m ml.text.prepare --xfact

train-style:
	$(PYTHON) -m ml.text.train --config ml/text/configs/style_xlmr.yaml

evidence-index:
	$(PYTHON) -m retrieval.factdrill

eval:
	$(PYTHON) scripts/run_eval_suite.py

package-extension:
	cd apps/extension && npm run build
	$(PYTHON) scripts/package_extension.py

# Rebuilds from retrieval/index/corpus.jsonl; use evidence-index for the FactDrill index.
index:
	$(PYTHON) -m retrieval.build_index
