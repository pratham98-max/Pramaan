---
title: Image branch (tampering, EXIF, heatmap)
type: subsystem
created: 2026-12-16
updated: 2026-12-20
sources:
  - code: apps/api/branches/image.py
  - code: apps/api/explain/gradcam.py
  - code: ml/image/ela.py
  - code: ml/image/prepare_casia.py
  - code: ml/image/train_casia.py
  - code: ml/image/vit_train.py
  - code: ml/image/gradcam_pointing.py
  - code: ml/image/eval_crossdataset.py
  - code: docs/results/image_casia.md
  - code: docs/results/gradcam_casia.md
verified_at: a5f3a3d
---

# Image branch (tampering, EXIF, heatmap)

## At run time

`ImageBranch` (`apps/api/branches/image.py:46`) reads EXIF first, then computes error-level
statistics, the 64-bit dHash used by the reused-image check, and the ViT tampering probability
when `models/image_vit` exists. `strip_exif_bytes` re-encodes the image without EXIF before it is
passed on (`apps/api/branches/image.py:37`). The ViT flags an edit at 0.60
([[adr-0006-vit-flag-threshold]]).

`ai_label` (`ml/image/ela.py`) reads what the file says about itself: the standard "made with AI" or "edited with AI"
label, or the settings Stable Diffusion programs save in a PNG. A label counts like Gemini's answer and works
without it (`apps/api/fusion/early.py`).

> ⚠️ Most social networks remove these labels, so their absence proves nothing: of the 29 AI pictures we collected
> from fact-check sites none had one. A label can also be forged.

The heatmap is Grad-CAM from the ViT, or an error-level map without one
(`apps/api/explain/gradcam.py:108`). Neither locates the edit
([[adr-0008-gradcam-not-localisation]]).

> ⚠️ The ViT model is shared by request threads: prediction and Grad-CAM run under one lock
> (`_model_lock`, `apps/api/branches/image.py:53`, used at `:63` and `:76`). Grad-CAM registers
> hooks on the model, so it must not run beside a prediction on another thread. Keep both calls
> inside the lock.

## Training and tests (offline)

1. `python -m ml.image.prepare_casia` splits CASIA v2 by **source photo**, so an edit and its
   original never land in different splits, and re-saves every image as JPEG
   (`ml/image/prepare_casia.py`). 616 edits whose two sources fell in different splits are left out.
2. `python -m ml.image.train_casia` trains, then reports the ViT at 0.5, at the app's 0.60, after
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
