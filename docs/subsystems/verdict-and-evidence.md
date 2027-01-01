---
title: Verdict and evidence
type: subsystem
created: 2026-12-14
updated: 2027-01-01
sources:
  - code: apps/api/routers/verify.py
  - code: apps/api/fusion/early.py
  - code: apps/api/evidence/claim_extract.py
  - code: apps/api/evidence/stance.py
  - code: apps/api/explain/reasons.py
  - code: apps/api/evidence/live_lookup.py
  - code: apps/api/evidence/retrieve.py
  - code: apps/api/evidence/wikipedia.py
  - code: apps/api/evidence/reverse_image.py
  - code: apps/api/core/lang.py
  - code: config/thresholds.yaml
  - code: config/sources.yaml
  - code: apps/api/evidence/link_check.py
  - code: apps/api/branches/consistency.py
  - code: apps/api/explain/gradcam.py
  - code: retrieval/image_index.py
verified_at: 9a162ba
---

# Verdict and evidence

## The one rule

Only a fact-checker's **rating** can move the verdict (`apps/api/evidence/stance.py:339`).
News, unrated fact-check feeds and FactDrill matches are shown as "related". A picture that was online
before the post's date is the only other thing that can give a confident verdict ([[adr-0020-what-a-picture-can-prove]]);
otherwise the result is "uncertain" (`insufficient` in `apps/api/fusion/early.py`), and its score
stays between 40 and 59 (`apps/api/fusion/calibrate.py:29`). The popup shows no number for it ([[extension]]).

With that optional model on, supported news with an AI, edited or unrelated image is "uncertain" (at
most 50), and the reasons name the image problem ([[adr-0011-ai-image-check]]).

Why each rule is the way it is: [[adr-0001-rating-only-verdict]], [[adr-0002-unrated-score-clamp]],
[[adr-0003-rating-word-overlap]], [[adr-0004-accept-403-for-used-ratings]]. Where this sits in a
request: [[request-flow]].

> ⚠️ Do not let the image or caption checks move an unrated score below 40. Before this was fixed,
> an "edited" flag and a low CLIP match gave 29 labelled "uncertain", the same number the demo shows as
> "likely misleading". Their warnings appear as reasons instead.

This was decided by the user after measuring. Word overlap scored a death hoax 82 "credible"
from two "admitted to hospital" headlines, and a ready-made NLI model failed its test
(`docs/results/stance_eval.json`). Without `GOOGLE_FACTCHECK_API_KEY` nearly every post
therefore reads "uncertain".

> ⚠️ Do not let word matching or a news story return "supports" or "contradicts" again, even
> though it looks like the obvious way to make the demo livelier. Both failures above came
> from that.

> ⚠️ The optional model cannot overrule a rating. It can only say that one does not show the post itself
> to be true or false, which turns it into "related" ([[adr-0014-what-a-fact-check-proves]]). Without its
> answer (off, failed, or Groq answered), a rating found through the English translation or by meaning in
> Google's file is "related" too; one found by the post's own words still counts
> (`apps/api/routers/verify.py:435`, defect D1 in [[known-defects]]).

> ⚠️ Keep the fixed answer shape (`_answer_shape`, `apps/api/llm/mm_verifier.py`). Asked for in words only, Gemini left out
> the list of ratings or broke the JSON in 7 of 38 answers about the Hindi demo poster (2027-01-01), and that false post
> then read "uncertain". With the shape: 0 of 14. It does not change how ratings are judged: the questions for 42 held-out
> posts, asked both ways of `gemini-3.1-flash-lite`, had no true post refuted (of 21) and 20 of 21 false ones, twice.

## How evidence is gathered

A post that is not in English is also searched in English, if Gemini is on
([[adr-0013-search-in-english-too]], [[adr-0017-english-search-for-every-regional-post]]). So is Hindi or Marathi typed in English letters
(`is_romanised_indic`, `apps/api/core/lang.py`). The translation runs at the same time as the first search.

> ⚠️ Google's file is searched by meaning, which works for the five languages in their own script but not for Hindi in
> English letters. For such a post it gets the English translation too; without it no match reaches the 0.85 cut-off.

Google's fact-check file, when built, adds up to 4 matches by meaning ([[evidence-index]]).

The local index gets the **whole post**; the live lookups get one extracted sentence
(`apps/api/routers/verify.py:276-297`).

Lines that only ask to forward the message ("Share this with 25 friends", in five languages) are searched only when the
post has no other sentence of three words or more (`apps/api/evidence/claim_extract.py`).

> ⚠️ Do not send the local index the one-sentence claim. Recall@5 falls from 0.84 to 0.52
> (`docs/results/retrieval_factdrill.json`).

Live results are listed first, rated ones ahead, then at most three corpus matches, counted after
link checks so a dead link is replaced by the next match (`apps/api/routers/verify.py:338-395`).

> ⚠️ Do not rank all candidates by similarity. Corpus similarities run higher than live ones
> and pushed a live "False" rating out of the results.

FactDrill matches are never judged (`apps/api/routers/verify.py:400-409`). Its cut-off,
`retrieval.min_similarity`, was measured for e5 and does not reject near misses: matches are
often about another story.

If the post's sentences about the checked claim and the checked claim itself differ in a denial
(one contains a denial word and the other none; "not" and "never" count the same), a rating is
not applied (`apps/api/evidence/stance.py:287`). A "not" in an unrelated sentence does not count.

> ⚠️ A denial is a list of words plus word endings (Bengali করেননি, Tamil செய்யவில்லை, Marathi नाहीत). Check any new
> ending against real text first: many Bengali nouns end in "নি" (কোম্পানি), Marathi "नये" (must not) is Hindi for
> "new", and names such as খামেনি had to be excluded. Some are still missed: "नये", Bengali first-person verbs and most Tamil negative
> verbs other than those ending in "இல்லை".

> ⚠️ Grammar words, and words such as "viral video", are not content words in any of the five languages
> (`_STANCE_STOPWORDS`). Without that, "किया गया" or "shared on social media" made two different claims match. Hindi and
> Marathi share one list, so a word that carries meaning in either must stay out: Marathi केला ("did") is Hindi for banana.

> ⚠️ A rating for a similar but different claim can still set the verdict: "Chandrayaan-3 landed on the Moon's
> south pole" (true) scores 20 from ratings of fake landing videos (`docs/report/ERROR_ANALYSIS.md`,
> EA-21).

Google's search is literal, so the lookup tries the post's first claim sentence, then 6 and 3
keywords, each with and without the language filter, within 8 seconds. It stops at the first search
with a rating that matches the post (`apps/api/evidence/live_lookup.py:125`). If none does, the first
fact-checks found are shown as "related"; if a search failed or the time ran out, the lookup is incomplete: what it
found is kept and the English search still runs, but the result is not cached.

> ⚠️ Google returns any checked claim that shares words with the search: fake landing videos for
> "Chandrayaan-3 landed", "animal cells" for "a photo of an animal". Every Google hit keeps its
> rating only if its checked claim covers half the content words of the post's first claim sentence
> (the searched text, `apps/api/routers/verify.py:196`) and at least two of them
> (`apps/api/evidence/live_lookup.py:223`); otherwise it is "related". Word overlap still passes
> some different claims ("China landed first on the south pole"; EA-21).

> ⚠️ Link checks send an identifying User-Agent (AP News answers 403 without one) and accept a 403
> only for Google Fact Check hits whose rating decides the stance (`apps/api/routers/verify.py:359`
> and `:311`), because BOOM blocks every automated check. A rated hit that ends up "related"
> ("Partly true", or blocked by the denial check) is dropped if its link answered 403. Accepting
> 403 for those, news or stored documents would show links that never passed a check.

When the post has a picture address, Google is also asked which fact-checks show that picture. And when no rating decided
the result, one sentence from Wikipedia may be shown beside it, which never moves the score
([[adr-0021-wikipedia-and-picture-search]]).

## What the reasons say

The AI's sentences and our own details are in the language of the popup (`_DETAILS`, `apps/api/explain/reasons.py`).

> ⚠️ Each situation has its own reason, because the wrong one is a false statement: a search that failed is not
> "nothing found" (`SEARCH_UNAVAILABLE`), the AI without sources compared nothing (`MM_LLM_NO_SOURCES`), fact-checkers
> who disagree are not "contradicting" (`SOURCES_DISAGREE`), and a camera date is not "appeared online"
> (`OLD_CAMERA_DATE`, which moves no score).

> ⚠️ The popup shows five reasons. The AI's disagreement comes before its explanation in `apps/api/fusion/early.py`,
> because it says why a result is uncertain; at the end of the list it was cut off.

## Other traps

> ⚠️ The writing-style model has weight 0 (`apps/api/fusion/early.py:84`). It scored macro-F1
> 0.58 on a balanced test (`docs/results/text_style_comparison.md`). Giving it weight needs a
> better model and the user's approval.

> ⚠️ Indian-language text must be split with `WORD_RE` (`apps/api/core/lang.py:13`). Python's
> `\w` drops vowel signs and cuts words apart.

> ⚠️ The language is the script with the most letters (`apps/api/core/lang.py:91`). Checking
> "any Tamil letter first" made an English post with one stray Tamil character Tamil, which turned
> off the image-caption check for it.

> ⚠️ Marathi and Hindi share a script, so `is_marathi` counts grammar words and endings of each
> (`apps/api/core/lang.py:53`). Do not add place names: Hindi posts mention मुंबई and पुणे too, and
> a short fixed list of Marathi words missed 1 Marathi headline in 5. Do not put का or की on the
> Hindi list: Marathi uses both. On Fact Crescendo Marathi and Hindi fact-check headlines it
> gets 98.7% of Marathi and 100% of Hindi right.

Without a claimed date, a photo that was online before gets the reason "this photo was already online on ..."
(`PHOTO_SEEN_BEFORE`). It changes no score: an old photo alone is not misinformation. The date is that of the fact-check
we indexed, so the photo itself may be older.

A post without typed text is checked by the words in its picture ([[adr-0019-words-in-a-picture]]). A picture without
readable words has no claim to search, so its result stays "uncertain" unless a picture check lowers it
([[state-machines]], machine 5).

> ⚠️ A stale image is flagged only when the post has a claimed date
> (`apps/api/evidence/reverse_image.py:256`). Falling back to today flags every old photo.

> ⚠️ A dHash within 8 bits of all zeros comes from a flat image and matches every other flat
> image, so such hashes are neither indexed nor looked up
> (`apps/api/evidence/reverse_image.py:52`). In `image_hashes.jsonl` a line that is not valid
> UTF-8 (each line is decoded strictly, so a bad byte inside a string counts), is not valid JSON,
> or lacks `dhash`, `url` or `first_seen_date` is skipped at startup;
> the values themselves are not checked further. `retrieval/image_index.py` indexes only links on
> the evidence allowlist, writes a uniquely named temporary file and replaces the index in one
> step, never with an empty one. The API reads the index only at startup.

> ⚠️ CLIP compares an image with its caption only in the languages in `config/thresholds.yaml`
> (`consistency.languages`: en, hi, mr). Tamil scored no better than chance and Bengali is untested, so
> their captions are compared in English, translated by Gemini; without that translation the check is
> "unavailable" (`apps/api/routers/verify.py:131`, [[adr-0015-captions-in-english]]). Do not add ta or bn to
> the list: that would put wrong "caption does not match" warnings on posts.

> ⚠️ The heatmap shows where TruFor sees an edit, only on a photo it flags ([[adr-0016-trufor-finds-edits]]). Without
> TruFor it is an error-level map, which does not show where an edit is. For the training scripts, install
> `pytorch_grad_cam` after the CUDA build of torch, or it replaces torch with a CPU-only version
> (`requirements-ml.txt`).

> ⚠️ `models/`, `retrieval/index/` and `data/raw/` are not in git. The app and tests fall back
> without them, so a green test run does not show the real model or index working. Build
> commands are in `README.md`.

## History of the data

The first Hindi and Marathi training set scored 0.97 to 0.99 because its "fake" items were
fact-check articles and its "real" items ordinary news (`docs/results/text_style_comparison.md`,
section "Why the training data changed").

> ⚠️ Before training on a new text dataset, run the TF-IDF baseline on it
> (`python -m ml.text.train --config <config> --baseline-only`). A score near 1.0 means the
> classes differ in genre or source, not in truthfulness.
