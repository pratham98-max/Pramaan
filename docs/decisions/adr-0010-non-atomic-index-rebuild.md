---
title: "ADR-0010: The evidence index rebuild is not atomic (accepted risk)"
type: decision
created: 2026-12-16
updated: 2026-12-16
sources:
  - code: retrieval/factdrill.py
  - code: retrieval/build_index.py
  - code: retrieval/image_index.py
verified_at: 1dfaeb8
---

# ADR-0010: The evidence index rebuild is not atomic (accepted risk)

**Status:** accepted risk (CodeRabbit round 4, major finding).

## Context

`python -m retrieval.factdrill` writes `corpus.jsonl`, the vectors, the FAISS index and
index metadata one after another into `retrieval/index/` (`retrieval/factdrill.py:112`). An
interrupted build, two builds at once, or an API starting mid-build can load documents and
vectors from different runs whose shapes still match, and return wrong evidence silently.

## Decision

Do not redesign the build before the deadline. `docs/artifacts.md` says: stop the API first,
never run two builds at once, and re-run an interrupted build before starting the API. The much
smaller image index *is* written atomically: a unique temporary file then `os.replace`, never
with an empty list (`retrieval/image_index.py`).

## Alternatives rejected

- **Versioned generation directories with an atomic pointer swap.** The right fix: build into a
  new folder, write a manifest last, switch a pointer file. A day of work plus tests for both the
  API and the evaluator.

## Consequences

- Rebuilds are a manual, offline step. Retrieval evaluation must not run during a rebuild either.
- Revisit if the index is ever rebuilt on a schedule or on a server.
