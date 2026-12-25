---
title: "Whole-system audit of 2026-12-25"
type: decision
created: 2026-12-25
updated: 2026-12-25
sources:
  - code: apps/api
  - code: apps/extension/src
  - code: ml
  - code: retrieval
  - code: scraper
verified_at: 10e719b
---

# Whole-system audit of 2026-12-25

Seven reviewers read every module; a second reviewer tried to disprove each finding, mostly by running it. They
confirmed all 127, which are 110 different problems, and lowered the severity of many. **22 are fixed**, and
88 are open. Line numbers are those after the fixes.

The open ones that change what a user sees are explained in [[known-defects]].

## Open

| Severity | Kind | Where | Problem |
|---|---|---|---|
| medium | bug | `apps/api/branches/image.py:25` | Phone photos are analysed sideways because the EXIF rotation is dropped |
| medium | bug | `apps/api/branches/image.py:65` | A freshly made poster with coloured text is reported as possibly edited |
| medium | bug | `apps/api/evidence/claim_extract.py:36` | 'Share this with 25 friends before it is deleted' is chosen as the claim instead of the claim itself |
| medium | bug | `apps/api/evidence/live_lookup.py:442` | Google's fact-check file replaces the same fact-check found by the post's own words, so the rating stops counting when Gemini gives no answer |
| medium | bug | `apps/api/evidence/retrieve.py:64` | Google's file always adds its 4 nearest fact-checks, however unrelated, and they fill 4 of the 5 evidence places |
| medium | bug | `apps/api/evidence/stance.py:65` | A true denial in Bengali or Marathi is called false: common negations are not recognised |
| medium | bug | `apps/api/evidence/stance.py:191` | Hindi grammar words count as content words, so ratings of unrelated claims 'match' the post and end the search |
| medium | integration | `apps/api/fusion/early.py:142` | When the fact-check search is down, the Result tab says no sources were found on the claim |
| medium | inconsistency | `apps/api/fusion/early.py:169` | With no sources found, the result still says the AI cross-checked the claim against retrieved sources |
| medium | inconsistency | `apps/api/llm/mm_verifier.py:127` | AI explanations and reason details appear in English, whatever language the user chose |
| medium | bug | `apps/api/llm/mm_verifier.py:387` | A post with no image can be scored 'Likely misleading' because of an AI-generated image |
| medium | performance | `apps/api/routers/verify.py:144` | Waiting times add up to well over a minute, and the popup has no time limit |
| medium | bug | `apps/extension/src/components/EvidenceItem.tsx:43` | Opening a source link closes the popup and loses the result, the pasted text and the image |
| medium | bug | `apps/extension/src/content/extractors.ts:33` | On timelines, or when the opened tweet is not in the page yet, another post is checked without notice |
| medium | bug | `apps/extension/src/content/extractors.ts:42` | On an X quote tweet, the date and photo are taken from the quoted post |
| medium | bug | `apps/extension/src/content/extractors.ts:62` | Facebook posts lose their line breaks, so words are glued together and the claim is searched wrongly |
| medium | bug | `apps/extension/src/popup/Popup.tsx:95` | The interface language always starts as English and does not apply to the automatic check, so reasons stay in English |
| medium | security | `apps/extension/src/popup/Popup.tsx:275` | Opening the popup sends private page text to outside services before the user can read the warning |
| medium | inconsistency | `apps/extension/src/popup/Popup.tsx:507` | "We couldn't find reliable sources" is shown when sources were found or fact-checkers disagree |
| medium | bug | `ml/text/eval_held_out.py:94` | The held-out evaluation counts posts whose fact-check search failed as correct 'Uncertain' results, and the published result contains 5 of them |
| medium | bug | `scraper/cli.py:61` | Re-running the scraper CLI overwrites the hand-labelled annotation sheet and the raw crawl, even when the crawl returned nothing |
| low | integration | `Makefile:3` | Makefile targets run the wrong Python on Windows, and outside an activated venv everywhere |
| low | bug | `Makefile:4` | `make train-text` without LANG picks a config file that does not exist on Linux and macOS |
| low | bug | `apps/api/branches/image.py:25` | Black text or a logo on a transparent PNG is analysed as a solid black picture |
| low | bug | `apps/api/core/config.py:98` | The .env reader keeps inline comments as part of the value |
| low | integration | `apps/api/core/lang.py:64` | Hindi or Marathi written in English letters is treated as English, so it is never searched properly |
| low | inconsistency | `apps/api/core/lang.py:72` | Posts in other scripts are reported as English and treated as English |
| low | performance | `apps/api/evidence/reverse_image.py:162` | The external reverse-image search looks up its host name on the event loop |
| low | bug | `apps/api/evidence/reverse_image.py:180` | A failed reverse-image search is treated as 'no earlier photo' and stored for 24 hours |
| low | bug | `apps/api/evidence/stance.py:284` | Rating texts are misread: 'Fact Crescendo Rating: True' never supports, while 'Not false' and 'True, not fake' refute |
| low | inconsistency | `apps/api/explain/reasons.py:27` | A camera date alone is reported as 'the image appeared online earlier' |
| low | integration | `apps/api/explain/reasons.py:247` | The reason that explains an 'Uncertain' result can be the one that is cut off |
| low | inconsistency | `apps/api/fusion/early.py:135` | When fact-checkers disagree, the only reason shown says the claim is not supported |
| low | inconsistency | `apps/api/fusion/early.py:173` | An undated guess by the AI lifts a stale-image result from 'Likely misleading' to 'Uncertain' |
| low | bug | `apps/api/llm/mm_verifier.py:99` | One odd optional field throws away Gemini's whole answer, including its rating judgements |
| low | inconsistency | `apps/api/llm/mm_verifier.py:169` | News feed items are given to Gemini as if a fact-checker had rated them 'credible' |
| low | bug | `apps/api/llm/mm_verifier.py:216` | An empty translation counts as a finished English search and is stored for 24 hours |
| low | performance | `apps/api/llm/mm_verifier.py:268` | While Gemini is busy, one regional post sends about 45 requests in 45 seconds, over the 15-a-minute limit |
| low | integration | `apps/api/main.py:149` | A crash in the API is shown as "server unreachable, start the backend" |
| low | security | `apps/api/main.py:156` | Every Chrome extension and every localhost page may read the API |
| low | security | `apps/api/routers/admin.py:36` | Admin token guesses are neither limited nor logged |
| low | security | `apps/api/routers/admin.py:67` | Feedback spam hides real feedback from the admin |
| low | bug | `apps/api/routers/verify.py:117` | A result made while the translation was down is cached for 24 hours without the caption check |
| low | bug | `apps/api/routers/verify.py:255` | A permanently dead link of an unrelated fact-check makes the whole result 'search unavailable' and never cached |
| low | bug | `apps/api/routers/verify.py:309` | One unusable external result loses the whole evidence search or turns the finished check into a 500 |
| low | integration | `apps/api/routers/verify.py:515` | Long posts containing certain Bengali or Hindi letters are refused with 413 although the popup cut them to the limit |
| low | performance | `apps/api/routers/verify.py:570` | Changing the interface language repeats the whole check, spends Gemini quota again and can give another verdict |
| low | performance | `apps/api/routers/verify.py:645` | A cancelled or replaced check runs to the end and still spends Gemini requests |
| low | performance | `apps/api/routers/verify.py:766` | Database calls run on the event loop, so a locked or unreachable database freezes the whole API |
| low | security | `apps/extension/manifest.json:15` | The manifest asks for permanent access to X, Facebook and every localhost page, which the popup does not need |
| low | inconsistency | `apps/extension/openapi.json:1` | The committed openapi.json no longer matches the API, and CI does not check it |
| low | bug | `apps/extension/src/components/FeedbackSheet.tsx:29` | The feedback dialog does not take or hold focus, and Esc closes the whole popup |
| low | inconsistency | `apps/extension/src/components/ReasonList.tsx:54` | Some interface text is English in every language, and the heatmap is still called an attention map |
| low | bug | `apps/extension/src/components/Tabs.tsx:19` | Arrow keys in the result tabs get stuck: the third tab is not reached |
| low | integration | `apps/extension/src/lib/api.ts:61` | A page with a date text over 64 characters can never be checked |
| low | bug | `apps/extension/src/popup/Popup.tsx:35` | There is no time limit anywhere: a slow image host silently blocks the automatic check, and a hung server spins for ever |
| low | integration | `apps/extension/src/popup/Popup.tsx:265` | A page photo over 20 megapixels stops the whole check, with the wrong error message |
| low | bug | `apps/extension/src/popup/Popup.tsx:332` | A late feedback reply closes the feedback dialog of the next result |
| low | bug | `apps/extension/src/styles/tokens.css:19` | Verdict badge text is below the required contrast in the light theme |
| low | inconsistency | `config/models.yaml:11` | config/models.yaml describes models and switches the app does not use |
| low | bug | `config/thresholds.yaml:19` | The 'false' band in thresholds.yaml is read as the boolean False, so its limits are ignored |
| low | integration | `docker/api.Dockerfile:11` | There is no .dockerignore, so the image contains the evidence index marked 'do not redistribute' and node_modules |
| low | security | `docker/docker-compose.yml:23` | Docker publishes PostgreSQL to the whole network with the password 'pramaan' |
| low | inconsistency | `docs/results/true_claims_live.json:1` | The published true_claims_live result was made by an older version of the script and app |
| low | bug | `ml/fusion/build_features.py:153` | FeatureBundle.save and load disagree when the path has no .npz ending |
| low | bug | `ml/image/eval_crossdataset.py:62` | Cross-dataset evaluation silently drops test sets that share a folder name |
| low | bug | `ml/image/prepare_casia.py:68` | Several modules ignore their arguments, so '--help' starts the real job: it deletes and rebuilds the CASIA splits or spends Gemini quota |
| low | performance | `ml/image/trufor.py:153` | Image checks waiting for TruFor can use up the thread pool that DNS lookups need |
| low | bug | `ml/image/trufor.py:162` | One memory error while TruFor moves back to the GPU breaks every later image check until restart |
| low | inconsistency | `ml/text/dataset.py:36` | load_xfact silently drops three of X-Fact's five usable labels because the names do not match the data |
| low | bug | `ml/text/eval.py:22` | 'Calibrated' ECE is measured on the same rows the temperature was fitted on in ml.text.eval and in all fusion results |
| low | bug | `ml/text/eval_held_out.py:125` | eval_held_out ends in UnicodeEncodeError on Windows when a flagged post is not in English and output is redirected |
| low | bug | `ml/text/eval_true_claims.py:87` | One server error ends a live evaluation run and discards every answer already paid for; the runs also write to the app database |
| low | bug | `ml/text/train.py:291` | --push-to-hub ignores hf_repo_id and would create a repository named after the output folder, public by default |
| low | security | `requirements-ml.txt:4` | Requirements used by the real demo are never audited, and torch 2.5.1 breaks the safety assumption in TruFor's loader |
| low | integration | `retrieval/eval_retrieval.py:74` | python -m retrieval.eval_retrieval crashes with its defaults on the real index |
| low | bug | `retrieval/factcheck_feed.py:64` | Google fact-check file index stores bare link ids such as '57076024' or 'world 51735367' as the titles shown to users and to Gemini |
| low | bug | `scraper/pipeline/annotate_export.py:111` | Gold import crashes on a sheet saved by Excel, and the exported sheet shows Indic text as garbage in Excel |
| low | bug | `scraper/pipeline/image_fetch.py:78` | image_fetch loses the palette of 8-bit PNGs, saving a black image, and raises where its contract says it returns None |
| low | bug | `scraper/pipeline/pii_hash.py:10` | The phone-number scrubber replaces dates, year ranges and number ranges with [PHONE] in claim text |
| low | bug | `scraper/sources/factcheck_sites.py:99` | The verdict hint says 'true' for 'untrue' and for questions, and finds nothing for Hindi verdicts |
| low | bug | `scraper/sources/factcheck_sites.py:112` | BOOM listing parser accepts links to other sites, so share buttons are crawled and saved as BOOM articles |
| low | bug | `scraper/sources/factcheck_sites.py:287` | Scraper crawls when robots.txt answers 403 or 5xx or times out, follows redirects into disallowed pages, and ignores Crawl-delay |
| low | bug | `scraper/sources/factcheck_sites.py:362` | One malformed link on a listing page aborts the whole crawl and loses every site already fetched |
| low | security | `scraper/sources/mastodon_bluesky.py:25` | Usernames survive PII scrubbing in Mastodon and Reddit posts |
| low | bug | `scraper/sources/mastodon_bluesky.py:36` | Mastodon posts with a null url are all merged into one, and a missing url aborts the batch; HTML entities stay in the text |
| low | inconsistency | `scripts/package_extension.py:22` | The release zip is described as deterministic but changes on every build |
| low | integration | `tests/conftest.py:8` | Tests open the developer's configured database and can send real link checks when a local index exists |

## Fixed on 2026-12-25

| Severity | Kind | Where | Problem |
|---|---|---|---|
| high | security | `apps/api/routers/verify.py` | A 1 KB image link can exhaust the server's memory (layered gzip bomb) |
| medium | security | `apps/api/llm/mm_verifier.py` | The prompt used when no evidence was found has no protection against instructions in the post |
| medium | bug | `apps/api/llm/mm_verifier.py` | Gemini sees only the first 2000 characters, so a correct fact-check of a later claim is set aside |
| medium | bug | `apps/api/routers/verify.py` | One failed search in the post's own language cancels the whole English search |
| medium | security | `apps/api/routers/verify.py` | The image download has no total time limit, so a slow server holds a check open indefinitely |
| medium | performance | `apps/api/routers/verify.py` | Several large photos at once can use up the server's memory |
| medium | security | `ml/consistency/clip_score.py` | A tiny, very narrow image makes the CLIP check allocate gigabytes of memory (remote denial of service) |
| medium | security | `ml/image/ela.py` | A broken EXIF block in a PNG or WebP crashes the whole image branch, and the AI-image check is skipped without telling the user |
| low | security | `apps/api/core/config.py` | The production safety check is skipped for APP_ENV=prod or Production |
| low | security | `apps/api/core/rate_limit.py` | The rate limit can be avoided with a made-up X-Forwarded-For header for connections from this computer |
| low | security | `apps/api/core/security.py` | The SSRF check allows the shared address range 100.64.0.0/10, including a cloud metadata address |
| low | security | `apps/api/evidence/link_check.py` | Allowlist bypass with a backslash: the server checks boomlive.in, the browser opens another site |
| low | security | `apps/api/evidence/link_check.py` | The 5 MB limit in the link check does not limit anything: the whole page is read into memory first |
| low | bug | `apps/api/evidence/live_lookup.py` | A slow Google search counts as complete, so 'no fact-check found' is cached for 24 hours |
| low | bug | `apps/api/evidence/live_lookup.py` | One malformed item in a Google or NewsAPI reply loses the whole reply, and now also the remaining searches |
| low | security | `apps/api/llm/mm_verifier.py` | A post can forge the evidence section of the AI prompt |
| low | bug | `apps/api/llm/mm_verifier.py` | A 429 reply with a zero wait makes the server send thousands of requests a second |
| low | bug | `apps/api/routers/feedback.py` | Malformed feedback JSON gives a 500 instead of a 422 |
| low | security | `apps/api/routers/verify.py` | Any website can make the local API run checks and spend the Gemini quota (no Origin or Host check) |
| low | security | `apps/api/routers/verify.py` | One user can hide an 'old photo' warning from another by filling the cache with a colliding key |
| low | security | `scraper/pipeline/annotate_export.py` | Scraped text goes into the annotation CSV unescaped, so a post can run a formula in the annotator's spreadsheet |
| low | security | `scraper/pipeline/pii_hash.py` | Scraper never loads .env, so author IDs are hashed with a salt that is public in the repository |

## Ideas for speed (measured on two live checks, 4.6 s and 6.4 s)

- A post in a regional language makes up to 12 Google searches one after another (2.7 of 6.4 s), with the
  translation in between. Starting the translation with the first search costs no extra request.
- Every link found is checked (10 to 14 per post), though at most five are shown.
- Every test that starts the app loads the real models. In a folder without models the audit tests take about 9 s.

Related: [[known-defects]], [[state-machines]], [[storage-and-security]].
