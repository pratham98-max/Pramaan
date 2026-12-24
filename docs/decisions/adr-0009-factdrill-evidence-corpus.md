---
title: "ADR-0009: FactDrill with e5 embeddings is the stored evidence corpus"
type: decision
created: 2026-12-16
updated: 2026-12-16
sources:
  - code: retrieval/factdrill.py
  - code: apps/api/main.py
  - code: docs/results/retrieval_factdrill.json
verified_at: 1dfaeb8
---

# ADR-0009: FactDrill with e5 embeddings is the stored evidence corpus

**Status:** accepted.

## Context

The design named LaBSE over scraped fact-checks and news. The scraper was never run on live
sites, and the regional datasets needed logins. FactDrill (Indian fact-checks; 14 language codes appear in the evaluation)
was available as spreadsheets.

## Decision

`python -m retrieval.factdrill` turns 22,371 FactDrill fact-checks into documents (title plus the
first 1000 characters of the investigation) embedded with `multilingual-e5-base` in FAISS, or
NumPy when FAISS is absent (`retrieval/factdrill.py`, loaded by `apps/api/main.py:34`). The whole
post is the query. Recall@5 is 0.837 on 2000 held-out claims (optimistic: the indexed text may
quote the claim; `docs/results/retrieval_factdrill.json`). Stored documents are shown as `related`
([[adr-0001-rating-only-verdict]]). The investigation text is searched but never displayed: a
missing title becomes "Fact-check by <site>" (`retrieval/factdrill.py:81`), because FactDrill's licence
is unverified (`docs/datasets.md` section 2). See [[evidence-index]].

## Alternatives rejected

- **LaBSE.** e5 was measured and used; LaBSE was not re-tested.
- **The extracted claim sentence as the query.** Recall@5 fell from 0.84 to 0.52.

## Consequences

- Corpus hits never move a verdict; they give the user something to read.
- Coverage ends where FactDrill does: dated documents run from 2016 to 2020, 888 undated.
