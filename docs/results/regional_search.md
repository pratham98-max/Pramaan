# Searching for English fact-checks of regional-language posts

Posts called misleading (likely_false or false) by the live app with Gemini on. Rebuild: `python -m ml.text.eval_regional_search` (live: results change).

| Posts | The claim is | Without | With the English search |
|---|---|---|---|
| chosen | false | 3 of 13 | 6 of 13 |
| chosen | true | 0 of 8 | 0 of 8 |
| new | false | 2 of 8 | 7 of 8 |
| new | true | 0 of 6 | 0 of 6 |

Posts with a failed search: 0 without, 1 with.
Small hand-written sets. "chosen" posts picked the method; "new" ones came later, but are
well-known rumours that English fact-checkers cover, so expect less on everyday posts.
