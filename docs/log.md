# Work log

Append-only. Newest entries at the bottom.

---

## [2026-12-14] setup | docs/ wiki scaffolded

- Categories: concepts - architecture - subsystems - decisions - reference - operations - history
- Baseline commit: `0262f6e`
- Created: `docs/{CLAUDE,index,log}.md`, `raw/`, 4 `.claude/commands/docs-*`,
  and `.claude/scripts/docs-lint.py`

Started in grow mode: one page, [[verdict-and-evidence]], written from the code worked on in
branch `fix/verdict-bugs`. Existing documents under `docs/` were not moved.

## [2026-12-15] update | repo documents brought in line with the code

- README, ARCHITECTURE (status table), PRD (status note), AGENTS (commands), IMPLEMENTATION_PLAN (phase status),
  artifacts, datasets (section 8), FINAL_REPORT (sections 3 to 9) and ERROR_ANALYSIS (EA-11 to EA-20).
- Generated files in `docs/results/` and the design spec and plan under `docs/superpowers/` were not edited.
- Also: removed "Phase 0" wording and the `0.1.0-stub` version, completed `.env.example`, labelled the 10-row smoke configs and
  `make train-text`, added `make prepare-text/train-style/evidence-index`, made the smoke evaluation offline and repeatable and
  regenerated `docs/results/`, regenerated `openapi.json` and the generated API types, excluded `.claude/` from ruff and black.

## [2026-12-15] update | image model, CLIP, live demo

- [[verdict-and-evidence]]: Google search fallbacks, the 403 rule, CLIP languages, Grad-CAM and the
  Chandrayaan false alarm. New [[demo]] page with posts tested end to end.

## [2026-12-15] update | review fixes

- [[verdict-and-evidence]]: a Google rating needs its checked claim to cover half the post's
  words; unrated scores stay 40-59; Grad-CAM does not locate edits; the model lock.
- [[demo]]: live scores re-tested; Mumbai post removed (lost its ratings), RBI added to avoid.

## [2026-12-15] update | CodeRabbit round 3

- [[verdict-and-evidence]]: 403 accepted only for ratings that are used; negation checked both
  ways; language is the majority script; flat image hashes never indexed or looked up; the
  search stops at the first allowlisted hit, rated or not; the overlap rule is against the
  searched claim sentence.
- [[demo]]: check the image index and demo images exist, not only `models_loaded`.

## [2026-12-15] update | CodeRabbit round 4

- [[verdict-and-evidence]]: a 403 link is kept only when its rating decides the stance; the
  denial check compares polarity; links are left out of language detection; the image index
  keeps only allowlisted links (158 entries), skips undated or undecodable lines, and writes a
  unique temporary file.
- [[demo]]: restart the API after rebuilding the image index; where the CASIA images come from.

## [2026-12-15] update | CodeRabbit round 5 (pre-merge)

- [[verdict-and-evidence]]: index lines are decoded as strict UTF-8, so a bad byte inside a
  string skips the line.
- [[demo]]: restart warning as its own trap; live scores marked as unsaved; index count sourced.
- `docs/artifacts.md`: `factdrill_pairs` overwrites the CLIP results; FINAL_REPORT and ARCHITECTURE
  now say 158 indexed images.

## [2026-12-16] complete | wiki filled for all code areas, ADRs added

- New pages: [[request-flow]], [[text-branch]], [[image-branch]], [[consistency-branch]],
  [[evidence-index]], [[extension]], [[scraper]], [[evaluation]], [[storage-and-security]],
  [[api]], [[configuration]], [[setup-and-checks]], [[development-history]].
- Decisions: [[adr-0001-rating-only-verdict]] to [[adr-0010-non-atomic-index-rebuild]].
- `docs-mode` changed from grow to complete. `index.md` rewritten with reading routes.
- AGENTS.md corrected: `apps/extension/src/types/api.ts` is hand-written, `apps/extension/src/types/api.generated.ts` is
  the generated file.

## [2026-12-18] update | stale verification state fixed

- [[request-flow]]: failed fact-check searches are reported and not cached; `source_url` is in the
  cache key. [[extension]]: only the newest request may change the popup.

## [2026-12-18] update | demo bugs fixed

- [[request-flow]]: cache keyed on the image bytes; line breaks end a claim sentence. [[api]]:
  damaged images get 415. [[extension]]: opened tweet on reply pages; no match percentage.

## [2026-12-18] update | AI image check

- [[adr-0011-ai-image-check]] added; [[evidence-index]], [[request-flow]], [[configuration]] and
  artifacts updated. Image index now has 162 entries, four of them viral AI images.

## [2026-12-18] update | Groq backup

- [[adr-0011-ai-image-check]], [[configuration]]: Groq is asked when Gemini gives no usable answer.

## [2026-12-18] update | AI image check measured

- [[adr-0011-ai-image-check]]: accuracy on 40 images, rate-limit waits, `NO_AI_SIGNS`, model renamed to
  `gemini-3.5-flash-lite`.

## [2026-12-18] update | Groq backup measured

- [[adr-0011-ai-image-check]]: Groq's "edited" answers are ignored because it misreads single photos.

## [2026-12-19] update | full system audit

- New: [[state-machines]] (20 implicit state machines) and [[known-defects]] (17 defects).
- Corrected: [[configuration]] (four settings are never read), [[storage-and-security]] (the link-check
  table is never used), [[api]] (the extension's types are hand-written; `image_url` failures are silent),
  [[setup-and-checks]], AGENTS.md and ARCHITECTURE.md (Docker command and limits), README (ADR-0011).

## [2026-12-19] update | seven audit defects fixed

- [[known-defects]]: D2 to D8 fixed and the first D1 corrected: the AI's off-topic rule is right and stays.
  [[state-machines]], [[request-flow]], [[verdict-and-evidence]], [[extension]], [[adr-0001-rating-only-verdict]]
  and [[adr-0011-ai-image-check]] updated.

## [2026-12-19] update | same-claim check

- [[adr-0012-same-claim-check]] added. [[known-defects]], [[state-machines]] and [[verdict-and-evidence]] updated.

## [2026-12-19] update | review findings on PR 11

- Caching, 403 links, unsure image checks and the empty image build fixed. Verdict rules corrected in
  [[state-machines]], [[adr-0001-rating-only-verdict]] and [[adr-0011-ai-image-check]]; live results without
  a saved record marked unverified there, in [[adr-0012-same-claim-check]] and in the final report.

## [2026-12-19] update | second review of PR 11

- Groq's text is dropped with its "edited" answer; AI image links are checked by the index build.
  [[adr-0011-ai-image-check]], [[verdict-and-evidence]], [[evidence-index]] and the final report corrected.

## [2026-12-20] update | regional posts are also searched in English

- [[adr-0013-search-in-english-too]] added, with `docs/results/regional_search.md`. [[verdict-and-evidence]] and
  [[evaluation]] updated.

## [2026-12-20] update | privacy notice in the popup

- [[storage-and-security]] lists what is sent to which service; the popup shows it in five languages.

## [2026-12-20] update | two improvements tested, not added

- The final report (section 9) has the results for Google's fact-check collection and an open AI-image detector.

## [2026-12-20] update | ratings must prove something, Google's file, captions in English, security

- [[adr-0014-what-a-fact-check-proves]] and [[adr-0015-captions-in-english]] added, with
  `docs/results/clip_via_english.md` and `docs/results/held_out_posts.md`.
- [[known-defects]]: D9, D10, D13, D14, D15, D17 and most of D11 fixed; D18 split off. [[storage-and-security]],
  [[configuration]], [[request-flow]], [[state-machines]] and the final report updated.
- [[adr-0011-ai-image-check]] records a sharper question that was rejected; [[image-branch]] the AI label.

## [2026-12-20] update | TruFor finds edited photos, in place of our ViT

- [[adr-0016-trufor-finds-edits]] added; it replaces [[adr-0006-vit-flag-threshold]] and
  [[adr-0008-gradcam-not-localisation]]. [[image-branch]], [[verdict-and-evidence]], [[configuration]], [[demo]],
  [[known-defects]], the README and the final report updated.
- [[adr-0011-ai-image-check]]: a count on stamped fact-check pictures was removed.

## [2026-12-22] update | Marathi told from Hindi by grammar words

- [[verdict-and-evidence]]: `is_marathi` now weighs Marathi grammar words and endings against Hindi
  ones instead of looking for 13 fixed words. "गरम पाणी प्यायल्याने कोरोना विषाणू मरतो" was read as Hindi.

## [2026-12-22] update | Gemini gets 20 s before Groq

- [[adr-0011-ai-image-check]]: with a Groq key Gemini now gets 20 of the 30 seconds, because its failures were
  Google's 503 "high demand", which clears on a later try. Two other fixes were measured and not added:
  letting Groq's "false" keep a rating (9 of 27 true posts called misleading on the held-out posts, against
  0 with Gemini), and having Groq translate (no fewer Gemini failures).

## [2026-12-22] decision | Every regional post searched in English

- [[adr-0017-english-search-for-every-regional-post]]: the English search no longer waits for the post's own
  language to find no rating. On 35 regional posts: 17 of 21 false caught (was 16), 0 of 14 true flagged (was 1).

## [2026-12-22] update | Translations survive a busy or silent Gemini

- [[adr-0017-english-search-for-every-regional-post]]: translations failed because Gemini was busy or never
  answered one request, not because of badly formatted replies (corrects the entry above). A translation now gets
  15 s with 5 s per request: 34 of 35 regional posts translated, against 29 of 35 before.

## [2026-12-24] audit | Implicit state machines, second pass

- [[state-machines]]: 27 machines (was 20). New: the once-per-post English translation, whether a rating counts,
  the caption check's language, the image link fetch, the request size gate, where TruFor runs, and the image
  file's own AI label. Request, fact-check search, AI check, rate limit and startup updated.
- [[known-defects]]: D19 (the Google search stops at a fact-check of another claim; reproduced with a made-up
  reply), D20 (feedback on a result that was not saved always gets 404) and D21 (two admins reviewing one item at
  once). `APP_ENV` is no longer listed as unused.
- Docs synced to `1dfaeb8`: [[request-flow]], [[verdict-and-evidence]], [[api]], [[extension]] corrected; shifted
  line numbers fixed in the ADRs and other pages.

## [2026-12-25] fix | D19, D20 and D21

- [[known-defects]]: the Google search no longer stops at a fact-check of another claim; feedback works on a result
  that was shown but not saved; two admins cannot both review one item. [[state-machines]],
  [[verdict-and-evidence]] and [[api]] updated.

## [2026-12-25] audit | Whole system

- [[system-audit-2026-12-25]]: every module reviewed, each finding checked by a second reviewer: 110 problems, 22
  fixed (every medium or high security problem in the server itself), 88 open. The fixes were reviewed again,
  twice, which found faults in them (two images could block every other check, a web page could lock the admin
  out); fixed.
- [[storage-and-security]], [[configuration]], [[state-machines]], [[request-flow]], [[verdict-and-evidence]], [[api]]
  and [[known-defects]] updated. The old and new AI prompts gave the same answers on 13 of 13 posts.
- Found in the live check: one Hindi post, same server and same sources, got "likely false" three times and
  "uncertain" once, because Gemini did not always judge the fact-checks. Listed in [[known-defects]].

## [2026-12-25] fix | Three causes of wrong verdicts

- Grammar words in Hindi, Marathi, Tamil and Bengali no longer make two claims match; denials in these languages are
  recognised; the AI's image answer is ignored when no image was sent. 85 problems of [[system-audit-2026-12-25]] stay open.
- Measured on Google's fact-check file, posts that match a fact-check of a different claim: Tamil 38 to 3 of 300,
  Marathi 10 to 1 of 184, Hindi 27 to 23 of 300, English unchanged. On 41 posts with live Google replies and the AI off:
  the same 5 of 21 false claims found, and one true denial no longer called false.
- A second review of the fix found that a "not" in another sentence could cancel a correct rating; fixed.
- [[verdict-and-evidence]] and [[known-defects]] updated. D1 stays open: word overlap still matches some different claims.

## [2026-12-25] fix | Ready for a demonstration

- [[adr-0018-nothing-sent-until-verify]]: opening the popup only shows the post. A finished check and the language
  survive closing the popup, and a check stops after 60 s. Quote tweets and Facebook lines are read correctly.
- 25 more problems of [[system-audit-2026-12-25]] fixed (50 of 110), all of which a user could see: sideways phone photos,
  posters called edited, "share this" lines searched as the claim, unrelated fact-checks shown, wrong reasons, English
  details in other languages, Hindi in English letters.
- New `scripts/start_demo.py`: names the Docker container that blocks port 8000, starts the server and checks every demo post
  for real. [[demo]] rewritten around it.
- Verdicts that changed between runs: the question to Gemini reworded, a rating no longer confirms a post the AI has too
  little evidence for, Google's file searched in English for Hindi in English letters ([[adr-0014-what-a-fact-check-proves]]).
  Google itself answers unevenly, so one demo post was replaced ([[known-defects]], [[demo]]).
- The whole demonstration was played in real Chrome: 9 of 9 steps passed.
- [[verdict-and-evidence]], [[image-branch]], [[evidence-index]], [[extension]], [[state-machines]] and [[known-defects]]
  updated.

## [2026-12-25] feature | Words in a picture, PIB button, first seen date

- [[adr-0019-words-in-a-picture]]: a post that is only a picture is checked by the words in it. The API changed: `text` is
  optional with a picture, the answer has `image_text`, and a picture link that cannot be loaded gives 415 without text.
- A photo from our index says since when it was online, also without a post date; that alone does not change the score
  ([[verdict-and-evidence]]). An uncertain result has a button that opens WhatsApp to PIB Fact Check ([[extension]]).
- Reviewed three times by two reviewers: 18 problems, then 6 and 4 small ones in the code, all fixed. The worst: a rule for
  posters broke claims typed in capitals, and a user's own photo could be sent with the open article's date.
- Live: posters in Hindi, Marathi, Tamil, Bengali, English and Hindi in English letters read correctly; "likely false" for
  the lemon claim in all six. `scripts/start_demo.py` now has 12 posts; the rehearsal in real Chrome passed.
- [[request-flow]], [[state-machines]], [[api]], [[demo]], [[storage-and-security]], [[evidence-index]] and [[known-defects]]
  updated.

## [2026-12-31] change | Real examples instead of made-up results

- The three "Demo: ..." links showed invented results, and so did "Preview mock result" on the error screen. The links are now
  "Example: ..." and fill in a real post, which is checked when the user presses Verify; the button is gone.
- [[extension]], [[demo]] and [[state-machines]] updated.

## [2027-01-01] feature | Clearer results, Wikipedia, search by picture, YouTurn, a reply to copy

- [[adr-0020-what-a-picture-can-prove]]: an ordinary phone photo with an old camera date came out as "Likely misleading". Now only
  an earlier copy online does that; the camera's date and the AI's opinion of a picture are reasons without effect.
- [[adr-0021-wikipedia-and-picture-search]]: one sentence from Wikipedia beside a post nobody rated, and Google's search for
  fact-checks by the picture. The API has a new field, `wikipedia`. Government press releases (PIB) were planned too, but
  that site refuses programs.
- YouTurn, a Tamil fact-checker, added to `config/sources.yaml`; the index of Google's file has 35,462 ratings instead of
  28,369 ([[evidence-index]]).
- The popup shows no number when nothing decided the result, says why, names the fact-checkers under the verdict and can
  copy a reply for a group chat ([[extension]]).
- The Hindi demo poster sometimes read "uncertain", because Gemini left out the ratings or broke the JSON. It now gets a fixed
  answer shape: right in 8 of 8 checks ([[verdict-and-evidence]]).
- Reviewed three times by fresh reviewers; the real findings were fixed, each with a test.
- [[verdict-and-evidence]], [[request-flow]], [[state-machines]], [[api]], [[storage-and-security]], [[demo]] and
  [[known-defects]] updated.
