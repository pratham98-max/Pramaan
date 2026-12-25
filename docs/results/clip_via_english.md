# Image-caption match for Tamil and Bengali, through English

FactDrill images with their own headline or another one, at the app's threshold (0.2127). Rebuild: `python -m ml.consistency.via_english`.

| Captions | Pairs | ROC-AUC (95% CI) | Mismatches caught | Matched pairs wrongly flagged |
|---|---|---|---|---|
| Tamil, as written | 80 | 0.527 (0.39-0.66) | 18 of 40 | 13 of 40 |
| Tamil, through English | 80 | 0.791 (0.69-0.88) | 19 of 40 | 5 of 40 |
| Bengali, as written | 80 | 0.547 (0.42-0.67) | 14 of 40 | 13 of 40 |
| Bengali, through English | 80 | 0.893 (0.82-0.95) | 18 of 40 | 0 of 40 |

Translated with gemini-3.1-flash-lite. The Bengali captions are English headlines translated into
Bengali by the same model, so expect less on real Bengali posts.
