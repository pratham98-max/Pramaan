# New posts through the live app

Checked with gemini-3.1-flash-lite and Google's fact-check file. Rebuild: `python -m ml.text.eval_held_out` (live: results change).

| The post is | Posts | Called misleading | Uncertain | Called credible | Failed |
|---|---|---|---|---|---|
| true | 27 | 1 | 26 | 0 | 0 |
| false | 23 | 21 | 2 | 0 | 0 |

True posts called misleading: Manmohan Singh died in December 2024.

Small hand-written sets about well-known events and rumours, so expect less on everyday
posts.
