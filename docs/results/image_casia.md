# Image tampering model on CASIA v2 (held-out test split)

Train 9761, val 1075, test 1108 images; split by source photo, every image re-saved as JPEG quality 90. Threshold 0.5 unless stated. Rebuild: `python -m ml.image.prepare_casia`, then `python -m ml.image.train_casia`.

| Model | Accuracy | Macro-F1 | Tampered recall | from TIFF | from JPEG | Real images flagged |
|---|---|---|---|---|---|---|
| ViT (fine-tuned) | 0.781 | 0.753 | 0.677 | 0.696 | 0.6348 | 0.168 |
| ViT at 0.60 (used by the app until TruFor) | 0.761 | 0.706 | 0.499 | 0.484 | 0.5304 | 0.110 |
| ViT, test re-saved at JPEG 75 | 0.782 | 0.754 | 0.671 | 0.7 | 0.6087 | 0.163 |
| ELA + EXIF baseline | 0.781 | 0.753 | 0.679 | 0.684 | 0.6696 | 0.170 |

- Only CASIA v2 is tested. CASIA v1, Columbia and COVER were not available, so how
  this transfers to other images, and to real social-media photos, is not measured.
- Tampered TIFF originals were compressed once, real images twice, so a gap between
  the TIFF and JPEG columns would point to a compression cue rather than tampering.
  With few tampered images from JPEG, this test cannot settle it either way.
- 616 tampered images were left out because their two source photos fell
  into different splits.
