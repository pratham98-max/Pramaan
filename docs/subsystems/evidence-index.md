---
title: Evidence index (FactDrill corpus and fact-checked images)
type: subsystem
created: 2026-12-16
updated: 2027-01-01
sources:
  - code: retrieval/factdrill.py
  - code: retrieval/factcheck_feed.py
  - code: retrieval/build_index.py
  - code: retrieval/embed.py
  - code: retrieval/build_corpus.py
  - code: retrieval/eval_retrieval.py
  - code: retrieval/image_index.py
  - code: apps/api/main.py
  - code: apps/api/evidence/retrieve.py
  - code: apps/api/evidence/reverse_image.py
  - code: ml/text/eval_evidence.py
verified_at: 9a162ba
---

# Evidence index (FactDrill corpus and fact-checked images)

Two local indexes live in `retrieval/index/` (not in git; how to rebuild: `docs/artifacts.md`).
How their hits become a verdict is in [[verdict-and-evidence]].

## Text: FactDrill fact-checks

`python -m retrieval.factdrill` (or `make evidence-index`) reads the FactDrill spreadsheets in
`data/raw/factdrill/` and writes `docs.jsonl`, `corpus.jsonl`, `vectors.npz`, a FAISS index and
`retrieval/index/index_meta.json` ([[adr-0009-factdrill-evidence-corpus]]). Search falls back to NumPy when FAISS
is not installed (`retrieval/build_index.py`).

> ⚠️ e5 needs its prefixes: documents are encoded with `passage: ` and queries with `query: `
> (`retrieval/embed.py:59` and `:63`). Encoding a query without the prefix, or with a different
> model, silently lowers every similarity.

> ⚠️ The API loads the index with the embedder named in
> `retrieval/index/index_meta.json`, from a local folder or
> the Hugging Face cache only, never by downloading (`apps/api/main.py:39`). If that model is
> missing it logs a warning and starts with an **empty** index, because the vectors cannot be
> searched with another embedder. No corpus evidence then appears, and nothing else says why.

> ⚠️ The files are written one after another; never rebuild while the API runs or twice at once
> ([[adr-0010-non-atomic-index-rebuild]]).

`retrieval.min_similarity` in `config/thresholds.yaml` (0.8467) was measured for e5; the hashing
fallback keeps 0.50. Recall is measured by `python -m ml.text.eval_evidence --retrieval`
(`docs/results/retrieval_factdrill.json`: recall@5 0.837). `retrieval/build_corpus.py`,
`retrieval/build_index.py` (`make index`) and `retrieval/eval_retrieval.py` are the generic pipeline from the original
design, used by the smoke tests.

## Text: Google's fact-check file (optional)

`python -m retrieval.factcheck_feed` downloads Google's file (about 210 MB) and writes 35,462 rated claims
(2027-01-01, with YouTurn; 28,369 before) from our allowlisted publishers to `retrieval/index/feed/`; embedding takes about 45 s on a GPU. Restart the API after it. Its
matches count only with Gemini's answer ([[adr-0014-what-a-fact-check-proves]]). `--no-download` reuses the file.

> ⚠️ A publisher added to `config/sources.yaml` is in this index only after a rebuild (`--no-download` is enough). Each
> checkout has its own index, so do it on the demo laptop's copy too.

> ⚠️ A search by meaning always finds a nearest item, however unrelated. Matches under `FEED_MIN_SIMILARITY` (0.85,
> `apps/api/evidence/retrieve.py`) are dropped. Measured on 37 posts in five languages on 2026-12-25 (scratch run): the
> best match of a real rumour scored 0.870 or more, unrelated ones 0.80 to 0.87, so a few unrelated ones still pass.
> The number belongs to multilingual-e5-base; measure again after changing the embedder.

## Images: fact-checked photos

`python -m retrieval.image_index` hashes the FactDrill images downloaded by
`ml.consistency.factdrill_pairs` ([[consistency-branch]]) into `image_hashes.jsonl`: dHash,
fact-check link, publisher and date (158 entries). Four viral AI images are added from
`retrieval/ai_images.jsonl` ([[adr-0011-ai-image-check]]). Without the FactDrill images the build stops and keeps the old file.
`LocalPHashBackend` matches within 8 bits
(`apps/api/evidence/reverse_image.py`); a match older than the claimed date flags a stale image, and without a claimed
date the first date is only told ([[verdict-and-evidence]]). Measured on 2026-12-25: 1 of 2,999 unrelated CASIA photos
matched an indexed one, at distance 8.

> ⚠️ Only links on the evidence allowlist are indexed, for FactDrill and AI images
> (`retrieval/image_index.py`). FactDrill's
> `factchecker_modified` sheet keeps the claimant's own post in `link`, and the extension opens
> the stored link when a user clicks the earlier image.

> ⚠️ The API reads `image_hashes.jsonl` only at startup; restart it after a rebuild ([[demo]]).
