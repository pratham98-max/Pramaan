---
title: Image branch (tampering, EXIF, heatmap)
type: subsystem
created: 2026-12-16
updated: 2026-12-25
sources:
  - code: apps/api/branches/image.py
  - code: apps/api/explain/gradcam.py
  - code: ml/image/trufor.py
  - code: ml/image/ela.py
  - code: ml/image/prepare_casia.py
  - code: ml/image/train_casia.py
  - code: ml/image/vit_train.py
  - code: ml/image/gradcam_pointing.py
  - code: ml/image/eval_crossdataset.py
  - code: docs/results/image_casia.md
  - code: docs/results/gradcam_casia.md
verified_at: 96525ec
---

# Image branch (tampering, EXIF, heatmap)

## At run time

`ImageBranch` (`apps/api/branches/image.py`) reads EXIF first, then computes error-level statistics, the 64-bit dHash
used by the reused-image check, and TruFor's edit score when `models/trufor` is there (`ml/image/trufor.py`).
`strip_exif_bytes` re-encodes the image without EXIF before it is passed on. A photo is flagged at 0.90
([[adr-0016-trufor-finds-edits]]).

`ai_label` (`ml/image/ela.py`) reads what the file says about itself: the standard "made with AI" or "edited with AI"
label, or the settings Stable Diffusion programs save in a PNG. A label counts like Gemini's answer and works
without it (`apps/api/fusion/early.py`).

> ⚠️ Most social networks remove these labels, so their absence proves nothing: of the 29 AI pictures we collected
> from fact-check sites none had one. A label can also be forged.

The heatmap is TruFor's map of the edited area, drawn only when the photo is flagged, or an error-level map without
TruFor (`apps/api/explain/gradcam.py`). The error-level map does not locate an edit. The API field is still called
`gradcam_png_base64`, so that installed extensions keep working.

> ⚠️ TruFor is optional at run time: the app starts without it, logs "TruFor is not installed", and then rarely flags
> anything. Check that `model_versions.image` in a reply says `trufor + ela-exif`.

> ⚠️ TruFor's code is imported as the top-level package `models`. Do not add an `__init__.py` to the repository's
> `models/` folder: the two would clash.

> ⚠️ Open every picture for a check through `upright_rgb` (`ml/image/ela.py`), not `convert("RGB")`. Phones store photos
> lying down with a rotation tag, and a logo on a transparent background turns into a black picture without it.

> ⚠️ The error level flags a photo only when TruFor gave no answer: coloured letters on a drawn poster have a high error
> level too, so posters were called edited (`apps/api/branches/image.py`).

## Our earlier model (offline, no longer used by the app)

1. `python -m ml.image.prepare_casia` splits CASIA v2 by **source photo**, so an edit and its
   original never land in different splits, and re-saves every image as JPEG
   (`ml/image/prepare_casia.py`). 616 edits whose two sources fell in different splits are left out.
2. `python -m ml.image.train_casia` trains, then reports the ViT at 0.5, at 0.60, after
   re-saving at JPEG 75, and the ELA + EXIF baseline (`docs/results/image_casia.md`);
   `--eval-only` re-measures a trained model.
3. `python -m ml.image.gradcam_pointing` runs the pointing test on tamper masks
   (`docs/results/gradcam_casia.md`).

> ⚠️ In CASIA, tampered images made from TIFF originals were compressed once and real images
> twice, so a model can learn the compression history instead of the edit. Re-encoding everything as JPEG in `prepare_casia` and the
> TIFF/JPEG columns of the report exist to expose that; do not drop them.

> ⚠️ `prepare_casia` deletes `data/interim/casia/{train,val,test}` before writing, so an image
> from an earlier split cannot linger. Copy anything you need out of those folders first.

`ml/image/eval_crossdataset.py` is ready for CASIA v1, Columbia and COVER, which were not
available; `docs/results/image_crossdataset_sample.md` is a synthetic smoke run.
