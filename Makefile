.PHONY: setup api test lint format types data-sample train-text eval index

PYTHON ?= python3
LANG ?= hi

setup:
	$(PYTHON) -m venv .venv
	.venv/bin/pip install -r requirements-dev.txt
	cd apps/extension && npm ci

api:
	uvicorn apps.api.main:app --reload --port 8000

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

train-text:
	$(PYTHON) -m ml.text.train --config ml/text/configs/text_$(LANG).yaml

eval:
	$(PYTHON) -m ml.text.eval && $(PYTHON) -m ml.image.eval_crossdataset && $(PYTHON) -m retrieval.eval_retrieval

index:
	$(PYTHON) -m retrieval.build_index
