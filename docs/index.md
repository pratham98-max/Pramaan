# Pramaan -- documentation

Checks social-media posts in Marathi, Hindi, Tamil, Bengali and English (FastAPI + Chrome extension).

This directory is a wiki maintained by an LLM: linked markdown pages, nothing outside the
repository. The rules are in [`CLAUDE.md`](CLAUDE.md).

## Start here

- **New to the project:** [[request-flow]] -> [[verdict-and-evidence]] -> [[api]]
- **Giving the demo:** [[demo]] -> [[setup-and-checks]]
- **Changing how a verdict is decided:** [[verdict-and-evidence]], then every ADR it links
- **Fixing bugs:** [[known-defects]] -> [[state-machines]]
- **Retraining or re-measuring:** [[evaluation]], then the branch page, then `docs/artifacts.md`
- **Writing the report:** [[development-history]] and the decisions below

---

## concepts

_No pages yet: the product concepts are in `PRD.md`._

## architecture

- [[request-flow]] -- one verification from startup to response, and what `/health` does not tell you
- [[state-machines]] -- the 31 implicit state machines in the API and popup, and their gaps

## subsystems

- [[verdict-and-evidence]] -- evidence search, ratings, scoring rules and their traps
- [[text-branch]] -- writing-style model (weight 0), training and highlighted words
- [[image-branch]] -- ViT tampering model, EXIF, heatmap, CASIA training
- [[consistency-branch]] -- multilingual CLIP caption check and its FactDrill test set
- [[evidence-index]] -- FactDrill e5 index and the fact-checked image index
- [[extension]] -- the Chrome popup, page extractors and examples
- [[scraper]] -- offline dataset builder (never run live)
- [[evaluation]] -- which results are real, which are smoke runs, and their scripts
- [[storage-and-security]] -- what is stored, SSRF and upload guards, admin token

## decisions

- [[adr-0001-rating-only-verdict]] -- only a fact-checker's rating moves the verdict
- [[adr-0002-unrated-score-clamp]] -- no rating keeps the score in 40-59
- [[adr-0003-rating-word-overlap]] -- a Google rating must cover half the searched claim
- [[adr-0004-accept-403-for-used-ratings]] -- 403 links only for ratings that decide the stance
- [[adr-0005-style-model-weight-zero]] -- the style model is shown but not scored
- [[adr-0006-vit-flag-threshold]] -- the ViT flags at 0.60 (replaced by ADR-0016)
- [[adr-0007-clip-languages]] -- captions are matched as written only for en, hi, mr
- [[adr-0008-gradcam-not-localisation]] -- the old heatmap did not show the edit (replaced by ADR-0016)
- [[adr-0009-factdrill-evidence-corpus]] -- FactDrill with e5 as stored evidence
- [[adr-0010-non-atomic-index-rebuild]] -- the index rebuild is not atomic (accepted risk)
- [[adr-0011-ai-image-check]] -- image and news are judged separately; Gemini checks for AI images
- [[adr-0012-same-claim-check]] -- Gemini says which fact-checks are about the post's claim
- [[adr-0013-search-in-english-too]] -- regional-language posts are also searched in English
- [[adr-0014-what-a-fact-check-proves]] -- a rating counts only if it proves the post true or false
- [[adr-0015-captions-in-english]] -- Tamil and Bengali captions are compared with the image in English
- [[adr-0016-trufor-finds-edits]] -- TruFor flags edited photos and draws the heatmap, in place of our own model
- [[adr-0017-english-search-for-every-regional-post]] -- every regional post is also searched in English
- [[adr-0018-nothing-sent-until-verify]] -- opening the popup only shows the post
- [[adr-0019-words-in-a-picture]] -- a post that is only a picture is checked by the words in it
- [[adr-0020-what-a-picture-can-prove]] -- a camera date or the AI's opinion of a picture no longer makes a post misleading
- [[adr-0021-wikipedia-and-picture-search]] -- Wikipedia's sentence beside an unrated post; fact-checks found by the picture
- [[known-defects]] -- open bugs; read before a demo or a release
- [[system-audit-2026-12-25]] -- every problem found in the whole-system audit, open and fixed

## reference

- [[api]] -- endpoints, request and response fields, errors
- [[configuration]] -- YAML keys, code constants and environment variable names

## operations

- [[demo]] -- start the API and extension, and posts tested for a live demo
- [[setup-and-checks]] -- install, the checks CI runs, Docker

## history

- [[development-history]] -- from the scaffold to PR #9, and lessons

---

## Using this wiki

```
/docs-sync     right after a deploy or release -- reads only what changed since verified_at
/docs-lint     integrity check (orphans, broken links, broken sources, stale, unverified)
/docs-query    ask the docs. If it is not there, the answer says so
/docs-status   commits not yet reflected, stale pages, recent work
```

Every page carries `verified_at`, the commit it was checked against. Change code, run
`/docs-sync`.
