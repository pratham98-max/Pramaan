---
title: "ADR-0016: TruFor finds edited photos, in place of our own model"
type: decision
created: 2026-12-20
updated: 2026-12-20
sources:
  - code: ml/image/trufor.py
  - code: apps/api/branches/image.py
  - code: apps/api/explain/gradcam.py
  - code: tests/unit/test_trufor.py
verified_at: 1dfaeb8
---

# ADR-0016: TruFor finds edited photos, in place of our own model

**Status:** accepted (user approval). Replaces [[adr-0006-vit-flag-threshold]] and
[[adr-0008-gradcam-not-localisation]].

## Context

Our ViT was trained and tested on CASIA v2. On 38 ordinary photos (18 news, 20 everyday) that neither model was
trained on, it wrongly called 13 real ones edited. TruFor (GRIP-UNINA, CVPR 2023) was tested on the same photos,
with edits pasted in by a script (scratch run, 2026-12-20; unverified: no saved record).

| | Our ViT at 0.60 | TruFor at 0.90 |
|---|---|---|
| Real photos flagged, of 38 | 13 | 1 |
| Pasted piece caught, of 38 | 15 | 27 |
| Copied piece caught, of 38 | 14 | 24 |
| Pasted, then shrunk and re-saved, of 38 | 17 | 25 |
| Copied, then shrunk and re-saved, of 38 | 16 | 13 |
| CASIA edits TruFor never saw, of 150 | not comparable: most were in its training data | 65 |
| CASIA real photos TruFor never saw, of 150 | not comparable | 0 |

The peak of TruFor's map was inside the box around the pasted piece in 100 of 120 photos (chance about 5%). Grad-CAM
on the ViT was at chance.

## Decision

- `apps/api/branches/image.py` flags a photo at `EDIT_FLAG_THRESHOLD = 0.90`. At the authors' 0.5, 16 of the 38 real
  photos were flagged, and a false "edited" is worse than a miss.
- The heatmap is TruFor's own map, drawn only on a flagged photo. On others it often lights up a face, so nothing is
  marked and the text says that this does not prove the photo is real.
- TruFor's code and weights are not in git. `python -m ml.image.trufor` fetches both from the authors: the code at a
  fixed commit, the weights checked against a fixed hash.
- Without TruFor, or for an image under 32 pixels on a side, only the file's own data is used (EXIF and error levels).
  The ViT is not a fallback: it is close to guessing. Its training scripts stay, for the published results.
- A flag is a reason, never a verdict, as before ([[verdict-and-evidence]]).

## Consequences

> ⚠️ TruFor's licence allows non-profit use only, requires its notices to be kept, and asks for credit to the authors
> when results are published. A commercial version of Pramaan needs their permission or another model.

> ⚠️ It misses careful edits: 65 of 150 caught on CASIA. Never say that an unflagged photo is unedited.

> ⚠️ 0.90 was chosen on the same 38 photos, so 1 of 38 is optimistic. Do not measure TruFor on our CASIA test split:
> it was trained on 1,045 of those 1,108 images.

> ⚠️ It does not find AI-made pictures: 0 of 47 were flagged. That stays with [[adr-0011-ai-image-check]].

> ⚠️ A photo is shrunk to 1600 pixels first. The largest then needs about 5 GB on the GPU for 1.6 seconds; when that
> is not free, the processor is used (about 2 seconds at 800x600, more for larger photos).

Related: [[image-branch]], [[demo]].
